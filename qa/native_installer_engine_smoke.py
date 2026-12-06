#!/usr/bin/env python3
"""Disposable full engine run. DNS and ACME use lab fixtures; all stages are real."""
import json, os, secrets, socket, subprocess, sys
from pathlib import Path
assert os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST')=='1'
stage=Path('/home/lab/stage')
sys.path.insert(0,str(stage/'installer'))
import engine
subprocess.run(['ip','route','replace','blackhole','102.207.60.250/32'],check=True)
with Path('/etc/hosts').open('a') as f: f.write('\n127.0.0.1 masspanel.masscomputing.co.za panel.masspanel.test mail.masspanel.test\n')
password=secrets.token_urlsafe(32)
Path('/root/lab-panel-password').write_text(password);Path('/root/lab-panel-password').chmod(0o600)
data={'panel_host':'panel.masspanel.test','mail_host':'mail.masspanel.test','public_ip':'8.8.8.8',
      'admin_user':'labadmin','admin_password':password,'panel_name':'MassPanel automatic lab','cert_email':'admin@masspanel.test'}
# Exercise actual DNS validation against deterministic DNS answers only in this process.
real_dns=engine.check_dns
def fixture_dns(data):
    original=socket.getaddrinfo
    socket.getaddrinfo=lambda *a,**k:[(socket.AF_INET,socket.SOCK_STREAM,6,'',(data['public_ip'],0))]
    try: real_dns(data)
    finally: socket.getaddrinfo=original
engine.check_dns=fixture_dns
real_execute=engine.execute
def execute(command,env,log,emit,secret_values):
    if command[-1]=='certificates':
        subprocess.run(['python3',str(stage/'qa/native_lab_issuer.py'),'--prepare'],check=True)
    return real_execute(command,env,log,emit,secret_values)
engine.execute=execute
engine.install_server(data,stage)
state=json.loads(Path('/var/lib/masspanel-installer/state.json').read_text())
assert state['phase']=='complete' and len(state['completed_steps'])==10,state
assert Path('/etc/masspanel/installation-complete.json').is_file()
assert password not in Path('/var/lib/masspanel-installer/install.log').read_text()
subprocess.run(['systemctl','disable','--now','masspanel-updater.timer'],check=True)
print(json.dumps({'full_engine':True,'steps':state['completed_steps'],'dns':'fixture','acme':'private CA fixture','production_contact':False}))
