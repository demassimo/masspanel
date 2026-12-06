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
