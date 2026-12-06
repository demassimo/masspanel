#!/usr/bin/python3
import os,sys,socket,subprocess,shutil
from pathlib import Path
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST')=='1'
assert os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
root=Path('/root/lab-issuer');root.mkdir(mode=0o700,exist_ok=True)
def run(args): subprocess.run(args,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
if '--prepare' in sys.argv:
    run(['openssl','req','-x509','-newkey','rsa:3072','-nodes','-days','2','-subj','/CN=MassPanel disposable lab CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign','-keyout',str(root/'ca.key'),'-out',str(root/'ca.crt')])
    shutil.copyfile(root/'ca.crt','/usr/local/share/ca-certificates/masspanel-lab.crt')
    run(['update-ca-certificates'])
    if not Path('/usr/bin/certbot.lab-original').exists():
        shutil.move('/usr/bin/certbot','/usr/bin/certbot.lab-original')
    shutil.copyfile(__file__,'/usr/bin/certbot');os.chmod('/usr/bin/certbot',0o755)
else:
    host=sys.argv[sys.argv.index('-d')+1]
    assert host in {'panel.masspanel.test','mail.masspanel.test'}
    lineage=Path('/etc/letsencrypt/live')/host;lineage.mkdir(parents=True,exist_ok=True)
    run(['openssl','req','-new','-newkey','rsa:3072','-nodes','-subj','/CN='+host,'-keyout',str(lineage/'privkey.pem'),'-out',str(root/'request.csr')])
    (root/'extensions').write_text('subjectAltName=DNS:'+host+'\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n')
    run(['openssl','x509','-req','-in',str(root/'request.csr'),'-CA',str(root/'ca.crt'),'-CAkey',str(root/'ca.key'),'-CAcreateserial','-days','2','-extfile',str(root/'extensions'),'-out',str(lineage/'fullchain.pem')])
    os.chmod(lineage/'privkey.pem',0o600)
