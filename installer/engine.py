"""One installation engine for CLI and web: lock, preflight, backup, journal, health."""
import datetime
import fcntl
import hashlib
import json
import os
import socket
import subprocess
import tarfile
import tempfile
from pathlib import Path

from config import validate
from platforms import installation_plan
from preflight import inspect_host
from release import verify_release

STATE_DIR = Path('/var/lib/masspanel-installer')
COMPLETE = Path('/etc/masspanel/installation-complete.json')


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def atomic_json(path, value):
    fd, name = tempfile.mkstemp(prefix='.'+path.name, dir=path.parent)
    try:
        with os.fdopen(fd,'w') as output:
            json.dump(value, output, indent=2)
            output.write('\n'); output.flush(); os.fsync(output.fileno())
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)


def redact(text, secrets):
    for value in sorted(filter(None, secrets), key=len, reverse=True):
        text = text.replace(value, '[REDACTED]')
    return text


def check_dns(data):
    for key in ('panel_host','mail_host'):
        addresses = {entry[4][0] for entry in socket.getaddrinfo(data[key],None,socket.AF_INET)}
        if addresses != {data['public_ip']}:
            raise RuntimeError('DNS for %s must resolve exclusively to the specified public IPv4 address before installation.' % data[key])


def source_digest(stage):
    digest = hashlib.sha256()
    for folder in ('installer','deploy','backend','frontend/dist'):
        for path in sorted((stage/folder).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                digest.update(str(path.relative_to(stage)).encode()+b'\0')
                digest.update(path.read_bytes())
    return digest.hexdigest()


def backup_configuration(directory):
    directory.mkdir(mode=0o700)
    archive = directory/'configuration.tar.gz'
    with tarfile.open(archive,'w:gz') as output:
        for path in (Path('/etc'),Path('/var/spool/cron')):
            if path.exists(): output.add(path,arcname=str(path).lstrip('/'))
    with tarfile.open(archive,'r:gz') as check:
        for member in check:
            if member.isfile():
                with check.extractfile(member) as stream:
                    while stream.read(1024*1024): pass
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    atomic_json(directory/'manifest.json',{'created_at':stamp(),'sha256':digest,
        'scope':'Pre-install configuration only. This is not a customer data or whole-server backup.'})
    return str(directory)


def execute(command, env, log, emit, secrets):
    with subprocess.Popen(command,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          text=True,errors='replace',bufsize=1) as process:
        for line in process.stdout:
            clean = redact(line.rstrip(), secrets)
            log.write(clean+'\n'); log.flush()
            emit(clean)
        if process.wait(): raise RuntimeError('Step failed. See the protected installation log; no automatic rollback or destructive retry was performed.')


def install_server(data, stage, emit=print):
    data = validate(data)
    if os.geteuid() != 0: raise RuntimeError('Installation requires root.')
    stage = Path(stage).resolve()
    verify_release(stage)
    for required in ('backend/app.py','frontend/dist/index.html','deploy/install.sh','VERSION'):
        if not (stage/required).is_file(): raise RuntimeError('Release is incomplete: '+required)
    os.umask(0o077)
    STATE_DIR.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (STATE_DIR/'install.lock').open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('Another installation is running.')
        state_path = STATE_DIR/'state.json'
        if state_path.exists():
            raise RuntimeError('An installation journal already exists. Inspect status and recovery files. Use a fresh server or restore the pre-install snapshot; a retry must not overwrite partial data.')
        check = inspect_host()
        if not check['ok']:
            raise RuntimeError('; '.join(item['name']+': '+item['message'] for item in check['checks'] if not item['ok']))
        check_dns(data)
        plan = installation_plan(check['platform'])
        state = {'schema':1,'phase':'preparing','started_at':stamp(), 'platform':check['platform']['label'],
                 'source_sha256':source_digest(stage),'completed_steps':[], 'current_step':None,
                 'panel_url':'https://'+data['panel_host']}
        atomic_json(state_path,state)
        try:
            state['backup'] = backup_configuration(STATE_DIR/'pre-install-backup')
            atomic_json(state_path,state)
            env = os.environ.copy()
            env.update({'MASSPANEL_STAGE_DIR':str(stage),'MASSPANEL_INSTALL_STAGE':str(stage),
                        'MASSPANEL_PUBLIC_HOST':data['panel_host'], 'MASSPANEL_ADMIN_USERNAME':data['admin_user'],
                        'MASSPANEL_INITIAL_PASSWORD':data['admin_password'],'DEBIAN_FRONTEND':'noninteractive'})
            env.update({'MASSPANEL_'+key.upper():value for key,value in data.items()})
            secrets = [data['admin_password'],os.environ.get('MASSPANEL_INSTALL_TOKEN','')]
            with (STATE_DIR/'install.log').open('a',buffering=1) as log:
                for step in plan['steps']:
                    state.update(phase='running',current_step=step['id'],updated_at=stamp())
                    atomic_json(state_path,state)
                    emit('PROGRESS:%s:%s' % (step['progress'],step['id']))
                    command = ['/bin/bash', str(stage/step['script'])]
                    if step['script'].endswith('.py'): command = ['/usr/bin/python3',str(stage/step['script']),step['id']]
                    execute(command,env,log,emit,secrets)
                    state['completed_steps'].append(step['id'])
                    atomic_json(state_path,state)
            state.update(phase='complete',current_step=None,completed_at=stamp())
            # A success marker is written only after every service/authentication/TLS check passes.
            atomic_json(COMPLETE,state)
            atomic_json(state_path,state)
            emit('PROGRESS:100:Installation complete')
        except BaseException:
            state.update(phase='failed',failed_at=stamp(),recovery='Inspect install.log and pre-install-backup. No automatic rollback was attempted.')
            atomic_json(state_path,state)
            raise
