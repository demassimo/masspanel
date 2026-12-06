import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import test_backend
from wordpress_runtime import inspect_wordpress, METADATA

panel = test_backend.panel


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.base = test_backend.BackendFeatureTests()
        self.base.setUp()
        self.client = self.base.client
        self.base.login_as('admin', 'admin')
        with panel.db() as c:
            c.execute('DELETE FROM wordpress_discovery')
            c.execute("UPDATE maintenance_jobs SET enabled=1 WHERE name='wordpress_discovery'")
        self.good = dict(found=True, ready=True, version='7.1.5', admin_user='original-admin',
                         db_name='original_database', db_user='original_user', maintenance=False,
                         home_host='alice.example.com', site_host='alice.example.com', detail='Detected')

    def tearDown(self):
        self.base.tearDown()

    def scan(self):
        with patch.object(panel, 'helper', side_effect=lambda p: self.good if p['owner'] == 'alice' else {'found': False, 'detail': 'Empty'}) as helper:
            panel.wordpress_discovery.scan()
        return helper

    def test_adopts_without_installing_or_changing_website_and_is_idempotent(self):
        before = self.base.roots['alice.example.com'].joinpath('index.html').read_bytes()
        helper = self.scan()
        self.assertEqual({c.args[0]['operation'] for c in helper.call_args_list}, {'wordpress_inspect'})
        with panel.db() as c:
            app = dict(c.execute('SELECT * FROM app_installations').fetchone())
            self.assertEqual(app['admin_user'], 'original-admin')
            self.assertEqual(app['db_name'], 'original_database')
            self.assertEqual(app['status'], 'active')
            self.assertEqual(app['source'], 'detected')
            self.assertEqual(c.execute("SELECT ssl_mode FROM domains WHERE owner='alice'").fetchone()[0], 'disabled')
        panel.wordpress_discovery.queue()
        self.scan()
        with panel.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM app_installations').fetchone()[0], 1)
            self.assertEqual(c.execute('SELECT id FROM app_installations').fetchone()[0], app['id'])
        self.assertEqual(self.base.roots['alice.example.com'].joinpath('index.html').read_bytes(), before)

    def test_queue_and_inventory_are_tenant_scoped(self):
        self.scan()
        self.base.login_as('bob', 'client', 'bob')
        response = self.client.post('/api/apps/discover', json={}, headers={'X-CSRF-Token': 'token'})
        self.assertEqual(response.status_code, 202)
        data = self.client.get('/api/apps').json
        self.assertEqual(data['apps'], [])
        self.assertEqual(data['discovery']['total'], 1)
        self.assertEqual(data['discovery']['pending'], 1)
        with panel.db() as c:
            self.assertGreater(c.execute("SELECT checked_at FROM wordpress_discovery WHERE domain='alice.example.com'").fetchone()[0], 0)
        self.assertEqual(self.client.post('/api/apps/discover', json={}).status_code, 403)

    def test_scan_respects_pause_and_rate_limit(self):
        with panel.db() as c:
            c.execute("UPDATE maintenance_jobs SET enabled=0 WHERE name='wordpress_discovery'")
        self.assertEqual(self.client.post('/api/apps/discover', json={}, headers={'X-CSRF-Token': 'token'}).status_code, 409)
        self.assertFalse(panel.wordpress_discovery.status()['enabled'])
        with panel.db() as c:
            c.execute("UPDATE maintenance_jobs SET enabled=1 WHERE name='wordpress_discovery'")
        self.client.post('/api/apps/discover', json={}, headers={'X-CSRF-Token': 'token'})
        self.assertEqual(self.client.post('/api/apps/discover', json={}, headers={'X-CSRF-Token': 'token'}).status_code, 429)

    def test_broken_or_wrong_domain_sites_are_not_active(self):
        self.good['home_host'] = 'elsewhere.example.com'
        self.scan()
        app = self.client.get('/api/apps').json['apps'][0]
        self.assertEqual(app['status'], 'needs_attention')
        self.assertIn('canonical domain', app['management_error'])
        for path, body in ((f"/api/apps/{app['id']}/action", {'action': 'update'}), (f"/api/apps/{app['id']}/impersonate", {})):
            self.assertEqual(self.client.post(path, json=body, headers={'X-CSRF-Token': 'token'}).status_code, 409)

    def test_disappeared_site_preserves_record_and_blocks_actions(self):
        self.scan()
        panel.wordpress_discovery.queue()
        self.good = {'found': False, 'detail': 'No WordPress installation in this website root.'}
        self.scan()
        app = self.client.get('/api/apps').json['apps'][0]
        self.assertEqual(app['status'], 'needs_attention')
        self.assertEqual(app['admin_user'], 'original-admin')

    def test_installer_reservation_and_other_app_are_never_overwritten(self):
        self.scan()
        with panel.db() as c:
            c.execute("UPDATE app_installations SET source='installed',status='installing',application_slug='nextcloud'")
        panel.wordpress_discovery.queue()
        helper = self.scan()
        self.assertEqual([c.args[0]['owner'] for c in helper.call_args_list], ['bob'])
        app = self.client.get('/api/apps').json['apps'][0]
        self.assertEqual((app['status'], app['application_slug']), ('installing', 'nextcloud'))

    def test_timeout_isolated_and_secret_not_returned(self):
        with patch.object(panel, 'helper', side_effect=RuntimeError('secret database password')):
            panel.wordpress_discovery.scan()
        response = self.client.get('/api/apps')
        self.assertEqual(len(response.json['discovery']['issues']), 2)
        self.assertNotIn('secret', response.text)

    def test_suspended_site_not_scanned_or_managed(self):
        self.scan()
        with panel.db() as c:
            c.execute("UPDATE domains SET suspended=1 WHERE owner='alice'")
        app = self.client.get('/api/apps').json['apps'][0]
        self.assertEqual(self.client.post(f"/api/apps/{app['id']}/action", json={'action':'update'}, headers={'X-CSRF-Token':'token'}).status_code, 409)
        panel.wordpress_discovery.queue()
        helper = self.scan()
        self.assertEqual([c.args[0]['owner'] for c in helper.call_args_list], ['bob'])

    def test_client_feature_gate_and_https_requirement(self):
        self.scan()
        app = self.client.get('/api/apps').json['apps'][0]
        self.assertEqual(self.client.post(f"/api/apps/{app['id']}/impersonate", json={}, headers={'X-CSRF-Token':'token'}).status_code, 409)
        with panel.db() as c:
            package = c.execute("INSERT INTO hosting_packages(name,created_at,updated_at) VALUES('Restricted',?,?)", (panel.now(), panel.now())).lastrowid
            c.execute("INSERT INTO package_features(package_id,feature_key,enabled) VALUES(?,'wordpress',0)", (package,))
            c.execute("UPDATE accounts SET package_id=? WHERE username='alice'", (package,))
        self.base.login_as('alice','client','alice')
        self.assertEqual(self.client.post('/api/apps/discover', json={}, headers={'X-CSRF-Token':'token'}).status_code, 403)

    def test_batch_is_bounded(self):
        with panel.db() as c:
            for i in range(14):
                c.execute("INSERT INTO domains(domain,owner,webroot,suspended,ssl_mode,created_at,created_by) VALUES(?,'alice','/unused',0,'disabled',?,'admin')", (f'site{i}.example.com',panel.now()))
        with patch.object(panel, 'helper', return_value={'found':False}) as helper:
            panel.wordpress_discovery.scan()
            self.assertEqual(helper.call_count,10)
            panel.wordpress_discovery.scan()
            self.assertEqual(helper.call_count,16)

    def test_install_race_wins_over_discovery(self):
        def racing_helper(payload):
            if payload['owner'] == 'alice':
                with panel.db() as c:
                    stamp = panel.now()
                    c.execute("INSERT INTO app_installations(domain,owner,app_type,application_slug,version,admin_user,db_name,db_user,status,installed_at,updated_at,installed_by) VALUES('alice.example.com','alice','wordpress','woocommerce','pending','pending','pending','pending','installing',?,?,'admin')", (stamp, stamp))
                return self.good
            return {'found': False}
        with patch.object(panel, 'helper', side_effect=racing_helper): panel.wordpress_discovery.scan()
        app = self.client.get('/api/apps').json['apps'][0]
        self.assertEqual((app['status'], app['application_slug'], app['admin_user']), ('installing','woocommerce','pending'))


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'wp-includes').mkdir()
        (self.root/'wp-content').mkdir()
        (self.root/'wp-config.php').write_text('<?php')
        (self.root/'wp-includes/version.php').write_text('<?php')
        self.data = dict(version='7.1.5',admin_user='admin',db_name='wp',db_user='wp',
                         home='https://example.com/',siteurl='https://example.com/',multisite=False,
                         content_dir=str(self.root/'wp-content'),maintenance=False)

    def test_probe_drops_privileges_and_returns_no_password(self):
        with patch('wordpress_runtime.subprocess.run', return_value=SimpleNamespace(returncode=0,stdout='notice\nMASSPANEL_METADATA:'+json.dumps(self.data))) as run:
            result = inspect_wordpress('alice', self.root)
        self.assertTrue(result['ready'])
        self.assertEqual(run.call_args.args[0][:4], ['/usr/sbin/runuser','-u','alice','--'])
        self.assertEqual(run.call_args.kwargs['cwd'], '/')
        self.assertEqual(run.call_args.kwargs['timeout'], 35)
        self.assertNotIn('DB_PASSWORD', METADATA)
        self.assertIn('--skip-plugins', run.call_args.args[0])

    def test_missing_symlink_broken_timeout_and_multisite(self):
        with patch('wordpress_runtime.subprocess.run') as run:
            (self.root/'wp-config.php').unlink()
            (self.root/'wp-config.php').symlink_to('/etc/shadow')
            self.assertFalse(inspect_wordpress('alice', self.root)['ready'])
            run.assert_not_called()
        (self.root/'wp-config.php').unlink(); (self.root/'wp-config.php').write_text('<?php')
        for response in (SimpleNamespace(returncode=1,stdout='secret'), SimpleNamespace(returncode=0,stdout='not-json')):
            with patch('wordpress_runtime.subprocess.run', return_value=response):
                self.assertFalse(inspect_wordpress('alice', self.root)['ready'])
        with patch('wordpress_runtime.subprocess.run', side_effect=subprocess.TimeoutExpired('wp',35)):
            self.assertIn('timed out', inspect_wordpress('alice', self.root)['detail'])
        self.data['multisite'] = True
        with patch('wordpress_runtime.subprocess.run', return_value=SimpleNamespace(returncode=0,stdout='MASSPANEL_METADATA:'+json.dumps(self.data))):
            self.assertFalse(inspect_wordpress('alice', self.root)['ready'])
