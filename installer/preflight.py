"""Read-only checks shared by CLI and web setup. No package or service changes."""
import os
import errno
import platform
import shutil
import socket
import subprocess
from pathlib import Path

from platforms import platform_for, read_os_release
from resolver import only_systemd_stub

CONFLICTS = {
    '/usr/local/directadmin': 'DirectAdmin', '/usr/local/cpanel': 'cPanel',
    '/usr/local/psa': 'Plesk', '/usr/local/hestia': 'Hestia',
    '/usr/local/CyberCP': 'CyberPanel', '/usr/local/lsws': 'OpenLiteSpeed',
    '/opt/psa': 'Plesk', '/etc/masspanel/masspanel.env': 'MassPanel runtime configuration', '/etc/masspanel/installation-complete.json': 'installed MassPanel',
    '/var/lib/masspanel/masspanel.db': 'existing MassPanel data',
    '/etc/nginx/sites-enabled': 'existing web configuration',
    '/var/lib/mysql/mysql': 'existing database server',
    '/etc/postfix/main.cf': 'existing mail server',
}
PORTS = (24, 25, 53, 80, 110, 143, 443, 465, 587, 993, 995, 3306, 5000, 6379, 8090, 8100, 8443, 10080, 10443, 11332, 11334)


def inspect_host(root=Path('/'), architecture=None, require_installable=True):
    root = Path(root)
    checks = []
    def add(name, ok, message):
        checks.append({'name': name, 'ok': bool(ok), 'message': message})
    try:
        profile = platform_for(read_os_release(root/'etc/os-release'), architecture or platform.machine())
        add('platform', True, profile['label']+' / '+profile['architecture'])
        if require_installable:
            add('release-gate', profile['installation'] == 'beta',
                'Existing beta install target' if profile['installation'] == 'beta' else
                'Candidate target: installation disabled until clean-VM hosting, mail and restore tests pass. Planning is available.')
    except (ValueError, OSError) as exc:
        profile = None
        add('platform', False, str(exc))
    add('root', os.geteuid() == 0, 'Installation requires root; planning does not.')
    add('systemd', (root/'run/systemd/system').is_dir(), 'A running systemd host is required; ordinary Docker containers are not install targets.')
    found = [name for path, name in CONFLICTS.items() if (root/path.lstrip('/')).exists()]
    add('clean-server', not found, 'Found: '+', '.join(found) if found else 'No recognized hosting installations or database/mail state found.')
    free = shutil.disk_usage(root).free
    add('disk', free >= 15*1024**3, 'At least 15 GiB free required; %.1f GiB available.' % (free/1024**3))
    try:
        mem = int(next(line.split()[1] for line in (root/'proc/meminfo').read_text().splitlines() if line.startswith('MemTotal:')))*1024
        add('memory', mem >= 3.5*1024**3, 'At least 4 GB nominal RAM required; %.1f GiB usable.' % (mem/1024**3))
    except (OSError, ValueError, StopIteration):
        add('memory', False, 'Cannot determine physical memory.')
    # A fixture root never probes the actual developer machine's sockets.
    if root == Path('/'):
        existing_firewall = subprocess.run(['systemctl','is-active','--quiet','firewalld'], check=False).returncode == 0
        add('firewall', not existing_firewall, 'Active firewalld requires review before configuring UFW.' if existing_firewall else 'No competing active firewalld manager.')
        occupied = []
        default_stub = only_systemd_stub()
        for port in PORTS:
            for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM) if port == 53 else (socket.SOCK_STREAM,):
                for family, address in ((socket.AF_INET, '0.0.0.0'), (socket.AF_INET6, '::')):
                    if family == socket.AF_INET6 and not socket.has_ipv6: continue
                    try:
                        with socket.socket(family, kind) as sock:
                            if family == socket.AF_INET6: sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                            sock.bind((address, port))
                    except OSError as exc:
                        if port == 53 and family == socket.AF_INET and default_stub and exc.errno == errno.EADDRINUSE:
                            continue
                        if exc.errno not in (errno.EAFNOSUPPORT, errno.EADDRNOTAVAIL):
                            occupied.append(str(port)+('/udp' if kind == socket.SOCK_DGRAM else '/tcp')+('/v6' if family == socket.AF_INET6 else '/v4'))
        add('ports', not occupied, 'Unavailable ports: '+', '.join(occupied) if occupied else 'Required TCP/UDP ports are available.')
        if default_stub:
            add('dns-stub', True, 'Ubuntu systemd-resolved private loopback stub detected; BIND can listen on the server interfaces while the resolver remains in place.')
    return {'ok': all(item['ok'] for item in checks), 'platform': profile, 'checks': checks}
