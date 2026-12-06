#!/usr/bin/env python3
"""Exercise real certificate configuration/reload with a lab issuer replacing ACME only."""
import importlib.util
import json
import os
from pathlib import Path
import runpy
import socket
import ssl
import subprocess

assert os.environ.get('MASSPANEL_DISPOSABLE_TEST') == '1' and os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
host='mail.masspanel.test'
lineage=Path('/etc/letsencrypt/live')/host
lineage.mkdir(parents=True,exist_ok=True)
def issue():
    subprocess.run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-days','2','-subj','/CN='+host,
                    '-addext','subjectAltName=DNS:'+host,'-keyout',str(lineage/'privkey.pem'),
                    '-out',str(lineage/'fullchain.pem')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
spec=importlib.util.spec_from_file_location('helper',Path(__file__).resolve().parents[1]/'backend/helper.py')
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
real_run=helper.run
def run(command, **kwargs):
    if command[0]=='/usr/bin/certbot':
        issue()
        return ''
    return real_run(command,**kwargs)
helper.run=run
result=helper.mail_certificate({'hostname':host,'email':'admin@masspanel.test'})
assert result['mail_identity_configured']
health=runpy.run_path(Path(__file__).resolve().parents[1]/'installer/mail_health.py')['check_mail']
health(host,str(lineage/'fullchain.pem'))
old=(lineage/'fullchain.pem').read_bytes()
issue()
assert old!=(lineage/'fullchain.pem').read_bytes()
subprocess.run(['/etc/letsencrypt/renewal-hooks/deploy/masspanel-mail-certificate'],check=True,
               env={**os.environ,'RENEWED_LINEAGE':str(lineage)})
health(host,str(lineage/'fullchain.pem'))
assert Path('/etc/grommunio-common/ssl/server-bundle.pem').read_bytes()==(lineage/'fullchain.pem').read_bytes()
print(json.dumps({'mail_certificate_configuration':True,'renewal_reloads_mail_and_web_tls':True,
                  'certificate_trust_and_hostname_verified':True,'issuer':'synthetic self-signed lab issuer; public ACME not tested'}))
