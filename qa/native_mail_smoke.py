#!/usr/bin/env python3
"""Run ONLY in disposable masspanel-lab with MASSPANEL_DISPOSABLE_TEST=1. Creates/resets mailcheck.test fixtures."""
import email.message
import http.cookiejar
import imaplib
import json
import os
from pathlib import Path
import secrets
import smtplib
import socket
import ssl
import subprocess
import time
import urllib.request
import urllib.parse

assert os.environ.get('MASSPANEL_DISPOSABLE_TEST') == '1' and os.geteuid() == 0 and socket.gethostname() == 'masspanel-lab'
host = 'mail.masspanel.test'
if host not in Path('/etc/hosts').read_text():
    with Path('/etc/hosts').open('a') as f:
        f.write('\n127.0.0.1 '+host+'\n')
ctx = ssl.create_default_context()
ctx.load_verify_locations(cafile='/etc/grommunio-common/ssl/server-bundle.pem')
result = {}
def command(args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)

domain = 'mailcheck.test'
if subprocess.run(['grommunio-admin','domain','show',domain],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
    command(['grommunio-admin','domain','create','-u','5',domain])
users = [('alice@'+domain,secrets.token_urlsafe(28)), ('bob@'+domain,secrets.token_urlsafe(28))]
for user, password in users:
    if subprocess.run(['grommunio-admin','user','show',user],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
        command(['grommunio-admin','user','create','--pop3-imap','true','--smtp','true','--privWeb','true',user])
    command(['grommunio-admin','passwd','--password-stdin',user], input=password+'\n')
Path('/root/mail-smoke-users.json').write_text(json.dumps(users))
os.chmod('/root/mail-smoke-users.json',0o600)
result['create_domain_and_mailboxes'] = True
with smtplib.SMTP(host,25,timeout=15) as smtp:
    smtp.ehlo()
    assert not smtp.has_extn('auth')
    result['port25_does_not_advertise_auth'] = True
with smtplib.SMTP(host,587,timeout=15) as smtp:
    smtp.ehlo()
    assert not smtp.has_extn('auth') and smtp.has_extn('starttls')
    assert smtp.mail(users[0][0])[0] == 530
    smtp.starttls(context=ctx);smtp.ehlo()
    assert smtp.has_extn('auth')
    assert smtp.mail(users[0][0])[0] == 250
    assert smtp.rcpt(users[1][0])[0] in (550,554), 'Unauthenticated submission accepted'
    smtp.rset()
    result['unauthenticated_submission_denied'] = True
    try:
        smtp.login(users[0][0],secrets.token_urlsafe(28))
        raise AssertionError('Incorrect SMTP password accepted')
    except smtplib.SMTPAuthenticationError:
        pass
    smtp.login(*users[0])
    result['submission_tls_and_auth'] = True
    marker = secrets.token_hex(12)
    message=email.message.EmailMessage()
    message['From']=users[0][0];message['To']=users[1][0]
    message['Subject']='MassPanel isolated delivery test '+marker
    message.set_content('This is a synthetic installation acceptance message. It stays inside the disposable test virtual machine. Reference '+marker)
    assert smtp.send_message(message) == {}
with smtplib.SMTP_SSL(host,465,context=ctx,timeout=15) as smtp:
    smtp.login(*users[0])
    result['implicit_tls_submission_auth'] = True
try:
    with imaplib.IMAP4(host,143,timeout=15) as plaintext:
        try:
            plaintext.login(*users[1])
            raise AssertionError('IMAP accepted credentials without TLS')
        except imaplib.IMAP4.error:
            pass
except ConnectionRefusedError:
    pass  # Disabling the plaintext listener is also acceptable.
result['imap_requires_tls'] = True
with imaplib.IMAP4_SSL(host,993,ssl_context=ctx,timeout=15) as imap:
    assert imap.login(*users[1])[0] == 'OK'
    for _ in range(30):
        selected = imap.select('INBOX')
        assert selected[0] == 'OK', selected
        status, ids=imap.search(None, 'SUBJECT', '"'+marker+'"')
        if ids[0]:
            result['smtp_to_imap_delivery'] = True
            break
        time.sleep(2)
    assert result.get('smtp_to_imap_delivery'), 'Submitted message did not arrive'
    imap.logout()
guest_ip=command(['hostname','-I']).stdout.split()[0]
for port in (24,5000,8080,8090,10080,10443):
    try:
        with socket.create_connection((guest_ip,port),timeout=3):
            raise AssertionError('Internal mail service exposed on public interface: '+str(port))
    except ConnectionRefusedError:
        pass
result['internal_services_loopback_only'] = True
with smtplib.SMTP(guest_ip,25,timeout=15) as smtp:
    smtp.ehlo();smtp.mail('sender@example.net')
    code,_=smtp.rcpt('outside@example.org')
    assert code in (550,554), code
    result['unauthenticated_relay_denied'] = True
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
with opener.open('https://'+host+'/web/',timeout=30) as response:
    page=response.read().decode()
    assert response.status==200 and ('password' in page.lower()), 'Webmail login page missing'
result['webmail_https_login_page'] = True
request=urllib.request.Request('https://'+host+'/web/?logon',data=urllib.parse.urlencode({'username':users[0][0],'password':users[0][1]}).encode(),headers={'Origin':'https://'+host,'Referer':'https://'+host+'/web/'})
with opener.open(request,timeout=45) as response:
    page=response.read().decode()
    assert response.status == 200 and 'id="password"' not in page and not response.headers.get('X-grommunio-Hresult'), 'Webmail authentication failed'
result['webmail_password_login'] = True
Path('/root/mail-smoke-users.json').write_text(json.dumps(users))
os.chmod('/root/mail-smoke-users.json',0o600)
print(json.dumps(result))
