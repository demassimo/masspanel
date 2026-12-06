#!/usr/bin/env python3
"""Prefer distribution-supported hybrid TLS without replacing keys or OpenSSL."""
import os
import sys
import subprocess
from pathlib import Path

CONFIG = Path('/etc/nginx/conf.d/masspanel-crypto.conf')


def policy(groups):
    selected = 'X25519MLKEM768:X25519:prime256v1:secp384r1' if 'X25519MLKEM768' in groups else 'auto'
    return ('# MassPanel: prefer supported hybrid TLS; retain classical client compatibility.\n'
            '# Applies at http scope; an explicit per-site policy takes precedence.\n'
            f'ssl_ecdh_curve {selected};\n')


def configure_postfix(groups):
    # Postfix has its own group list and does not inherit OpenSSL's defaults.
    # Preserve the operator's existing classical list; add only a supported group.
    path = Path('/etc/postfix/main.cf')
    if 'X25519MLKEM768' not in groups or not path.is_file():
        return
    old = path.read_bytes()
    info = path.stat()
    curves = subprocess.check_output(['/usr/sbin/postconf', '-h', 'tls_eecdh_auto_curves'], text=True).strip()
    if 'X25519MLKEM768' in curves.replace(',', ' ').replace(':', ' ').split():
        return
    try:
        subprocess.run(['/usr/sbin/postconf', '-e', 'tls_eecdh_auto_curves = X25519MLKEM768 ' + curves], check=True)
        subprocess.run(['/usr/sbin/postfix', 'check'], check=True, capture_output=True)
    except BaseException:
        temporary = path.with_suffix('.masspanel-restore')
        temporary.write_bytes(old)
        os.chmod(temporary, info.st_mode & 0o777)
        os.chown(temporary, info.st_uid, info.st_gid)
        os.replace(temporary, path)
        raise


def main():
    if os.geteuid() != 0:
        raise SystemExit('Run only as root on the installation target.')
    result = subprocess.run(['/usr/bin/openssl', 'list', '-tls-groups', '-tls1_3'], capture_output=True, text=True, check=False)
    groups = result.stdout if result.returncode == 0 else ''
    if '--mail-only' in sys.argv[1:]:
        configure_postfix(groups)
        return
    previous = CONFIG.read_bytes() if CONFIG.exists() else None
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    temporary = CONFIG.with_suffix('.tmp')
    try:
        temporary.write_text(policy(groups))
        temporary.chmod(0o644)
        os.replace(temporary, CONFIG)
        subprocess.run(['/usr/sbin/nginx', '-t'], check=True, capture_output=True)
    except BaseException:
        if previous is None:
            CONFIG.unlink(missing_ok=True)
        else:
            temporary.write_bytes(previous)
            temporary.chmod(0o644)
            os.replace(temporary, CONFIG)
        raise
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
