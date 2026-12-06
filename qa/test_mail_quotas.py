"""Native mail quota mapping and secret transport; no live host commands."""
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('quota_helper',Path(__file__).resolve().parents[1]/'backend/helper.py')
h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)

class NativeMailTests(unittest.TestCase):
    def test_mailbox_password_uses_stdin_never_process_arguments(self):
        secret='Spaces and $literal secret!'
        with patch.object(h,'run') as run:
            h.grommunio_set_password('hello@example.com',secret)
        args,kwargs=run.call_args
        self.assertNotIn(secret,' '.join(args[0]))
        self.assertEqual(args[1],secret+'\n')
        self.assertIn('--password-stdin',args[0])

    def test_line_break_password_is_rejected_before_invoking_cli(self):
        with patch.object(h,'run') as run:
            with self.assertRaises(SystemExit):h.grommunio_set_password('hello@example.com','valid-looking-secret\ninjected')
        run.assert_not_called()

    def test_quota_updates_send_receive_and_storage_and_can_clear_limits(self):
        values=h.grommunio_quota_options(512)
        self.assertIn('prohibitreceivequota=524288',values)
        self.assertIn('prohibitsendquota=524288',values)
        storage=int(next(v.split('=')[1] for v in values if v.startswith('storagequotalimit=')))
        self.assertGreater(storage,524288)
        self.assertEqual(h.grommunio_quota_options(0), ['--remove-property', 'prohibitsendquota', '--remove-property', 'prohibitreceivequota', '--remove-property', 'storagequotalimit'])

    def test_invalid_quota_rejected_before_mail_mutation(self):
        for value in (-1,1048577,'512',True,None):
            with self.subTest(value=value),patch.object(h,'run') as run,patch.object(h.subprocess,'run') as process:
                with self.assertRaises(SystemExit):h.grommunio_email_create({'quota_mb':value})
                run.assert_not_called();process.assert_not_called()

    def test_bad_password_rejected_before_create_or_modify(self):
        for operation in (h.grommunio_email_create, h.grommunio_email_update):
            with patch.object(h, "run") as run, patch.object(h.subprocess, "run") as process:
                with self.assertRaises(SystemExit): operation({"full_email":"hello@example.com", "password":"bad secret with\nnewline"})
                run.assert_not_called(); process.assert_not_called()

    def test_create_and_update_apply_quota_to_the_real_cli(self):
        payload={'full_email':'hello@example.com','password':'A safe example password','quota_mb':512}
        for operation in (h.grommunio_email_create,h.grommunio_email_update):
            with self.subTest(operation=operation.__name__),patch.object(h,'run') as run,patch.object(h.subprocess,'run',return_value=subprocess.CompletedProcess([],0)),patch.object(h,'set_mailbox_web_access') as access:
                operation(payload)
                access.assert_called_once_with('hello@example.com',True)
                calls=[c.args[0] for c in run.call_args_list]
                self.assertTrue(any('prohibitreceivequota=524288' in c for c in calls))
                self.assertFalse(any(payload['password'] in ' '.join(c) for c in calls))

class ApplicationSecretTests(unittest.TestCase):
    def test_php_application_passwords_use_private_pipe(self):
        secret='private database and admin secret!'
        with patch.object(h,'run') as run:
            h.php_with_private_arguments('alice','/home/alice/occ',['maintenance:install','--admin-pass='+secret])
        args,kwargs=run.call_args
        self.assertNotIn(secret,' '.join(args[0]))
        self.assertIn(secret,args[1])


class AccountPasswordSafetyTests(unittest.TestCase):
    def test_control_characters_rejected_before_account_creation(self):
        for bad in ('safe-looking\nextra-record', 'safe-looking\rsecret', 'safe-looking\x00secret'):
            with patch.object(h.pwd,'getpwnam',side_effect=KeyError),patch.object(h,'run') as run:
                with self.assertRaises(SystemExit):h.create_user({'username':'alice','password':bad})
                run.assert_not_called()

    def test_control_characters_rejected_before_password_change(self):
        with patch.object(h.pwd,'getpwnam'),patch.object(h,'run') as run:
            with self.assertRaises(SystemExit):h.mutate({'username':'alice','password':'safe-looking\nextra-record'},'password')
            run.assert_not_called()
