import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('database_helper',ROOT/'backend/helper.py')
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)

class DatabaseRollbackTests(unittest.TestCase):
    def test_existing_database_is_not_deleted_after_create_fails(self):
        created={}
        with patch.object(helper,'run',side_effect=SystemExit(1)),patch.object(helper.subprocess,'run') as cleanup:
            with self.assertRaises(SystemExit):helper.create_application_database('example','exampleuser','secret',created)
            helper.rollback_application_database('example','exampleuser',created)
            cleanup.assert_not_called()

    def test_user_collision_preserves_user_and_removes_only_new_database(self):
        created={}
        with patch.object(helper,'run',side_effect=[None,SystemExit(1)]),patch.object(helper.subprocess,'run') as cleanup:
            with self.assertRaises(SystemExit):helper.create_application_database('example','exampleuser','secret',created)
            helper.rollback_application_database('example','exampleuser',created)
            self.assertEqual(cleanup.call_args.kwargs['input'],'DROP DATABASE IF EXISTS `example`;')

    def test_grant_failure_cleans_both_new_objects(self):
        created={}
        with patch.object(helper,'run',side_effect=[None,None,SystemExit(1)]),patch.object(helper.subprocess,'run') as cleanup:
            with self.assertRaises(SystemExit):helper.create_application_database('example','exampleuser','secret',created)
            helper.rollback_application_database('example','exampleuser',created)
            self.assertIn('DROP USER',cleanup.call_args.kwargs['input'])

    def test_failed_private_sql_does_not_echo_password(self):
        import contextlib,io,subprocess
        output=io.StringIO()
        error=subprocess.CalledProcessError(1,['mariadb'],stderr="CREATE USER IDENTIFIED BY 'SECRET'; failure")
        with patch.object(helper.subprocess,'run',side_effect=error),contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit):helper.run(['mariadb'],"CREATE USER IDENTIFIED BY 'SECRET';")
        self.assertNotIn('SECRET',output.getvalue())
        self.assertIn('private command input',output.getvalue())
