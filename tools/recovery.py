#!/usr/bin/env python3
"""Encrypted whole-server recovery sets. Run as root on a test server first.

Uses restic's authenticated repository format and verified staged restoration.
Never restores files over the running operating system or automatically deletes
snapshots. The root-only config supplies the repository and password-file path.
"""
import argparse
import fcntl
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import tempfile
import time

CONFIG = Path('/etc/masspanel/recovery.json')
STATE = Path('/var/lib/masspanel-recovery')
REQUIRED = ('/etc/masspanel', '/var/lib/masspanel', '/var/lib/gromox', '/etc/gromox', '/home')
OPTIONAL = ('/etc/nginx', '/etc/php', '/etc/php-fpm.d', '/etc/postfix', '/etc/rspamd', '/var/lib/rspamd/dkim', '/etc/dovecot', '/etc/bind', '/var/lib/bind', '/etc/named.conf', '/var/named', '/etc/letsencrypt', '/etc/cron.d', '/var/spool/cron', '/etc/passwd', '/etc/shadow', '/etc/group', '/etc/gshadow', '/etc/subuid', '/etc/subgid', '/etc/grommunio-admin-api', '/etc/grommunio-web', '/etc/grommunio-common', '/etc/masspanel-updater', '/var/spool/postfix', '/var/lib/grommunio-web', '/var/lib/masspanel-wordpress')
SERVICE = re.compile(r'^(?:masspanel(?:-operations|-updater|-system-mail-sorter|-filebrowser)?|nginx|apache2|httpd|php[0-9.]*-fpm|php-fpm|gromox-[a-z-]+|grommunio-[a-z-]+|postfix(?:@[-a-z0-9]*)?|dovecot|cron|crond)\.service$')


def private_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
        raise ValueError('Recovery configuration and secrets must be root-owned regular files, mode 0600.')


def load_config(path=CONFIG):
    private_file(path)
    data = json.loads(path.read_text())
    repository = data.get('repository')
    if not isinstance(repository, str) or not repository or any(c in repository for c in '\r\n\x00'):
        raise ValueError('A restic repository is required.')
    password = Path(data.get('password_file', ''))
    if not password.is_absolute():
        raise ValueError('Use an absolute password_file path.')
    private_file(password)
    environment = data.get('environment', {})
    allowed = {'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_DEFAULT_REGION', 'AWS_SESSION_TOKEN'}
    if not isinstance(environment, dict) or any(k not in allowed or not isinstance(v, str) for k, v in environment.items()):
        raise ValueError('Only S3 credential environment variables are allowed.')
    return data


def command(args, **kwargs):
    return subprocess.run(args, check=True, timeout=kwargs.pop('timeout', 7200), **kwargs)


def restic(config, *args, **kwargs):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('RESTIC_', 'AWS_'))}
    env.update(config.get('environment', {}))
    env['RESTIC_PASSWORD_FILE'] = config['password_file']
    return command(['restic', '--repo', config['repository'], *args], env=env, **kwargs)


def active_writers():
    output = command(['systemctl', 'list-units', '--type=service', '--state=running', '--no-legend', '--plain'], capture_output=True, text=True, timeout=30).stdout
    units = [line.split()[0] for line in output.splitlines() if line.split()]
    if any('directadmin' in unit and 'import' in unit for unit in units):
        raise ValueError('Wait for active imports to finish before a recovery backup.')
    timers = command(['systemctl', 'list-units', '--type=timer', '--state=active', '--no-legend', '--plain'], capture_output=True, text=True, timeout=30).stdout
    owned_timers = [line.split()[0] for line in timers.splitlines() if line.split() and line.split()[0].startswith('masspanel-')]
    sockets = command(["systemctl", "list-units", "--type=socket", "--state=active", "--no-legend", "--plain"], capture_output=True, text=True, timeout=30).stdout
    owned_sockets = [line.split()[0] for line in sockets.splitlines() if line.split() and re.fullmatch(r"(?:masspanel|grommunio|gromox)[-a-z0-9]*\.socket", line.split()[0])]
    return owned_timers + owned_sockets + [unit for unit in units if SERVICE.fullmatch(unit)]


def paths():
    missing = [path for path in REQUIRED if not Path(path).exists()]
    if not Path('/var/lib/masspanel/masspanel.db').is_file():
        missing.append('/var/lib/masspanel/masspanel.db')
    if missing:
        raise ValueError('Incomplete full-hosting installation: ' + ', '.join(missing))
    return list(REQUIRED) + [path for path in OPTIONAL if Path(path).exists()]


@contextlib.contextmanager
def termination_handlers(ignore=False):
    def interrupted(number, frame):
        raise InterruptedError('Recovery interrupted by signal '+str(number))
    signals = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
    previous = {number: signal.getsignal(number) for number in signals}
    try:
        for number in signals:
            signal.signal(number, signal.SIG_IGN if ignore else interrupted)
        yield
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def restart_units(units):
    failures = []
    # A second Ctrl-C/TERM must not interrupt restoring the paused services.
    with termination_handlers(ignore=True):
        for unit in reversed(units):
            try: command(['systemctl', 'start', unit], timeout=120)
            except Exception: failures.append(unit)
    return failures


