import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec); spec.loader.exec_module(result)
    return result
recovery = module('recovery_test', ROOT / 'tools/recovery.py')
helper = module('helper_recovery_test', ROOT / 'backend/helper.py')


class RecoveryTests(unittest.TestCase):
    def test_backup_includes_complete_panel_state_and_stops_socket_activation(self):
        self.assertIn('/var/lib/masspanel', recovery.REQUIRED)
        def command(args,**kwargs):
            value = 'grommunio-admin-api.socket loaded active listening' if '--type=socket' in args else 'grommunio-admin-api.service loaded active running' if '--type=service' in args else ''
            return subprocess.CompletedProcess(args,0,stdout=value)
        with patch.object(recovery,'command',side_effect=command):
            self.assertEqual(recovery.active_writers(),['grommunio-admin-api.socket','grommunio-admin-api.service'])

    def test_missing_panel_database_is_rejected_even_when_state_directory_exists(self):
        with patch.object(recovery,'Path') as path:
            path.return_value.exists.return_value=True
            path.return_value.is_file.return_value=False
            with self.assertRaisesRegex(ValueError,'masspanel.db'):recovery.paths()

    def test_backup_requires_maintenance_window(self):
        with patch.object(recovery, 'paths', return_value=['/home']), patch.object(recovery, 'restic') as command:
            with self.assertRaises(ValueError): recovery.backup({'repository': '/srv/backups'})
            command.assert_not_called()

    def test_repository_cannot_be_inside_snapshot(self):
        with patch.object(recovery, 'paths', return_value=['/home']), patch.object(recovery, 'restic') as command:
            with self.assertRaises(ValueError): recovery.backup({'repository': '/home/backups'}, True)
            command.assert_not_called()

    def test_backup_failure_restarts_only_previously_active_services(self):
        calls = []
        def command(args, **kwargs):
            calls.append(args)
            if args[0] == 'mariadb-dump': raise subprocess.CalledProcessError(1, args)
        with tempfile.TemporaryDirectory() as directory, patch.object(recovery, 'STATE', Path(directory)), patch.object(recovery, 'paths', return_value=['/home']), patch.object(recovery, 'active_writers', return_value=['masspanel-operations.timer', 'nginx.service', 'gromox-http.service']), patch.object(recovery, 'restic'), patch.object(recovery, 'command', side_effect=command):
            with self.assertRaises(subprocess.CalledProcessError): recovery.backup({'repository': '/srv/backups'}, True)
            self.assertEqual(calls[-3:], [['systemctl', 'start', 'gromox-http.service'], ['systemctl', 'start', 'nginx.service'], ['systemctl', 'start', 'masspanel-operations.timer']])
            self.assertTrue((Path(directory) / 'current/services.json').is_file())

    def test_restore_refuses_existing_destination_and_ambiguous_snapshot(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(recovery, 'restic') as command:
            with self.assertRaises(ValueError): recovery.restore_stage({}, 'abcdef01', directory)
            with self.assertRaises(ValueError): recovery.restore_stage({}, 'latest', directory + '/new')
            command.assert_not_called()

    def test_restore_requests_authenticated_file_verification(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(recovery, 'restic') as command:
            target = Path(directory) / 'restore'
            result = recovery.restore_stage({}, 'abcdef01', target)
            self.assertFalse(result['live_system_modified'])
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            command.assert_called_once_with({}, 'restore', 'abcdef01', '--target', str(target), '--verify')

    def test_wordpress_snapshot_contains_sql_files_and_checksums(self):
        def command(args, **kwargs):
            kwargs['stdout'].write(b'SQL fixture' if 'export' in args else b'archive fixture')
            return subprocess.CompletedProcess(args, 0)
        with tempfile.TemporaryDirectory() as directory, patch.object(helper, 'WP_SNAPSHOT_ROOT', Path(directory)), patch.object(helper.subprocess, 'run', side_effect=command):
            manifest = helper.wordpress_snapshot(['wp'], 'alice', 'example.com', Path('/home/alice/domains/example.com/public_html'))
            root = Path(directory) / 'alice/example.com' / manifest['id']
            self.assertTrue((root / 'manifest.json').is_file())
            self.assertEqual(manifest['sha256']['database.sql'], hashlib.sha256(b'SQL fixture').hexdigest())

    def test_wordpress_restore_rejects_tampered_snapshot_before_any_mutation(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(helper, 'WP_SNAPSHOT_ROOT', Path(directory)), patch.object(helper.subprocess, 'run') as command:
            root = Path(directory) / 'alice/example.com' / ('a' * 32)
            root.mkdir(parents=True)
            (root / 'manifest.json').write_text(json.dumps({'sha256': {'website.tar.gz': 'wrong'}}))
            (root / 'website.tar.gz').write_bytes(b'changed')
            with self.assertRaises(SystemExit): helper.wordpress_restore(['wp'], 'alice', 'example.com', Path(directory), 'a' * 32)
            command.assert_not_called()

    def test_termination_signal_runs_cleanup_and_restores_original_handler(self):
        import os
        import signal
        before=signal.getsignal(signal.SIGTERM)
        calls=[]
        def command(args,**kwargs):
            calls.append(args)
            if args[0]=='mariadb-dump':os.kill(os.getpid(),signal.SIGTERM)
        with tempfile.TemporaryDirectory() as folder, patch.object(recovery,'STATE',Path(folder)),patch.object(recovery,'paths',return_value=['/home']),patch.object(recovery,'active_writers',return_value=['nginx.service']),patch.object(recovery,'restic'),patch.object(recovery,'command',side_effect=command):
            with self.assertRaises(InterruptedError), recovery.termination_handlers():
                recovery.backup({'repository':'/srv/backups'},True)
            self.assertEqual(calls[-1],['systemctl','start','nginx.service'])
            self.assertTrue((Path(folder)/'current/services.json').exists())
        self.assertEqual(signal.getsignal(signal.SIGTERM),before)

    def test_resume_services_uses_only_validated_journal_and_keeps_evidence(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(recovery,'STATE',Path(folder)),patch.object(recovery,'private_file'),patch.object(recovery,'command') as command:
            journal=Path(folder)/'current/services.json';journal.parent.mkdir()
            journal.write_text(json.dumps(['masspanel-operations.timer','grommunio-admin-api.socket','nginx.service']))
            result=recovery.resume_services()
            self.assertFalse(result['backup_completed']);self.assertTrue(journal.exists())
            self.assertEqual(command.call_args_list[0].args[0],['systemctl','start','nginx.service'])
            command.reset_mock();journal.write_text(json.dumps(['nginx.service','ssh.service']))
            with self.assertRaises(ValueError):recovery.resume_services()
            command.assert_not_called()

    def test_restart_failure_attempts_remaining_units(self):
        def command(args,**kwargs):
            if args[-1]=='nginx.service':raise subprocess.CalledProcessError(1,args)
        with patch.object(recovery,'command',side_effect=command) as calls:
            self.assertEqual(recovery.restart_units(['masspanel.service','nginx.service']),['nginx.service'])
            self.assertEqual(calls.call_count,2)
