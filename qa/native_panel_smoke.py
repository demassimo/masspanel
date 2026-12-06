#!/usr/bin/env python3
"""Disposable native lab acceptance; creates synthetic clients, website, database and mailbox."""
import http.cookiejar,json,os,pwd,secrets,socket,ssl,subprocess,urllib.request,urllib.error
from pathlib import Path
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST') == '1' and os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
ctx=ssl.create_default_context()
ctx.load_verify_locations(cafile='/etc/masspanel/tls/masspanel.crt')
class Client:
    def __init__(self):
        self.csrf='';self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),urllib.request.HTTPSHandler(context=ctx))
    def call(self,path,method='GET',body=None,expected=200,csrf=True):
        headers={'Content-Type':'application/json'}
        if csrf:headers['X-CSRF-Token']=self.csrf
        req=urllib.request.Request('https://panel.masspanel.test:8443'+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
        try:
            with self.opener.open(req,timeout=60) as r:status=r.status;raw=r.read()
        except urllib.error.HTTPError as e:status=e.code;raw=e.read()
        assert status==expected,(path,status,raw[:600].decode())
        return json.loads(raw)
    def login(self,name,password):
        self.csrf=self.call('/api/login','POST',{'username':name,'password':password})['csrf']
admin=Client();admin.login('labadmin',Path('/root/lab-panel-password').read_text())
clients=[]
for name in ('labalice','labbob'):
    password=secrets.token_urlsafe(24)
    if any(u['username']==name for u in admin.call('/api/users')['users']):
        admin.call('/api/users/'+name+'/password','POST',{'password':password,'confirm_password':password})
    else:
        admin.call('/api/users','POST',{'username':name,'password':password,'confirm_password':password,'shell':'/usr/sbin/nologin'},201)
    client=Client();client.login(name,password);clients.append(client)
    client.call('/api/users',expected=403)
alice,bob=clients
admin.call('/api/domains','POST',{'domain':'example.test','owner':'labalice'},201)
assert any(d['domain']=='example.test' for d in alice.call('/api/domains')['domains'])
assert not any(d['domain']=='example.test' for d in bob.call('/api/domains')['domains'])
mail_password=secrets.token_urlsafe(28)
admin.call('/api/emails','POST',{'domain':'example.test','localpart':'hello','password':mail_password,'confirm_password':mail_password,'quota_mb':512},201)
import smtplib,imaplib
mailctx=ssl.create_default_context()
mailctx.load_verify_locations(cafile='/etc/grommunio-common/ssl/server-bundle.pem')
with smtplib.SMTP('mail.masspanel.test',587,timeout=20) as smtp:
    smtp.starttls(context=mailctx);smtp.login('hello@example.test',mail_password)
with imaplib.IMAP4_SSL('mail.masspanel.test',993,ssl_context=mailctx,timeout=20) as imap:
    assert imap.login('hello@example.test',mail_password)[0]=='OK'
admin.call('/api/databases','POST',{'domain':'example.test','name':'sample_app'},201)
bob_id=bob.call('/api/account/security')['sessions'][0]['id']
alice.call('/api/account/sessions/'+bob_id,'DELETE')
bob.call('/api/session')
alice.call('/api/account/sessions/all','DELETE',expected=403,csrf=False)
alice.call('/api/account/sessions/all','DELETE')
alice.call('/api/session',expected=401)
file=Path('/home/labalice/private-fixture');file.write_text('synthetic-customer-data')
owner=pwd.getpwnam('labalice');os.chown(file,owner.pw_uid,owner.pw_gid);file.chmod(0o600)
result=subprocess.run(['runuser','-u','labbob','--','cat',str(file)],capture_output=True)
assert result.returncode!=0 and b'synthetic-customer-data' not in result.stdout
print(json.dumps({'https_with_explicit_lab_ca':True,'owner_login':True,'panel_created_website_and_mailbox':True,'provisioned_mailbox_smtp_imap_login':True,'cross_client_domain_hidden':True,'panel_created_sqlite_database':True,'real_helper_created_two_clients':True,'client_admin_denied':True,'cross_client_session_preserved':True,'csrf_enforced':True,'revoked_session_denied':True,'cross_client_private_file_denied':True}))