def resume_services():
    journal = STATE/'current/services.json'
    private_file(journal)
    units = json.loads(journal.read_text())
    def allowed(unit):
        return isinstance(unit,str) and (SERVICE.fullmatch(unit) or
            re.fullmatch(r'masspanel[-a-z0-9]*\.timer',unit) or
            re.fullmatch(r'(?:masspanel|grommunio|gromox)[-a-z0-9]*\.socket',unit))
    if not isinstance(units,list) or len(units)>200 or not all(allowed(unit) for unit in units) or len(set(units))!=len(units):
        raise ValueError('Invalid recovery service journal; no service changes made.')
    failures = restart_units(units)
    if failures: raise RuntimeError('Services need manual restart: '+', '.join(failures))
    return {'services_resumed':units, 'backup_completed':False, 'partial_work_retained':True}


def backup(config, maintenance=False):
    included = paths()
    repository = config['repository']
    if repository.startswith('/') and any(Path(repository).resolve().is_relative_to(Path(item)) for item in included):
        raise ValueError('The backup repository must be outside every included directory.')
    if not maintenance:
        raise ValueError('Full backups pause website/mail writers. Schedule a maintenance window and pass --maintenance-window.')
    restic(config, 'snapshots', '--json', stdout=subprocess.DEVNULL)
    work = STATE / 'current'
    if work.exists():
        raise ValueError('A previous recovery work directory remains. Inspect it before retrying.')
    work.mkdir(mode=0o700)
    writers = active_writers()
    stopped = []
    completed = False
    restart_failures = []
    try:
        (work / 'services.json').write_text(json.dumps(writers))
        # Separate calls record exactly which units must be restored if one stop fails.
        for unit in writers:
            stopped.append(unit)
            command(['systemctl', 'stop', unit], timeout=120)
        with (work / 'databases.sql').open('xb') as output:
            command(['mariadb-dump', '--all-databases', '--single-transaction', '--routines', '--events', '--triggers', '--hex-blob'], stdout=output, stderr=subprocess.PIPE)
        with sqlite3.connect('/var/lib/masspanel/masspanel.db') as source, sqlite3.connect(work / 'panel.sqlite') as target:
            source.backup(target)
            if target.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Panel database integrity check failed.')
        packages = ['dpkg-query', '-W'] if shutil.which('dpkg-query') else ['rpm', '-qa']
        package_list = command(packages, capture_output=True, text=True, timeout=60).stdout
        (work / 'packages.txt').write_text(package_list)
        (work / 'manifest.json').write_text(json.dumps({'schema': 1, 'created_at': int(time.time()), 'scope': 'full-server',
            'os_release': Path('/etc/os-release').read_text(), 'paths': included, 'writers_stopped': writers,
            'restore_requirements': ['Matching OS and package versions', 'Empty isolated destination', 'Account UID/GID conflict review', 'Mail and SQL restore acceptance test']}, indent=2))
        # Includes mailbox stores, SQL accounts/grants, Linux password hashes and settings
        # in one encrypted snapshot. Mail spools and additional services need separate review.
        result = restic(config, 'backup', '--json', '--tag', 'masspanel-full-v1', *included, str(work), capture_output=True, text=True)
        summaries = [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
        summary = next((item for item in reversed(summaries) if item.get('message_type') == 'summary'), None)
        if not summary or not summary.get('snapshot_id'):
            raise ValueError('No completed restic snapshot was reported.')
        completed = True
    finally:
        restart_failures = restart_units(stopped)
        if completed:
            shutil.rmtree(work)
        if restart_failures:
            raise RuntimeError('Services need manual restart: ' + ', '.join(restart_failures))
    restic(config, 'check', '--read-data', stdout=subprocess.DEVNULL)
    return {'snapshot_id': summary['snapshot_id'], 'repository_data_verified': True, 'restore_rehearsed': False}


def restore_stage(config, snapshot, target):
    if not re.fullmatch(r'[a-f0-9]{8,64}', snapshot):
        raise ValueError('Use an explicit snapshot ID, never latest for recovery.')
    target = Path(target)
    if not target.is_absolute() or target.exists() or target.is_symlink():
        raise ValueError('Restore target must be a new absolute directory.')
    target.parent.resolve(strict=True)
    # A staged restore cannot clobber a running host, even if the snapshot is mistaken.
    target.mkdir(mode=0o700)
    restic(config, 'restore', snapshot, '--target', str(target), '--verify')
    return {'staged_at': str(target), 'files_verified': True, 'live_system_modified': False,
            'next': 'Follow docs/RECOVERY.md to rehearse SQL, identity and mail restoration on an isolated matching server.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=CONFIG)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('plan'); sub.add_parser('init'); sub.add_parser('check'); sub.add_parser('snapshots'); sub.add_parser('resume-services')
    create = sub.add_parser('backup'); create.add_argument('--maintenance-window', action='store_true')
    restore = sub.add_parser('restore-stage'); restore.add_argument('snapshot'); restore.add_argument('target')
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit('Recovery requires root.')
    os.umask(0o077)
    config = None if args.action == 'resume-services' else load_config(args.config)
    STATE.mkdir(mode=0o700, exist_ok=True)
    with (STATE / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == 'resume-services':
            print(json.dumps(resume_services()))
        elif args.action == 'plan':
            print(json.dumps({'paths': paths(), 'pause_services': active_writers(), 'coverage': 'full-server', 'per_client_restore': 'manual', 'changes': False}, indent=2))
        elif args.action == 'backup':
            with termination_handlers():
                print(json.dumps(backup(config, args.maintenance_window)))
        elif args.action == 'restore-stage':
            print(json.dumps(restore_stage(config, args.snapshot, args.target)))
        elif args.action == 'check':
            restic(config, 'check', '--read-data')
        else:
            restic(config, args.action)


if __name__ == '__main__':
    main()
