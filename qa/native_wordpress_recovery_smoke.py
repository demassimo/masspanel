import importlib.machinery,os,socket,subprocess,json,hashlib
from pathlib import Path
assert os.geteuid()==0 and socket.gethostname()=='masspanel-lab'
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST')=='1'
h=importlib.machinery.SourceFileLoader('wp_recovery','/usr/local/libexec/masspanel-helper').load_module()
owner='democlient';domain='wordpress-commercial.test'
path=Path('/home')/owner/'domains'/domain/'public_html'
base=['runuser','-u',owner,'--','wp','--path='+str(path)]
def wp(*args):return subprocess.check_output(base+list(args),text=True).strip()
original=wp('option','get','blogname')
fixture=path/'recovery-fixture.bin';data=os.urandom(1024*1024);fixture.write_bytes(data)
import pwd
account=pwd.getpwnam(owner);os.chown(fixture,account.pw_uid,account.pw_gid)
backup=h.wordpress_action({'action':'backup','owner':owner,'domain':domain,'webroot':str(path)})
print('WORDPRESS_SNAPSHOT_CREATED',flush=True)
# Real SQL and file mutations, then restore both through the managed operation.
wp('option','update','blogname','Changed after snapshot');fixture.write_bytes(b'changed')
result=h.wordpress_action({'action':'restore','owner':owner,'domain':domain,'webroot':str(path),'snapshot':backup['snapshot']})
assert wp('option','get','blogname')==original
assert hashlib.sha256(fixture.read_bytes()).digest()==hashlib.sha256(data).digest()
assert subprocess.run(base+['maintenance-mode','is-active'],capture_output=True).returncode!=0
print('WORDPRESS_DATABASE_AND_BINARY_FILE_RESTORED_WITH_PRE_RESTORE_BACKUP',flush=True)
