import os,socket,json,ssl,urllib.request,urllib.error,urllib.parse,http.cookiejar
from pathlib import Path
assert os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST')=='1', 'Disposable lab opt-in required'
v=json.loads(Path('/root/masspanel-lab-input.json').read_text());ctx=ssl.create_default_context(cafile='/root/lab-issuer/ca.crt')
def client(user,password):
 o=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
 def req(path,body=None,method=None,headers=None):
  h={'Content-Type':'application/json'};h.update(headers or {})
  q=urllib.request.Request('https://panel.masspanel.test'+path,body,h,method=method)
  try:
   with o.open(q,timeout=30) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,e.read()
 status,data=req('/api/login',json.dumps({'username':user,'password':password}).encode());assert status==200,(status,data)
 status,data=req('/api/file-tool/open');assert status==200,(status,data[:200])
 status,data=req('/file-tool/api/auth/login',b'');assert status==200,(status,data[:200])
 return req
req=client('democlient',v['client_password'])
query=lambda path:'/file-tool/api/resources?'+urllib.parse.urlencode({'source':'Hosting files','path':path})
status,data=req(query('/'));print('own_root',status,data[:250]);assert status==200
status,data=req(query('/domains/example.test/public_html/index.html'));print('own_file',status);assert status==200
owned='/domains/example.test/public_html/owned-fixture-directory'
status,data=req(query(owned)+'&isDir=true',b'',method='POST');print('own_create',status);assert status in (200,201),data[:250]
status,data=req(query(owned),method='DELETE');print('own_delete',status);assert status in (200,204),data[:250]
outside=Path('/home/tenant-isolation-fixture');outside.mkdir(exist_ok=True);(outside/'private.txt').write_text('ISOLATION_MARKER_DO_NOT_EXPOSE')
link=Path('/home/democlient/domains/example.test/public_html/escape-fixture');link.symlink_to(outside) if not link.exists() else None
for path in ('/../tenant-isolation-fixture/private.txt','/domains/example.test/public_html/escape-fixture/private.txt'):
 status,data=req(query(path));print('scope_escape',status);assert status in (400,403,404),data[:250];assert b'ISOLATION_MARKER_DO_NOT_EXPOSE' not in data
status,data=req(query('/domains/example.test/public_html/escape-fixture/newdir')+'&isDir=true',b'',method='POST');print('symlink_write',status);assert status in (400,403,404),data[:250];assert not(outside/'newdir').exists()
status,data=req('/file-tool/api/settings');print('client_admin_endpoint',status);assert status in (401,403)
# Spoofing identity headers cannot bypass the panel's Nginx auth subrequest.
status,data=req(query('/../tenant-isolation-fixture/private.txt'),headers={'X-Forwarded-User':'masspanel-admin','X-MassPanel-Groups':'admin'});print('spoofed_admin',status);assert status in (400,403,404)
admin=client('admin',v['password']);status,data=admin(query('/masspanel-admin/websites/example.test/index.html'));print('admin_workspace',status);assert status==200,data[:250]
link.unlink();print('FILE_ISOLATION_ACCEPTANCE_PASSED')
