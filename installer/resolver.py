"""Recognize Ubuntu's local resolver without accepting another DNS server."""
import os
from pathlib import Path
import subprocess


def only_systemd_stub(root=Path('/'), pid=None):
    root = Path(root)
    try:
        if pid is None:
            result = subprocess.run(
                ['systemctl', 'show', 'systemd-resolved.service', '--property=MainPID', '--value'],
                capture_output=True, text=True, check=True, timeout=10)
            pid = int(result.stdout.strip())
        if pid <= 1:
            return False
        owned = {os.readlink(fd) for fd in (root / f'proc/{pid}/fd').iterdir()}
        found = False
        for table in ('tcp', 'udp', 'tcp6', 'udp6'):
            for line in (root / 'proc/net' / table).read_text().splitlines()[1:]:
                fields = line.split()
                address, port = fields[1].split(':')
                if int(port, 16) != 53 or (table.startswith('tcp') and fields[3] != '0A'):
                    continue
                # /proc uses little-endian IPv4. Only resolved's standard stubs
                # may be replaced; any wildcard, IPv6 or additional listener fails.
                if table.endswith('6') or address not in {'3500007F', '3600007F'}:
                    return False
                if 'socket:[' + fields[9] + ']' not in owned:
                    return False
                found = True
        return found
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return False
