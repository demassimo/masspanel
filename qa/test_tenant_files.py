import importlib.util
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('tenant_files', ROOT/'backend/tenant_files.py')
files = importlib.util.module_from_spec(spec); spec.loader.exec_module(files)
spec = importlib.util.spec_from_file_location('tenant_helper', ROOT/'backend/helper.py')
helper = importlib.util.module_from_spec(spec); spec.loader.exec_module(helper)


class TenantFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.home = self.root/'home'; self.home.mkdir()
        self.outside = self.root/'outside'; self.outside.mkdir()
        self.sentinel = self.outside/'sentinel'; self.sentinel.write_text('preserve')
        self.fd = os.open(self.home, os.O_RDONLY | os.O_DIRECTORY)

    def tearDown(self):
        os.close(self.fd); self.temp.cleanup()

    def perform(self, operation, **values):
        files.perform(self.fd, {'operation': operation, **values})

    def mapped_open(self, path, flags, *args, **kwargs):
        return self.real_open(self.home if path == '/home' else path, flags, *args, **kwargs)

    def test_private_home_parent_allows_owned_file_operations(self):
        (self.home/'alice').mkdir()
        account = SimpleNamespace(pw_name='alice', pw_uid=os.geteuid())
        self.real_open = os.open
        self.home.chmod(0o111)
        try:
            with patch.object(files.os, 'open', side_effect=self.mapped_open) as opened:
                with files.hosting_home(account) as home:
                    files.perform(home, {'operation':'mkdir','path':'domains/example.com/public_html/wp-content/mu-plugins'})
                    files.perform(home, {'operation':'write','path':'domains/example.com/public_html/wp-content/mu-plugins/test.php','content':'safe'})
                self.assertTrue(opened.call_args_list[0].args[1] & os.O_PATH)
            self.assertEqual((self.home/'alice/domains/example.com/public_html/wp-content/mu-plugins/test.php').read_text(), 'safe')
            self.assertEqual(self.home.stat().st_mode & 0o777, 0o111)
        finally:
            self.home.chmod(0o755)

    def test_private_home_traversal_rejects_symlink_and_foreign_owner(self):
        (self.home/'alice').symlink_to(self.outside, target_is_directory=True)
        account = SimpleNamespace(pw_name='alice', pw_uid=os.geteuid())
        self.real_open = os.open
        with patch.object(files.os, 'open', side_effect=self.mapped_open):
            with self.assertRaises(OSError), files.hosting_home(account): pass
        (self.home/'alice').unlink(); (self.home/'alice').mkdir()
        account.pw_uid = os.geteuid() + 1
        with patch.object(files.os, 'open', side_effect=self.mapped_open):
            with self.assertRaisesRegex(RuntimeError, 'ownership'), files.hosting_home(account): pass

    def test_absolute_and_traversal_paths_rejected(self):
        for path in ('/etc/cron.d/x', '../outside', 'a/../../outside', 'a//b', '.', 'a/./b', ''):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.perform('write', path=path, content='bad')

    def test_symlink_parent_rejected_for_writes_and_mkdir(self):
        (self.home/'escape').symlink_to(self.outside, target_is_directory=True)
        for operation, values in [('write', {'path':'escape/sentinel', 'content':'bad'}), ('mkdir', {'path':'escape/new'})]:
            with self.subTest(operation=operation), self.assertRaises(OSError): self.perform(operation, **values)
        self.assertEqual(self.sentinel.read_text(), 'preserve')
        self.assertFalse((self.outside/'new').exists())

    def test_symlink_destination_rejected(self):
        (self.home/'file').symlink_to(self.sentinel)
        with self.assertRaises(ValueError): self.perform('write', path='file', content='bad')
        self.assertEqual(self.sentinel.read_text(), 'preserve')

    def test_old_predictable_temp_symlink_is_never_used(self):
        (self.home/'.user.ini.new').symlink_to(self.sentinel)
        self.perform('write', path='.user.ini', content='memory_limit=64M', mode=0o640)
        self.assertEqual(self.sentinel.read_text(), 'preserve')
        self.assertEqual((self.home/'.user.ini').stat().st_mode & 0o777, 0o640)

    def test_atomic_replace_does_not_mutate_hardlink_target(self):
        os.link(self.sentinel, self.home/'hardlink')
        self.perform('write', path='hardlink', content='new')
        self.assertEqual(self.sentinel.read_text(), 'preserve')
        self.assertEqual((self.home/'hardlink').read_text(), 'new')

    def test_rename_race_keeps_write_on_opened_directory(self):
        parent = self.home/'parent'; parent.mkdir()
        replace = os.replace
        def race(source, target, **kwargs):
            parent.rename(self.home/'original')
            parent.symlink_to(self.outside, target_is_directory=True)
            return replace(source, target, **kwargs)
        with patch.object(files.os, 'replace', side_effect=race):
            self.perform('write', path='parent/sentinel', content='new')
        self.assertEqual(self.sentinel.read_text(), 'preserve')
        self.assertEqual((self.home/'original/sentinel').read_text(), 'new')

    def test_reset_unlinks_symlinks_without_removing_target(self):
        webroot = self.home/'web'; webroot.mkdir()
        (webroot/'outside').symlink_to(self.outside, target_is_directory=True)
        self.perform('reset_website', path='web')
        self.assertEqual(self.sentinel.read_text(), 'preserve')
        self.assertEqual([p.name for p in webroot.iterdir()], ['index.html'])

    def test_recursive_removal_does_not_follow_nested_symlink(self):
        (self.home/'web').mkdir(); (self.home/'web/link').symlink_to(self.outside)
        self.perform('remove', path='web')
        self.assertFalse((self.home/'web').exists())
        self.assertEqual(self.sentinel.read_text(), 'preserve')

    def test_existing_domain_is_never_adopted_or_cleared(self):
        self.perform('create_website', path='site.test', content='original')
        with self.assertRaises(FileExistsError): self.perform('create_website', path='site.test', content='bad')
        self.assertEqual((self.home/'domains/site.test/public_html/index.html').read_text(), 'original')

    def test_domain_parent_symlink_does_not_create_external_directories(self):
        (self.home/'domains').symlink_to(self.outside)
        with self.assertRaises(OSError): self.perform('create_website', path='site.test', content='bad')
        self.assertFalse((self.outside/'site.test').exists())

    def test_cron_log_symlink_and_fifo_rejected(self):
        logs = self.home/'logs'; logs.mkdir()
        log = logs/'cron.log'; log.symlink_to(self.sentinel)
        with self.assertRaises(OSError): self.perform('cron_log')
        log.unlink(); os.mkfifo(log)
        with self.assertRaises((OSError, ValueError)): self.perform('cron_log')
        self.assertEqual(self.sentinel.read_text(), 'preserve')

    def test_existing_log_contents_are_preserved(self):
        self.perform('cron_log'); log=self.home/'logs/cron.log'; log.write_text('previous output')
        self.perform('cron_log'); self.assertEqual(log.read_text(),'previous output')

    def test_exclusive_data_directory_preserves_existing_data(self):
        self.perform('mkdir', path='nextcloud-data/site.test', exclusive=True)
        with self.assertRaises(FileExistsError): self.perform('mkdir', path='nextcloud-data/site.test', exclusive=True)

    def test_worker_cli_refuses_root(self):
        with patch.object(files.os, 'getuid', return_value=0), self.assertRaisesRegex(RuntimeError, 'never root'):
            files.main()

    def test_helper_uses_unprivileged_isolated_python(self):
        account=SimpleNamespace(pw_name='alice', pw_uid=1001, pw_dir='/home/alice')
        with patch.object(helper,'run') as command:
            helper.tenant_file_operation(account, 'mkdir', path='tmp')
        self.assertEqual(command.call_args.args[0], ['/usr/sbin/runuser','-u','alice','--','/usr/bin/python3','-I','/usr/local/libexec/tenant_files.py'])

    def test_helper_rejects_system_account(self):
        account=SimpleNamespace(pw_name='root',pw_uid=0,pw_dir='/root')
        with patch.object(helper,'run') as command, self.assertRaises(SystemExit):
            helper.tenant_file_operation(account,'mkdir',path='tmp')
        command.assert_not_called()

    def test_pinned_directory_rejects_ancestor_symlink(self):
        (self.home/'link').symlink_to(self.outside)
        with self.assertRaises(OSError), helper.pinned_directory(self.home/'link'):
            self.fail('Unsafe directory opened')

    def test_pinned_directory_survives_rename(self):
        parent=self.home/'parent';parent.mkdir();(parent/'data').write_text('original')
        with helper.pinned_directory(parent) as descriptor:
            parent.rename(self.home/'saved');parent.symlink_to(self.outside)
            fd=os.open('data',os.O_RDONLY,dir_fd=descriptor)
            with os.fdopen(fd) as stream:self.assertEqual(stream.read(),'original')

    def test_mount_identity_matches_same_directory(self):
        with helper.pinned_directory(self.home) as descriptor:
            self.assertEqual(helper.mount_id(descriptor),helper.mount_id(self.fd))

    def test_workspace_os_error_returns_controlled_failure(self):
        with patch.object(helper,'_filebrowser_workspace_sync',side_effect=OSError('private detail')):
            import contextlib,io
            output=io.StringIO()
            with contextlib.redirect_stdout(output),self.assertRaises(SystemExit): helper.filebrowser_workspace_sync({})
            self.assertNotIn('private detail',output.getvalue())
