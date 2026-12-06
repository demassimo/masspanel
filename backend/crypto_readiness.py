"""Fixed local probes: no user-selected hosts, commands, keys or remote traffic."""
import json
import re
import subprocess
import time
from pathlib import Path

PQ_SSH = ('mlkem768x25519-sha256', 'sntrup761x25519-sha512', 'sntrup761x25519-sha512@openssh.com')
TLS_GROUP = 'X25519MLKEM768'


def command(args, timeout=5):
    try:
        result = subprocess.run(args, input='', capture_output=True, text=True, timeout=timeout, check=False)
        return result.returncode, (result.stdout + result.stderr)[:16384]
    except (OSError, subprocess.TimeoutExpired):
        return -1, ''


def tls_probe(port, hostname, starttls=None):
    args = ['/usr/bin/openssl', 's_client', '-connect', f'127.0.0.1:{port}',
            '-servername', hostname, '-tls1_3', '-groups', TLS_GROUP, '-brief']
    if starttls:
        args += ['-starttls', starttls]
    _, output = command(args)
    # OpenSSL may return EOF after a completed handshake. Require the actual
    # negotiated protocol/group, not a successful process exit or group listing.
    matched = bool(re.search(r'Protocol(?: version)?\s*:\s*TLSv1\.3', output) and
                   re.search(r'(?:Negotiated TLS1\.3 group|Server Temp Key|Peer Temp Key)\s*:\s*X25519MLKEM768\b', output))
    return {'port': port, 'status': 'verified' if matched else 'unverified',
            'group': TLS_GROUP if matched else None}


def collect():
    stamp = int(time.time())
    rc, effective = command(['/usr/sbin/sshd', '-T'])
    configured = next((line.split(None, 1)[1].split(',') for line in effective.splitlines()
                       if line.startswith('kexalgorithms ')), []) if rc == 0 else []
    algorithms = [a for a in configured if a in PQ_SSH]
    _, version = command(['/usr/bin/openssl', 'version'])
    rc, groups = command(['/usr/bin/openssl', 'list', '-tls-groups', '-tls1_3'])
    tls_supported = rc == 0 and TLS_GROUP in groups
    match = re.search(r'OpenSSL (\d+)\.(\d+)', version)
    old_library = bool(match and tuple(map(int, match.groups())) < (3, 5))
    mail_host = 'localhost'
    try:
        host = json.loads(Path('/etc/masspanel/grommunio.json').read_text()).get('mail_hostname', '')
        # Native bootstrap stores hostname; old installations may use mail_hostname.
        host = host or json.loads(Path('/etc/masspanel/grommunio.json').read_text()).get('hostname', '')
        if re.fullmatch(r'[a-zA-Z0-9.-]{1,253}', host):
            mail_host = host
    except (OSError, ValueError):
        pass
    services = []
    for name, port, hostname, starttls in (
            ('Panel HTTPS', 8443, 'localhost', None),
            ('Webmail HTTPS', 443, mail_host, None),
            ('SMTP submission', 587, mail_host, 'smtp'),
            ('IMAP', 993, mail_host, None)):
        result = tls_probe(port, hostname, starttls) if tls_supported else dict(port=port, status='unsupported' if old_library else 'unverified', group=None)
        services.append(dict(name=name, **result))
    return dict(checked_at=stamp, openssl=version.strip() if version else 'unknown',
                ssh=dict(status='configured' if algorithms else 'unverified', algorithms=algorithms),
                tls=services, signature_migration='pending',
                note='Hybrid key exchange protects compatible connections against harvest-now-decrypt-later attacks. '
                     'SSH results show effective configuration; TLS results are local forced-group handshakes, not certificate or public reachability validation. '
                     'RSA, ECDSA and Ed25519 signatures remain classical. Older clients may negotiate classical connections.')


if __name__ == '__main__':
    print(json.dumps(collect()))
