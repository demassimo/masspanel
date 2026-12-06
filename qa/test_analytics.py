import importlib.util
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch
import test_backend
from analytics import rates, RETENTION
import crypto_readiness

panel = test_backend.panel


class AnalyticsTests(unittest.TestCase):
    tearDown = test_backend.BackendFeatureTests.tearDown
    login_as = test_backend.BackendFeatureTests.login_as

    def setUp(self):
        test_backend.BackendFeatureTests.setUp(self)
        with panel.db() as c:
            c.execute('DELETE FROM host_samples')

    @staticmethod
    def fixture(stamp=1000, **changes):
        return dict(dict(stamp=stamp, boot=1, cpu_total=1000, cpu_idle=750, rx=1000, tx=2000,
                         memory_percent=35, swap_percent=0, disk_percent=20, load1=0.5), **changes)

    def test_rates_handle_restart_gap_reset_and_initial_baseline(self):
        previous = self.fixture()
        current = self.fixture(1060, cpu_total=1100, cpu_idle=800, rx=1600, tx=3200)
        self.assertEqual(rates(current, previous)['cpu_percent'], 50)
        self.assertEqual(rates(current, previous)['rx_bytes_sec'], 10)
        self.assertEqual(rates(current, previous)['tx_bytes_sec'], 20)
        for before in (None, self.fixture(1060), self.fixture(100), self.fixture(1000, boot=2)):
            self.assertIsNone(rates(current, before)['cpu_percent'])
        self.assertIsNone(rates(self.fixture(1060, rx=0), previous)['rx_bytes_sec'])

    def test_sample_retention_duplicate_suppression_and_missing_first_rate(self):
        now = int(time.time())
        with panel.db() as c:
            c.execute('INSERT INTO host_samples(stamp) VALUES(?)', (now-RETENTION-1,))
        with patch('analytics.sample', return_value=self.fixture(now)):
            panel.analytics.collect()
            panel.analytics.collect()
        with panel.db() as c:
            rows = c.execute('SELECT * FROM host_samples').fetchall()
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]['cpu_percent'])
        self.assertEqual(rows[0]['memory_percent'], 35)

    def test_admin_only_and_csrf_boundary(self):
        self.assertEqual(self.client.get('/api/analytics').status_code, 401)
        for username, role in [('alice', 'client'), ('bob', 'client')]:
            self.login_as(username, role, username)
            self.assertEqual(self.client.get('/api/analytics').status_code, 403)
            self.assertEqual(self.client.post('/api/analytics/crypto-check', json={}, headers={'X-CSRF-Token':'token'}).status_code, 403)
        self.login_as('admin', 'admin')
        self.assertEqual(self.client.post('/api/analytics/crypto-check', json={}).status_code, 403)
        self.assertEqual(self.client.get('/api/analytics?window=100years').status_code, 400)

    def test_bucketed_history_is_bounded_and_peak_is_not_averaged(self):
        now = int(time.time())//60*60
        with panel.db() as c:
            c.executemany('INSERT INTO host_samples(stamp,cpu_percent,memory_percent) VALUES(?,?,?)',
                          [(now-i*60, 99 if i==0 else 5, 30) for i in range(10080)])
        self.login_as('admin', 'admin')
        result = self.client.get('/api/analytics?window=7d').get_json()
        self.assertLessEqual(len(result['points']), 337)
        self.assertEqual(result['peak_cpu'], 99)
        self.assertFalse(result['stale'])
        self.assertNotIn('alice', json.dumps(result))
        self.assertNotIn('example.com', json.dumps(result))

    def test_crypto_check_is_cached_and_rate_limited(self):
        self.login_as('admin', 'admin')
        report = {'checked_at': int(time.time()), 'ssh': {'status': 'configured'}}
        with patch.object(panel, 'helper', return_value=report) as helper:
            first = self.client.post('/api/analytics/crypto-check', json={}, headers={'X-CSRF-Token':'token'})
            self.assertEqual(first.status_code, 200)
            self.assertEqual(self.client.get('/api/analytics').get_json()['crypto'], report)
            second = self.client.post('/api/analytics/crypto-check', json={}, headers={'X-CSRF-Token':'token'})
            self.assertEqual(second.status_code, 429)
            self.assertEqual(helper.call_count, 1)

    def test_empty_and_stale_are_explicit(self):
        self.login_as('admin', 'admin')
        result = self.client.get('/api/analytics').get_json()
        self.assertTrue(result['stale'])
        self.assertEqual(result['points'], [])
        self.assertIsNone(result['latest'])


