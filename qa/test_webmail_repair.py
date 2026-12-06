import hashlib
import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('webmail_repair',ROOT/'deploy/repair-webmail-runtime.py')
repair=importlib.util.module_from_spec(spec);spec.loader.exec_module(repair)


class WebmailRepairTests(unittest.TestCase):
    def test_only_exact_obsolete_replacement_is_repaired(self):
        legacy=(ROOT/'deploy/runtime-patches/class.webappauthentication.php').read_bytes()
        self.assertTrue(repair.needs_repair(legacy))
        self.assertFalse(repair.needs_repair(legacy+b'\n// operator customization'))
        self.assertFalse(repair.needs_repair(b'<?php /* current vendor authentication */'))

    def test_archive_reads_only_the_regular_vendor_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'package.tar'
            content=b'<?php /* retain vendor MFA behavior */'
            with tarfile.open(path,'w') as tar:
                member=tarfile.TarInfo('./'+str(repair.AUTH).lstrip('/'));member.size=len(content)
                tar.addfile(member,io.BytesIO(content))
                extra=tarfile.TarInfo('../../outside');extra.size=3;tar.addfile(extra,io.BytesIO(b'bad'))
            self.assertEqual(repair.extract_auth(path),content)
            self.assertFalse((Path(folder)/'outside').exists())
            with tarfile.open(path,'w') as tar:
                member=tarfile.TarInfo(str(repair.AUTH).lstrip('/'));member.type=tarfile.SYMTYPE;member.linkname='/etc/shadow';tar.addfile(member)
            with self.assertRaises(RuntimeError):repair.extract_auth(path)

    def test_updater_does_not_overwrite_vendor_authentication(self):
        text=(ROOT/'deploy/update.sh').read_text()
        self.assertNotIn('install -m 0644 -o root -g root "$stage/deploy/runtime-patches/class.webappauthentication.php"',text)
        self.assertIn('repair-webmail-runtime.py',text)

    def test_guard_preserves_vendor_mfa_code_and_is_idempotent(self):
        vendor=b'<?php require "class.webappkeycloak.php"; class WebAppAuthentication { public static function login($username, $pass) { /* native code */ } public static function authenticateWithPostedCredentials() { if (self::isKeycloakConfigured()) return false; }}'
        guarded=repair.guarded_auth(vendor)
        self.assertEqual(guarded.replace(repair.GUARD,b''),vendor)
        self.assertEqual(repair.guarded_auth(guarded),guarded)
        self.assertIn(b'masspanel-suspended-mailboxes',guarded)
        self.assertIn(b'masspanel-disabled-webmail',guarded)
        with self.assertRaises(RuntimeError):repair.guarded_auth(b'<?php /* changed vendor entry point */')
