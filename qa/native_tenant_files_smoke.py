"""Disposable VM only: tenant symlink attacks and ordinary hosting operations."""
import contextlib
import importlib.machinery
import io
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
import socket
import subprocess
import tempfile

assert os.geteuid() == 0 and socket.gethostname() == 'masspanel-lab'
assert os.environ.get('MASSPANEL_DISPOSABLE_TEST') == '1'
h = importlib.machinery.SourceFileLoader('tenant_helper', '/usr/local/libexec/masspanel-helper').load_module()
owner = 'isolation' + secrets.token_hex(4)
subprocess.run(['useradd','--create-home','--shell','/usr/sbin/nologin',owner],check=True)
account = pwd.getpwnam(owner); home=Path(account.pw_dir)
root_fixture=Path(tempfile.mkdtemp(prefix='masspanel-root-sentinel-',dir='/srv'))
root_fixture.chmod(0o755)
sentinel=root_fixture/'sentinel'; sentinel.write_text('Root-owned sentinel must not change.'); sentinel.chmod(0o600)
original=(sentinel.read_bytes(),sentinel.stat().st_uid,sentinel.stat().st_mode)
def as_client(*args): return subprocess.run(['runuser','-u',owner,'--',*args],check=True,capture_output=True,text=True)
def symlink(target, link): as_client('ln','-s',str(target),str(link))
def denied(fn):
    with contextlib.redirect_stdout(io.StringIO()):
        try: fn()
        except SystemExit: return
    raise AssertionError('Unsafe operation was accepted')
def unchanged():
    assert (sentinel.read_bytes(),sentinel.stat().st_uid,sentinel.stat().st_mode)==original
    assert root_fixture.stat().st_uid==0
try:
    symlink(root_fixture,home/'logs')
    denied(lambda:h.cron_sync({'owner':owner,'tasks':[]})); unchanged(); (home/'logs').unlink()
    symlink(root_fixture,home/'domains')
    denied(lambda:h.create_domain({'owner':owner,'domain':'isolation.test'})); unchanged()
    assert not (root_fixture/'isolation.test').exists(); (home/'domains').unlink()
    previous_mask=os.umask(0o077)
    try: site=h.create_domain({'owner':owner,'domain':'isolation.test'})
    finally: os.umask(previous_mask)
    root=Path(site['webroot']); assert root.stat().st_uid==account.pw_uid
    assert subprocess.run(['runuser','-u','masspanel','--','test','-r',str(root/'index.html')]).returncode==0
    subprocess.run(['runuser','-u','masspanel','--','touch',str(root/'shared-file')],check=True)
    assert subprocess.run(['runuser','-u',owner,'--','test','-w',str(root/'shared-file')]).returncode==0
    h.grant_panel_access(account,root)
    assert subprocess.run(['runuser','-u','www-data','--','test','-r',str(root/'shared-file')]).returncode==0
    as_client('sh','-c','umask 077; printf asset > "$1"','sh',str(root/'static.txt'))
    assert subprocess.run(['runuser','-u','www-data','--','test','-r',str(root/'static.txt')]).returncode==0
    page=subprocess.check_output(['curl','--fail','--silent','--resolve','isolation.test:80:127.0.0.1','http://isolation.test/static.txt'])
    assert page==b'asset'
    # Client-supplied workspace directories cannot redirect privileged mounts.
    symlink(root_fixture, home/'websites')
    denied(lambda:h.filebrowser_workspace_sync({'workspace_user':owner,'domains':[]}))
    unchanged(); (home/'websites').unlink()
    workspace_request={'workspace_user':owner,'domains':[{'owner':owner,'domain':'isolation.test','webroot':str(root)}]}
    result=h.filebrowser_workspace_sync(workspace_request)
    mounted=Path(result['workspace'])/'isolation.test'
    assert (mounted/'index.html').read_bytes()==(root/'index.html').read_bytes()
    h.filebrowser_workspace_sync(workspace_request)  # idempotent existing bind
    h.filebrowser_workspace_sync({'workspace_user':owner,'domains':[]})
    assert not mounted.exists(); unchanged()
    original_bind=h.bind_pinned_directory
    def swap_before_bind(source_fd,target_fd):
        root.rename(root.with_name('saved_public_html'))
        symlink(root_fixture,root)
        original_bind(source_fd,target_fd)
    h.bind_pinned_directory=swap_before_bind
    try:
        h.filebrowser_workspace_sync(workspace_request)
        assert (mounted/'index.html').is_file()
        assert not (mounted/'sentinel').exists()
    finally:
        h.bind_pinned_directory=original_bind
        if root.is_symlink(): root.unlink()
        root.with_name('saved_public_html').rename(root)
        h.filebrowser_workspace_sync({'workspace_user':owner,'domains':[]})
    unchanged()
    symlink(sentinel,root/'.user.ini.new')
    h.tenant_file_operation(account,'write',path='domains/isolation.test/public_html/.user.ini',content='memory_limit=64M',mode=0o640)
    unchanged()
    (root/'.user.ini').unlink(); symlink(sentinel,root/'.user.ini')
    denied(lambda:h.tenant_file_operation(account,'write',path='domains/isolation.test/public_html/.user.ini',content='bad'))
    unchanged()
    symlink(root_fixture,home/'tmp')
    denied(lambda:h.tenant_file_operation(account,'mkdir',path='tmp',mode=0o700)); unchanged(); (home/'tmp').unlink()
    symlink(root_fixture,home/'nextcloud-data')
    denied(lambda:h.tenant_file_operation(account,'mkdir',path='nextcloud-data/isolation.test',exclusive=True)); unchanged(); (home/'nextcloud-data').unlink()
    (home/'nextcloud-data').mkdir(mode=0o755)
    h.adopt_legacy_nextcloud_parent(account)
    assert (home/'nextcloud-data').stat().st_uid==account.pw_uid
    h.tenant_file_operation(account,'mkdir',path='nextcloud-data/isolation.test',exclusive=True)
    h.cron_sync({'owner':owner,'tasks':[]})
    assert (home/'logs/cron.log').stat().st_uid==account.pw_uid
    symlink(root_fixture,root/'escape')
    h.tenant_file_operation(account,'reset_website',path='domains/isolation.test/public_html'); unchanged()
    assert [p.name for p in root.iterdir()]==['index.html']
    h.domain_delete({'owner':owner,'domain':'isolation.test','webroot':str(root)})
    assert not root.exists(); unchanged()
    print(json.dumps({'symlink_attacks_rejected':True,'root_sentinel_unchanged':True,'client_and_file_manager_access':True,'domain_create_delete':True,'cleanup_confined':True,'bind_source_swap_confined':True}))
finally:
    for link in (home/'logs',home/'domains',home/'tmp',home/'nextcloud-data',home/'websites'):
        if link.is_symlink(): link.unlink()
    subprocess.run(['userdel','--remove',owner],capture_output=True)
    shutil.rmtree(root_fixture)
