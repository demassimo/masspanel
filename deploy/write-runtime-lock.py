#!/usr/bin/env python3
"""Record installed versions; this is an inventory, not a source or support certification."""
import datetime as dt
import json
import platform
import subprocess
from pathlib import Path

PACKAGES = ('nginx','python3','openssl','sudo','ca-certificates','fail2ban','nftables',
            'ufw','postfix','mariadb-server','bind9','restic','rclone','certbot',
            'gromox','grommunio-web','grommunio-admin-api','grommunio-sync',
            'grommunio-dav','grommunio-common','rspamd','clamav-daemon','redis-server',
            'php8.1-fpm','php8.2-fpm','php8.3-fpm','php8.4-fpm')


def inventory():
    versions = {}; sources = {}
    for package in PACKAGES:
        result = subprocess.run(['/usr/bin/dpkg-query','-W',
            '-f=${db:Status-Status}\t${Version}\t${source:Package}\t${source:Version}',package],
            text=True,capture_output=True)
        fields = result.stdout.strip().split('\t')
        if result.returncode == 0 and len(fields)==4 and fields[0]=='installed':
            versions[package] = fields[1]
            sources[package] = {'name':fields[2],'version':fields[3]}
    return versions, sources


def main():
    versions, sources = inventory()
    requirements = Path('/opt/masspanel/backend/requirements.txt')
    payload = {
        'created_at':dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        'os_release':platform.freedesktop_os_release(),
        'system_policy':'Installed versions recorded; distribution security updates remain enabled',
        'python_requirements':'Exact versions pinned in private virtual environment',
        'packages':versions, 'source_packages':sources,
        'source_verification':'Inventory only; corresponding source and local patches require separate verification',
        'requirements':requirements.read_text().splitlines() if requirements.is_file() else [],
    }
    target = Path('/var/lib/masspanel/runtime.lock.json')
    target.write_text(json.dumps(payload,indent=2)+'\n')
    target.chmod(0o600)


if __name__=='__main__':main()
