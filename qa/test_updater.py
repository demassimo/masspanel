"""Rollback scheduler behavior, with all host service operations isolated."""
import importlib.util
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('updater_test', Path(__file__).resolve().parents[1]/'updater/masspanel-updater.py')
u = importlib.util.module_from_spec(spec); spec.loader.exec_module(u)

class RollbackTimerTests(unittest.TestCase):
    def test_health_rejects_stopped_nginx_even_when_panel_is_active(self):
        def run(args, **kwargs):
            if args[-3:] == ['is-active','--quiet','nginx']:
                raise subprocess.CalledProcessError(3,args)
        with patch.object(u,'run',side_effect=run) as commands:
            with self.assertRaises(subprocess.CalledProcessError):
                u.healthcheck()
        self.assertFalse(any('curl' in call.args[0][0] for call in commands.call_args_list))

    def exercise(self, active, included):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); snapshot=root/'snapshot.tar.gz'
            timer=root/'etc/systemd/system/masspanel-operations.timer'
            timer.parent.mkdir(parents=True);timer.write_text('fixture')
            with tarfile.open(snapshot,'w:gz') as archive:
                if included:
                    for name in ('etc/systemd/system/masspanel-operations.timer', 'etc/systemd/system/masspanel-operations.service', 'usr/local/sbin/masspanel-recovery'):
                        item=tarfile.TarInfo(name); archive.addfile(item)
            calls=[]
            def run(command, **kwargs):
                calls.append(command)
                return subprocess.CompletedProcess(command, 0 if active or 'is-active' not in command else 3)
            with patch.object(u,'Path',side_effect=lambda value: root/str(value).lstrip('/')), patch.object(u,'run',side_effect=run):
                u.restore(snapshot)
            starts=[command for command in calls if command[1:]==['start','masspanel-operations.timer']]
            self.assertEqual(bool(starts),active and included)
            self.assertEqual(timer.exists(),included)

    def test_active_timer_resumes_after_manual_restore(self):self.exercise(True,True)
    def test_inactive_timer_stays_inactive(self):self.exercise(False,True)
    def test_rollback_to_release_without_worker_removes_timer(self):self.exercise(True,False)


class UpdateSafetyTests(unittest.TestCase):
    def test_stable_follows_same_version_beta_and_numbered_betas_sort(self):
        self.assertGreater(u.version_key('2026.12.06.1'),u.version_key('2026.12.06.1-beta'))
        self.assertGreater(u.version_key('2026.12.06.1-beta.10'),u.version_key('2026.12.06.1-beta.2'))

    def test_backup_failure_resumes_panel_and_file_service_without_installing(self):
        calls=[]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            def extract(archive,destination):
                (destination/'VERSION').write_text('2026.12.06.1-beta')
                (destination/'deploy').mkdir();(destination/'deploy/update.sh').write_text('fixture')
            def run(args,**kwargs):
                calls.append(args);return subprocess.CompletedProcess(args,0)
            with patch.object(u,'ROOT',root),patch.object(u,'run',side_effect=run),patch.object(u.os,'geteuid',return_value=0),patch.object(u,'verify_manifest',return_value=('2026.12.06.1-beta',{})),patch.object(u,'download'),patch.object(u,'safe_extract',side_effect=extract),patch.object(u,'write_status'),patch.object(u,'backup',side_effect=RuntimeError('disk full')):
                with self.assertRaisesRegex(RuntimeError,'disk full'):u.apply({'fixture':True})
        self.assertIn(['/usr/bin/systemctl','stop','masspanel'],calls)
        self.assertIn(['/usr/bin/systemctl','start','masspanel'],calls)
        self.assertIn(['/usr/bin/systemctl','start','masspanel-filebrowser'],calls)
        self.assertFalse(any(args[0]=='/usr/bin/bash' for args in calls))

class WebmailHealthTests(unittest.TestCase):
    def test_managed_webmail_uses_local_routing_and_rejects_redirects(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('opt/masspanel/frontend/index.html','etc/masspanel/grommunio.json'):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture')
            commands=[]
            def run(args, **kwargs):
                commands.append(args)
                output='mail.example.test' if args[0].endswith('postconf') else '302' if '--write-out' in args else ''
                return subprocess.CompletedProcess(args,0,stdout=output)
            with patch.object(u,'Path',side_effect=lambda value:root/str(value).lstrip('/')),patch.object(u,'run',side_effect=run):
                with self.assertRaisesRegex(RuntimeError,'webmail login page'):u.healthcheck()
            web=commands[-1]
            self.assertIn('mail.example.test:443:127.0.0.1',web)
            self.assertIn('--cacert',web)
            self.assertNotIn('--insecure',web)
            self.assertNotIn('--location',web)