class CryptoTests(unittest.TestCase):
    def test_probe_requires_actual_negotiated_hybrid_group(self):
        for output in ('CONNECTION ESTABLISHED\nProtocol version: TLSv1.3\nNegotiated TLS1.3 group: X25519MLKEM768',
                       'Protocol version: TLSv1.3\nServer Temp Key: X25519MLKEM768, 1216 bits'):
            with patch.object(crypto_readiness, 'command', return_value=(1, output)):
                self.assertEqual(crypto_readiness.tls_probe(8443,'localhost')['status'], 'verified')
        for output in ('X25519MLKEM768 supported', 'Protocol version: TLSv1.3\nPeer Temp Key: X25519', ''):
            with patch.object(crypto_readiness, 'command', return_value=(0, output)):
                self.assertEqual(crypto_readiness.tls_probe(8443,'localhost')['status'], 'unverified')

    def test_runtime_failure_is_unknown_not_pass(self):
        with patch.object(crypto_readiness, 'command', return_value=(-1, '')):
            report = crypto_readiness.collect()
        self.assertEqual(report['ssh']['status'], 'unverified')
        self.assertTrue(all(r['status'] == 'unverified' for r in report['tls']))
        self.assertEqual(report['signature_migration'], 'pending')

    def test_policy_uses_hybrid_only_when_library_supports_it(self):
        spec = importlib.util.spec_from_file_location('crypto_policy', Path(__file__).resolve().parents[1]/'deploy/configure-crypto.py')
        module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.assertIn('X25519MLKEM768:X25519:prime256v1', module.policy('X25519MLKEM768'))
        self.assertIn('ssl_ecdh_curve auto;', module.policy(''))

    def test_mail_policy_retains_groups_and_restores_rejected_configuration(self):
        import tempfile
        import subprocess
        spec = importlib.util.spec_from_file_location('mail_crypto_policy', Path(__file__).resolve().parents[1]/'deploy/configure-crypto.py')
        module = importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder)/'main.cf';config.write_text('original config');config.chmod(0o640)
            real_path = Path
            def fake_path(value):
                return config if value == '/etc/postfix/main.cf' else real_path(value)
            calls=[]
            def fail_check(args, **kwargs):
                calls.append(args)
                if args[0].endswith('postconf'):
                    config.write_text('changed')
                else:
                    raise subprocess.CalledProcessError(1,args)
            with patch.object(module, 'Path', side_effect=fake_path), patch.object(module.os,'chown'), \
                 patch.object(module.subprocess, 'check_output', return_value='X25519 prime256v1'), \
                 patch.object(module.subprocess, 'run', side_effect=fail_check):
                with self.assertRaises(subprocess.CalledProcessError): module.configure_postfix('X25519MLKEM768')
            self.assertEqual(config.read_text(), 'original config')
            self.assertEqual(config.stat().st_mode & 0o777, 0o640)
            self.assertEqual(calls[0][-1], 'tls_eecdh_auto_curves = X25519MLKEM768 X25519 prime256v1')

    def test_crypto_probe_selects_configured_mail_hostname(self):
        calls=[]
        def command(args, **kwargs):
            if args[0].endswith('postconf'):return 0,'mail.example.test\n'
            if 'version' in args:return 0,'OpenSSL 3.5.10'
            if 'list' in args:return 0,'X25519MLKEM768'
            return 0,'kexalgorithms mlkem768x25519-sha256'
        def probe(port, host, starttls=None):
            calls.append((port,host));return {'port':port,'status':'verified','group':'X25519MLKEM768'}
        with patch.object(crypto_readiness,'command',side_effect=command), patch.object(crypto_readiness,'tls_probe',side_effect=probe):
            crypto_readiness.collect()
        self.assertIn((443,'mail.example.test'),calls)
        self.assertNotIn((443,'localhost'),calls)
