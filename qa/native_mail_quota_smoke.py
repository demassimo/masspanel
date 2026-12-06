import os,socket,json,ssl,urllib.request,http.cookiejar,imaplib,subprocess,time
from pathlib import Path
assert os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST')=='1', 'Disposable lab opt-in required'
v=json.loads(Path('/root/masspanel-lab-input.json').read_text());ctx=ssl.create_default_context(cafile='/root/lab-issuer/ca.crt')
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()));csrf=''
def call(path,body=None,method=None):
 req=urllib.request.Request('https://panel.masspanel.test'+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json','X-CSRF-Token':csrf},method=method)
 with opener.open(req,timeout=90) as r:return json.load(r)
csrf=call('/api/login',{'username':'admin','password':v['password']})['csrf']
address='quota-check@example.test'
rows=call('/api/emails');rows=rows.get('emails',rows) if isinstance(rows,dict) else rows
row=next((x for x in rows if x['full_email']==address),None)
body={'domain':'example.test','localpart':'quota-check','password':v['mail_password'],'confirm_password':v['mail_password'],'quota_mb':1}
mail_id=row['id'] if row else call('/api/emails',body)['id']
call('/api/emails/'+str(mail_id),body,'PUT')
info=subprocess.check_output(['grommunio-admin','user','show',address],text=True)
print('\n'.join(x for x in info.splitlines() if 'quota' in x.lower()))
with imaplib.IMAP4_SSL('mail.masspanel.test',993,ssl_context=ctx) as mail:
 mail.login(address,v['mail_password']);mail.select('INBOX');print('password_auth=passed')
 data=b'From: quota-check@example.test\r\nTo: quota-check@example.test\r\nSubject: quota fixture\r\n\r\n'+b'x'*700000
 for n in range(5):
  result=mail.append('INBOX',None,None,data);print('append',n,result[0],str(result[1])[:200])
  if result[0]!='OK':break
 else:raise AssertionError('Quota did not reject any oversized store writes')
body['quota_mb']=0;call('/api/emails/'+str(mail_id),body,'PUT')
with imaplib.IMAP4_SSL('mail.masspanel.test',993,ssl_context=ctx) as mail:
 mail.login(address,v['mail_password']);result=mail.append('INBOX',None,None,data)
 print('unlimited_append',result[0]);assert result[0]=='OK'
print('QUOTA_ACCEPTANCE_PASSED')
