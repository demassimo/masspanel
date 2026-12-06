#!/usr/bin/env python3
"""Readiness after a full installer run, only on the isolated MassPanel lab VM."""
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import urllib.error
import urllib.request
from email.message import EmailMessage

assert os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST')=='1'
state=json.loads(Path('/etc/masspanel/installation-complete.json').read_text())
assert state['phase']=='complete' and 'security' in state['completed_steps']
backup=Path(state['backup'])
manifest=json.loads((backup/'manifest.json').read_text())
archives=list(backup.glob('*.tar.gz'));assert len(archives)==1
assert hashlib.sha256(archives[0].read_bytes()).hexdigest()==manifest['sha256']
assert json.loads(Path('/etc/masspanel/network.json').read_text())['public_ip']=='8.8.8.8'
firewall=subprocess.check_output(['ufw','status'],text=True)
assert 'Status: active' in firewall and '22/tcp' in firewall and '53/udp' in firewall
jails=subprocess.check_output(['fail2ban-client','status'],text=True)
assert all(jail in jails for jail in ('sshd','masspanel-auth','grommunio-web-auth','postfix-sasl'))
subprocess.run(['nft','list','table','inet','masspanel'],check=True,stdout=subprocess.DEVNULL)
# The standard harmless antivirus test signature exercises Rspamd -> ClamAV.
message=EmailMessage();message['From']='test@example.test';message['To']='scan@example.test'
message['Subject']='Isolated antivirus acceptance';message.set_content('Lab scanner test')
message.add_attachment(b'X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*',maintype='application',subtype='octet-stream',filename='eicar.txt')
scan=subprocess.run(['rspamc','--json'],input=message.as_bytes(),capture_output=True,check=True)
result=json.loads(scan.stdout)
assert 'CLAM_VIRUS' in result.get('symbols',{}),result
assert result.get('action')=='reject',result
context=ssl.create_default_context()
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),urllib.request.HTTPSHandler(context=context))
base='https://panel.masspanel.test'
for path in ('/file-tool/','/database-tool/'):
    try: opener.open(base+path,timeout=20)
    except urllib.error.HTTPError as error: assert error.code in (401,403),error.code
    else: raise AssertionError('Tools must require authorization')
request=urllib.request.Request(base+'/api/login',data=json.dumps({'username':'labadmin','password':Path('/root/lab-panel-password').read_text()}).encode(),headers={'Content-Type':'application/json'})
with opener.open(request,timeout=30) as response: assert response.status==200
with opener.open(base+'/api/file-tool/open',timeout=30) as response:
    assert response.status==200 and '/file-tool' in response.url
print(json.dumps({'full_installation_marker':True,'configuration_backup_verified':True,'saved_public_ip':True,
                  'firewall_and_jails':True,'rspamd_clamav_virus_rejected':True,'file_manager_authenticated':True,
                  'anonymous_tools_denied':True,'tls':'system-trusted private lab CA'}))
