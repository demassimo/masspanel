#!/usr/bin/env python3
"""Restore only the known obsolete MassPanel auth replacement from the exact vendor package.

Never replace an unknown/operator-modified file with vendor code. A narrow guard
preserves the rest of the installed source. The vendor authentication code
owns Keycloak/MFA behavior; MassPanel mailbox access is enforced via privileges.
"""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

AUTH = Path('/usr/share/grommunio-web/server/includes/core/class.webappauthentication.php')
LEGACY_SHA256 = 'b557ba9aad6aa5f7696e429f215c69e0aad3e0e47240ba23548803cf03a5a5d9'


def needs_repair(data):
    return hashlib.sha256(data).hexdigest() == LEGACY_SHA256


def extract_auth(archive):
    wanted = str(AUTH).lstrip('/')
    with tarfile.open(archive) as tar:
        matches = [m for m in tar if m.name.removeprefix('./') == wanted]
        if len(matches) != 1 or not matches[0].isfile() or matches[0].size > 1024 * 1024:
            raise RuntimeError('Vendor package lacks a safe authentication source file.')
        return tar.extractfile(matches[0]).read()


GUARD = b"""
        // MassPanel webmail access guard v1; preserve vendor authentication/MFA.
        foreach (['/etc/grommunio-web/masspanel-suspended-mailboxes', '/etc/grommunio-web/masspanel-disabled-webmail'] as $masspanelPolicy) {
            if (is_readable($masspanelPolicy) && in_array(strtolower($username), file($masspanelPolicy, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES), true)) {
                self::$_authenticated = false;
                self::$_errorCode = MAPI_E_LOGON_FAILED;
                return self::getErrorCode();
            }
        }
"""


def guarded_auth(data):
    if b'// MassPanel webmail access guard v1;' in data:
        return data
    anchor = b'public static function login($username, $pass) {'
    if data.count(anchor) != 1:
        raise RuntimeError('Unrecognized vendor login entrypoint; authentication was not replaced.')
    return data.replace(anchor, anchor + GUARD, 1)


def install_access_guard():
    if not AUTH.is_file():
        return False
    before = AUTH.read_bytes()
    after = guarded_auth(before)
    if after == before:
        return False
    fd, name = tempfile.mkstemp(prefix='.masspanel-auth-', suffix='.php', dir=AUTH.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(after); stream.flush(); os.fsync(stream.fileno())
        subprocess.run(['/usr/bin/php', '-l', name], check=True, capture_output=True, timeout=15)
        info = AUTH.stat(); os.chmod(name, info.st_mode & 0o777); os.chown(name, info.st_uid, info.st_gid)
        os.replace(name, AUTH)
    finally:
        Path(name).unlink(missing_ok=True)
    return True


def backfill_web_access():
    import sqlite3
    import fcntl
    database = Path('/var/lib/masspanel/masspanel.db')
    if not database.is_file():
        return
    # Updater stops the panel/worker, but use the same lock as the helper anyway.
    with Path('/etc/masspanel/webmail-access.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with sqlite3.connect('file:'+str(database)+'?mode=ro', uri=True) as db:
            addresses = [r[0] for r in db.execute('SELECT full_email FROM email_accounts WHERE allow_web=0')]
        if any(not isinstance(a,str) or not re.fullmatch(r'[A-Za-z0-9._%+~-]+@[A-Za-z0-9.-]+',a) for a in addresses):
            raise RuntimeError('Invalid stored mailbox policy.')
        path = Path('/etc/grommunio-web/masspanel-disabled-webmail')
        staged = path.with_suffix('.tmp');staged.write_text(''.join(a.lower()+'\n' for a in sorted(set(addresses))))
        staged.chmod(0o644);os.replace(staged,path)


def restore_vendor_auth():
    if not AUTH.is_file() or not needs_repair(AUTH.read_bytes()):
        return False
    version = subprocess.check_output(['dpkg-query', '-W', '-f=${Version}', 'grommunio-web'], text=True).strip()
    if not re.fullmatch(r'[0-9A-Za-z:~+.-]+', version):
        raise RuntimeError('Cannot identify installed webmail package version.')
    metadata = subprocess.check_output(['apt-cache', 'show', 'grommunio-web='+version], text=True)
    hashes = set(re.findall(r'^SHA256: ([a-f0-9]{64})$', metadata, re.M))
    if not hashes:
        raise RuntimeError('Exact installed webmail package metadata is unavailable; keep the rollback snapshot and refresh trusted package indexes.')
    with tempfile.TemporaryDirectory(prefix='masspanel-webmail-repair-') as directory:
        root = Path(directory)
        cached = list(Path('/var/cache/apt/archives').glob('grommunio-web_*.deb'))
        package = next((p for p in cached if hashlib.sha256(p.read_bytes()).hexdigest() in hashes), None)
        if package is None:
            subprocess.run(['apt-get', 'download', 'grommunio-web='+version], cwd=root, check=True, timeout=300)
            package = next((p for p in root.glob('*.deb') if hashlib.sha256(p.read_bytes()).hexdigest() in hashes), None)
        if package is None:
            raise RuntimeError('Exact vendor package checksum did not match trusted APT metadata.')
        archive = root/'package.tar'
        with archive.open('wb') as stream:
            subprocess.run(['dpkg-deb', '--fsys-tarfile', str(package)], stdout=stream, check=True, timeout=60)
        data = extract_auth(archive)
        if not data.startswith(b'<?php') or needs_repair(data):
            raise RuntimeError('Unexpected vendor authentication source.')
        check = root/'auth.php';check.write_bytes(data)
        subprocess.run(['/usr/bin/php', '-l', str(check)], check=True, capture_output=True, timeout=15)
        # Same-directory atomic replacement; the updater snapshot retains the old file.
        info = AUTH.stat()
        fd, name = tempfile.mkstemp(prefix='.masspanel-auth-', dir=AUTH.parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(data);stream.flush();os.fsync(stream.fileno())
            os.chmod(name, info.st_mode & 0o777)
            os.chown(name, info.st_uid, info.st_gid)
            os.replace(name, AUTH)
        finally:
            Path(name).unlink(missing_ok=True)
    return True


if __name__ == '__main__':
    if os.geteuid() != 0:
        raise SystemExit('Run only as root on the installation target.')
    repaired = restore_vendor_auth()
    guarded = install_access_guard()
    if AUTH.is_file():
        backfill_web_access()
    if repaired or guarded:
        # Clear existing workers' opcode caches after replacing the known old file.
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
        from host_runtime import php_runtime
        subprocess.run(['systemctl', 'reload', php_runtime()['service']], check=True)
        print('Preserved vendor authentication and installed mailbox access checks.')
