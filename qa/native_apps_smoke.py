import os,socket,json,ssl,urllib.request,http.cookiejar,subprocess
from pathlib import Path
assert os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST')=='1', 'Disposable lab opt-in required'
v=json.loads(Path('/root/masspanel-lab-input.json').read_text());ctx=ssl.create_default_context(cafile='/root/lab-issuer/ca.crt')
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()));csrf=''
def call(path,body):
 req=urllib.request.Request('https://panel.masspanel.test'+path,json.dumps(body).encode(),{'Content-Type':'application/json','X-CSRF-Token':csrf})
 try:
  with opener.open(req,timeout=900) as r:return json.load(r)
 except urllib.error.HTTPError as e:
  print(path,e.code,e.read().decode()[:500],flush=True);raise
csrf=call('/api/login',{'username':'admin','password':v['password']})['csrf']
for slug in ('wordpress','joomla','nextcloud'):
 domain=slug+'-commercial.test'
 call('/api/domains',{'domain':domain,'owner':'democlient'})
 result=call('/api/apps/install/'+slug,{'domain':domain,'admin_user':'commercialadmin','admin_email':'hello@example.test','admin_password':v['client_password'],'title':'Commercial readiness fixture'})
 assert result['ok'];print(slug,'INSTALLED',result['version'],flush=True)
print('APPLICATION_INSTALL_ACCEPTANCE_PASSED',flush=True)
