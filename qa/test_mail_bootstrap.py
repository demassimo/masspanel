import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('mail_bootstrap', ROOT/'deploy/bootstrap-grommunio.py')
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)
health_spec = importlib.util.spec_from_file_location('native_mail_health', ROOT/'installer/mail_health.py')
mail_health = importlib.util.module_from_spec(health_spec)
health_spec.loader.exec_module(mail_health)
helper_spec = importlib.util.spec_from_file_location('native_mail_helper', ROOT/'backend/helper.py')
helper = importlib.util.module_from_spec(helper_spec)
helper_spec.loader.exec_module(helper)


class MailBootstrapTests(unittest.TestCase):
    def test_native_local_homeserver_and_legacy_override(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def mapped_path(value):
                path = root/Path(value).name
                wrapped = MagicMock(wraps=path)
                def owned_stat():
                    fields = list(path.lstat()); fields[4] = 0
                    return os.stat_result(fields)
                wrapped.lstat.side_effect = owned_stat
                return wrapped
            with patch.object(helper, 'Path', side_effect=mapped_path):
                self.assertEqual(helper.grommunio_homeserver(), '2')
                (root/'grommunio.json').write_text('{"homeserver":0}')
                (root/'grommunio.json').chmod(0o600)
                self.assertEqual(helper.grommunio_homeserver(), '0')
                (root/'directadmin-import.json').write_text('{"homeserver":4}')
                (root/'directadmin-import.json').chmod(0o600)
                self.assertEqual(helper.grommunio_homeserver(), '4')

    def test_port25_authentication_advertisement_fails_readiness(self):
        smtp = MagicMock()
        smtp.__enter__.return_value.has_extn.return_value = True
        with patch.object(mail_health.smtplib,'SMTP',return_value=smtp), \
             patch.object(mail_health.ssl,'create_default_context'):
            with self.assertRaisesRegex(RuntimeError,'Port 25'):
                mail_health.check_mail('mail.example.org')

    def test_plaintext_submission_authentication_fails_readiness(self):
        receiving = MagicMock(); submission = MagicMock()
        receiving.__enter__.return_value.has_extn.return_value = False
        submission.__enter__.return_value.has_extn.return_value = True
        with patch.object(mail_health.smtplib,'SMTP',side_effect=[receiving,submission]), \
             patch.object(mail_health.ssl,'create_default_context'):
            with self.assertRaisesRegex(RuntimeError,'require TLS'):
                mail_health.check_mail('mail.example.org')
        submission.__enter__.return_value.starttls.assert_not_called()

    def test_hostname_rejects_config_injection_and_invalid_dns_labels(self):
        for value in ('mail.example.org\ninclude bad;', '-mail.example.org', 'mail..example.org',
                      'localhost', '../mail.example.org', 'mail.'+'a'*64+'.org', 'mail.example.org;'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                bootstrap.hostname(value)
        self.assertEqual(bootstrap.hostname('mail.example.org'), 'mail.example.org')

    def test_every_service_must_be_active(self):
        def check(args):
            if args[-1] == 'gromox-istore':
                raise subprocess.CalledProcessError(3, args)
        with patch.object(bootstrap, 'run', side_effect=check) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                bootstrap.require_services(['nginx', 'gromox-istore', 'postfix'])
        self.assertEqual([call.args[0] for call in run.call_args_list],
                         [['systemctl','is-active','--quiet','nginx'],
                          ['systemctl','is-active','--quiet','gromox-istore']])

    def test_unmanaged_database_is_never_adopted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(bootstrap, 'STATE', root/'state.json'), \
                 patch.object(bootstrap, 'SECRET', root/'secret.json'), \
                 patch.object(bootstrap, 'sql', return_value='1'), \
                 patch.object(bootstrap, 'write') as write:
                with self.assertRaisesRegex(RuntimeError, 'unmanaged'):
                    bootstrap.managed_state('mail.example.org')
                write.assert_not_called()

    def test_resume_is_bound_to_original_hostname_and_secret(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root/'state.json';secret = root/'secret.json'
            state.write_text(json.dumps({'schema':1,'hostname':'mail.example.org','phase':'failed'}))
            with patch.object(bootstrap, 'STATE', state), patch.object(bootstrap, 'SECRET', secret):
                with self.assertRaisesRegex(RuntimeError, 'does not match'):
                    bootstrap.managed_state('mail.other.org')
                with self.assertRaisesRegex(RuntimeError, 'credential is missing'):
                    bootstrap.managed_state('mail.example.org')
                secret.write_text(json.dumps({'password':'ab'*32}))
                self.assertEqual(bootstrap.managed_state('mail.example.org')['phase'], 'failed')

    def test_database_password_cannot_inject_sql_or_configuration(self):
        for password in ("x'; DROP DATABASE grommunio;--", 'a'*63, 'a'*65, 'a'*63+'\n'):
            with self.assertRaises(ValueError):
                bootstrap.database_config(password)
        self.assertEqual(bootstrap.database_config('ab'*32)['database'], 'grommunio')

    def test_database_failure_does_not_disclose_credentials(self):
        secret = 'private-database-password'
        result = subprocess.CompletedProcess([],1,stdout='',stderr='SQL failed with '+secret)
        with patch.object(bootstrap.subprocess, 'run', return_value=result) as run:
            with self.assertRaises(RuntimeError) as error:
                bootstrap.sql(secret)
        self.assertNotIn(secret, str(error.exception))
        self.assertNotIn(secret, ' '.join(run.call_args.args[0]))
        self.assertEqual(run.call_args.kwargs['input'], secret)

    def test_webmail_host_does_not_take_over_panel_or_admin_ports(self):
        site = bootstrap.mail_site('mail.example.org')
        self.assertIn('server_name mail.example.org;', site)
        self.assertIn('/.well-known/acme-challenge/', site)
        self.assertNotIn('default_server', site)
        self.assertNotIn('8443', site)
        self.assertNotIn('8080', site)


if __name__ == '__main__':
    unittest.main()

class NetworkConfigurationTests(unittest.TestCase):
    def test_configured_public_address_wins_over_nat_route(self):
        path=MagicMock()
        path.exists.return_value=True
        path.is_symlink.return_value=False
        path.stat.return_value.st_uid=0
        path.stat.return_value.st_mode=0o100644
        path.read_text.return_value='{"public_ip":"8.8.8.8"}'
        with patch.object(helper,'Path',return_value=path),patch.object(helper,'run') as command:
            self.assertEqual(helper.server_ipv4(),'8.8.8.8')
            command.assert_not_called()
            path.stat.return_value.st_mode=0o100666
            with self.assertRaises(SystemExit): helper.server_ipv4()

    def test_existing_install_without_network_file_retains_route_detection(self):
        path=MagicMock();path.exists.return_value=False
        response=MagicMock();response.stdout='1.1.1.1 via 10.0.0.1 dev eth0 src 10.0.0.2'
        with patch.object(helper,'Path',return_value=path),patch.object(helper,'run',return_value=response):
            self.assertEqual(helper.server_ipv4(),'10.0.0.2')
