#!/usr/bin/env python3
"""Final installer stages. Called by the journaled installation engine."""
import ipaddress
import json
import os
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path
from mail_health import check_mail
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
from host_runtime import php_runtime


def run(command, **kwargs):
    return subprocess.run(command,check=True,**kwargs)


def identity():
    address = str(ipaddress.IPv4Address(os.environ['MASSPANEL_PUBLIC_IP']))
    network = Path('/etc/masspanel/network.json')
    network.write_text(json.dumps({'public_ip': address})+'\n')
    network.chmod(0o644)
    environment = Path('/etc/masspanel/masspanel.env')
    lines = [line for line in environment.read_text().splitlines() if not line.startswith('MASSPANEL_PUBLIC_IP=')]
    environment.write_text('\n'.join(lines)+ '\nMASSPANEL_PUBLIC_IP='+address+'\n')
    values = {'public_url':'https://'+os.environ['MASSPANEL_PANEL_HOST'],
              'mail_hostname':os.environ['MASSPANEL_MAIL_HOST'],
              'panel_name':os.environ['MASSPANEL_PANEL_NAME'],
              'company_name':os.environ['MASSPANEL_PANEL_NAME'],
              'support_email':os.environ['MASSPANEL_CERT_EMAIL']}
    with sqlite3.connect('/var/lib/masspanel/masspanel.db') as connection:
        for key,value in values.items():
            connection.execute('INSERT INTO panel_settings(setting_key,setting_value,updated_at) VALUES(?,?,?) '
                               'ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value,updated_at=excluded.updated_at',
                               (key,value,'installer'))


def certificates():
    run(['/usr/local/libexec/masspanel-helper'], input=json.dumps({'operation':'website_access_sync','url':'https://'+os.environ['MASSPANEL_PANEL_HOST'],'domains':[]}), text=True)
    for operation,key in (('panel_certificate','MASSPANEL_PANEL_HOST'),('mail_certificate','MASSPANEL_MAIL_HOST')):
        payload = {'operation':operation,'hostname':os.environ[key],'email':os.environ['MASSPANEL_CERT_EMAIL']}
        run(['/usr/local/libexec/masspanel-helper'],input=json.dumps(payload),text=True)


def health():
    run(['nginx','-t'])
    run(['systemctl','restart','masspanel','nginx'])
    # systemctl with multiple units reports success when only one is active.
    for service in ('masspanel','nginx','mariadb','named','postfix','saslauthd',
                    'grommunio-admin-api','gromox-http','gromox-imap','gromox-pop3',
                    'gromox-zcore','gromox-midb','gromox-istore','gromox-event',
                    'gromox-delivery','gromox-delivery-queue',php_runtime()['service'],'rspamd',
                    'redis-server','masspanel-filebrowser','clamav-daemon','clamav-freshclam',
                    'fail2ban','masspanel-firewall','cron','masspanel-operations.timer',
                    'masspanel-updater.timer','certbot.timer'):
        run(['systemctl','is-active','--quiet',service])
    run(['fail2ban-client','ping'])
    run(['clamdscan','--fdpass','--no-summary','/etc/hostname'])
    run(['grommunio-admin','domain','query'], stdout=subprocess.DEVNULL)
    check_mail(os.environ['MASSPANEL_MAIL_HOST'])
    # Public HTTPS verifies certificate trust and hostname; no insecure TLS bypass.
    base = 'https://'+os.environ['MASSPANEL_PANEL_HOST']
    with urllib.request.urlopen(base,timeout=30) as response:
        if response.status != 200: raise RuntimeError('Panel HTTPS check failed.')
    body = json.dumps({'username':os.environ['MASSPANEL_ADMIN_USER'],
                       'password':os.environ['MASSPANEL_ADMIN_PASSWORD']}).encode()
    request = urllib.request.Request(base+'/api/login',data=body,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=30) as response:
        if response.status != 200: raise RuntimeError('Administrator login check failed.')
    # Exercise the service user's privileged helper, not just root's shell.
    run(['runuser','-u','masspanel','--','sudo','-n','/usr/local/libexec/masspanel-helper'],
        input='{"operation":"service_list"}',text=True,stdout=subprocess.DEVNULL)
    run(['/usr/local/libexec/masspanel-write-runtime-lock'])
    Path('/etc/masspanel/installer.env').unlink(missing_ok=True)
    if Path('/etc/systemd/system/masspanel-installer.service').exists():
        run(['systemctl','disable','masspanel-installer.service'])
        run(['systemd-run','--unit=masspanel-installer-shutdown','--on-active=2m',
             '/usr/bin/systemctl','stop','masspanel-installer.service'])


if __name__ == '__main__':
    {'identity':identity,'certificates':certificates,'health':health}[sys.argv[1]]()
