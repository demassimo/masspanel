"""Persistent, opt-out routine maintenance. No destructive repair or automatic upgrades."""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import tarfile
import tempfile
import time
import urllib.request

import maxminddb
from flask import jsonify, request
from analytics_atlas import database_info, MAX_DATABASE

JOBS = {
    'geoip': ('Country map database', 86400),
    'panel_backup': ('Daily panel recovery backup', 86400),
    'website_defaults': ('Nightly website backup setup', 3600),
    'website_access': ('Website panel shortcuts', 3600),
    'wordpress_discovery': ('Existing WordPress discovery', 60),
    'certificates': ('Certificate expiry checks', 86400),
}


@contextmanager
def maintenance_lock(base, blocking=True):
    root = Path(base) / 'maintenance'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / 'worker.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield


def bounded_copy(source, destination, limit=MAX_DATABASE):
    size = 0
    while chunk := source.read(65536):
        size += len(chunk)
        if size > limit:
            raise ValueError('Database exceeds the size limit')
        destination.write(chunk)
    return size


def read_geo(path):
    with maxminddb.open_database(str(path)) as reader:
        info = database_info(reader)
        for address in ('1.1.1.1', '8.8.8.8', '2001:4860:4860::8888'):
            reader.get(address)
        return info


class MaintenanceFailure(RuntimeError):
    """Operator-safe fixed diagnostic, without raw exception output."""


class Maintenance:
    def __init__(self, panel):
        self.p = panel

    def initialize(self, c):
        c.executescript('''CREATE TABLE IF NOT EXISTS maintenance_jobs(
          name TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 1,
          next_run INTEGER NOT NULL DEFAULT 0, last_run INTEGER,
          status TEXT NOT NULL DEFAULT 'pending', detail TEXT NOT NULL DEFAULT '',
          failures INTEGER NOT NULL DEFAULT 0);
          CREATE TABLE IF NOT EXISTS maintenance_coverage(
          domain TEXT PRIMARY KEY REFERENCES domains(domain) ON DELETE CASCADE);''')
        for name in JOBS:
            c.execute('INSERT OR IGNORE INTO maintenance_jobs(name,next_run) VALUES(?,?)', (name, int(time.time())))

    def status(self):
        with self.p.db() as c:
            rows = c.execute('SELECT * FROM maintenance_jobs ORDER BY name').fetchall()
        return {'jobs': [dict(dict(r), label=JOBS[r['name']][0], interval_seconds=JOBS[r['name']][1]) for r in rows if r['name'] in JOBS],
                'backup_scope': 'Panel recovery: database and encryption key, seven local copies. Website schedules: files only, up to three copies. Mail, hosted SQL databases and off-server disaster recovery need separate backups.'}

    def tick(self):
        try:
            with maintenance_lock(self.p.BASE, blocking=False):
                for name, (_, interval) in JOBS.items():
                    stamp = int(time.time())
                    with self.p.db() as c:
                        row = c.execute('SELECT * FROM maintenance_jobs WHERE name=?', (name,)).fetchone()
                        if not row['enabled'] or row['next_run'] > stamp:
                            continue
                        c.execute("UPDATE maintenance_jobs SET status='running',last_run=?,next_run=? WHERE name=?", (stamp, stamp + 900, name))
                    try:
                        detail = getattr(self, name)()
                        status, failures, delay = 'success', 0, interval
                    except Exception as exc:
                        # Never persist arbitrary subprocess output, URLs with credentials or secrets.
                        detail = str(exc) if isinstance(exc, MaintenanceFailure) else f'{JOBS[name][0]} failed ({type(exc).__name__}). The next run will retry.'
                        status, failures = 'failed', row['failures'] + 1
                        delay = min(86400, 900 * 2 ** min(failures - 1, 6))
                    with self.p.db() as c:
                        c.execute('UPDATE maintenance_jobs SET status=?,detail=?,failures=?,next_run=? WHERE name=?',
                                  (status, detail, failures, int(time.time()) + delay, name))
                return True
        except BlockingIOError:
            return False

    def wordpress_discovery(self):
        return self.p.wordpress_discovery.scan()

    def geoip(self):
        folder = Path(self.p.BASE) / 'geoip'
        folder.mkdir(mode=0o750, parents=True, exist_ok=True)
        path, source = folder / 'country.mmdb', folder / 'database-source.json'
        old = None
        if path.exists():
            try:
                provenance = json.loads(source.read_text()) if source.exists() else {}
            except (ValueError, OSError):
                provenance = {}
            # Only update the exact file we own; never infer ownership from MMDB branding.
            if provenance.get('provider') != 'DB-IP' or hashlib.sha256(path.read_bytes()).hexdigest() not in {provenance.get('sha256'), provenance.get('previous_sha256')}:
                with self.p.db() as c:
                    c.execute("UPDATE maintenance_jobs SET enabled=0 WHERE name='geoip'")
                return 'Custom database preserved; automatic replacement is paused.'
            old = read_geo(path)
            if datetime.fromtimestamp(old['built_at'], timezone.utc).strftime('%Y-%m') >= datetime.now(timezone.utc).strftime('%Y-%m'):
                return 'DB-IP country database is current. Local lookups; no visitor IPs are sent to the provider.'
        month = datetime.now(timezone.utc).strftime('%Y-%m')
        url = f'https://download.db-ip.com/free/dbip-country-lite-{month}.mmdb.gz'
        req = urllib.request.Request(url, headers={'User-Agent': 'MassPanel GeoIP database setup',
                                                   'Referer': 'https://db-ip.com/db/download/ip-to-country-lite'})
        with tempfile.TemporaryDirectory(dir=folder) as staging:
            archive, candidate = Path(staging) / 'country.gz', Path(staging) / 'country.mmdb'
            with urllib.request.urlopen(req, timeout=30) as response, archive.open('wb') as output:
                if not response.geturl().startswith('https://download.db-ip.com/free/'):
                    raise ValueError('Unexpected provider redirect')
                bounded_copy(response, output)
            with gzip.open(archive, 'rb') as compressed, candidate.open('wb') as output:
                bounded_copy(compressed, output)
                output.flush()
                os.fsync(output.fileno())
            info = read_geo(candidate)
            if info['type'] != 'DBIP-Country-Lite' or info['stale'] or (old and info['built_at'] < old['built_at']):
                raise ValueError('Unexpected or outdated provider database')
            digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
            metadata = Path(staging) / 'source.json'
            metadata.write_text(json.dumps({'provider': 'DB-IP', 'release': month, 'url': url,
                'license': 'CC BY 4.0', 'attribution_url': 'https://db-ip.com', 'sha256': digest,
                'previous_sha256': hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None, 'metadata': info}, indent=2))
            candidate.chmod(0o640)
            metadata.chmod(0o640)
            if path.exists():
                shutil.copy2(path, folder / 'country.previous.mmdb')
            # Write provenance first: interruption leaves a safe ownership mismatch, never
            # falsely treats an unknown replacement as a provider-managed database.
            os.replace(metadata, source)
            os.replace(candidate, path)
        return f'DB-IP {month} installed and validated for IPv4 and IPv6. Previous database retained when available.'

    def panel_backup(self):
        folder = Path(self.p.BASE) / 'maintenance' / 'backups'
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if shutil.disk_usage(folder).free < max(256 * 1024 * 1024, Path(self.p.DB_PATH).stat().st_size * 3):
            raise MaintenanceFailure('Panel backup paused for this run: not enough free disk space. Free space or move backups off-server; MassPanel will retry.')
        with tempfile.TemporaryDirectory(dir=folder) as staging:
            snapshot = Path(staging) / 'masspanel.db'
            with closing(self.p.db()) as source, closing(sqlite3.connect(snapshot)) as target:
                source.backup(target)
                if target.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise RuntimeError('Backup verification failed')
            recovery = Path(staging) / 'recovery.json'
            recovery.write_text(json.dumps({'MASSPANEL_SECRET_KEY': self.p.app.secret_key,
                                            'created_at': self.p.now(), 'scope': 'Panel state only'}))
            archive = Path(staging) / 'backup.tar.gz'
            with tarfile.open(archive, 'w:gz') as output:
                output.add(snapshot, arcname='masspanel.db')
                output.add(recovery, arcname='recovery.json')
            # Verify the compressed archive before retaining it.
            with tarfile.open(archive, 'r:gz') as check:
                for member in check.getmembers():
                    with check.extractfile(member) as data:
                        while data.read(65536):
                            pass
            archive.chmod(0o600)
            name = f'panel-{time.time_ns()}.tar.gz'
            os.replace(archive, folder / name)
        for older in sorted(folder.glob('panel-*.tar.gz'), reverse=True)[7:]:
            older.unlink()
        return 'Panel database integrity verified; recovery key included in a private local archive. Latest seven copies retained.'

    def website_defaults(self):
        p = self.p
        created = skipped = 0
        with p.db() as c:
            c.execute('BEGIN IMMEDIATE')
            for row in c.execute('SELECT domain,owner FROM domains ORDER BY domain').fetchall():
                domain, owner = row['domain'], row['owner']
                if c.execute('SELECT 1 FROM maintenance_coverage WHERE domain=?', (domain,)).fetchone():
                    continue
                if not c.execute('SELECT 1 FROM backup_schedules WHERE domain=?', (domain,)).fetchone():
                    account = c.execute('SELECT username FROM accounts WHERE system_username=?', (owner,)).fetchone()
                    limit = p._package_limit(c, owner, 'backup_limit')
                    if (limit is not None and limit < 1) or (account and not p._effective_features(c, account[0]).get('backups')):
                        skipped += 1
                        continue
                    minute = int(hashlib.sha256(domain.encode()).hexdigest()[:8], 16) % 180
                    c.execute('''INSERT INTO backup_schedules(id,owner,domain,frequency,hour,minute,retention,created_at,updated_at)
                                 VALUES(?,?,?,'daily',?,?,?,?,?)''',
                              (secrets.token_hex(8), owner, domain, 2 + minute // 60, minute % 60, min(3, limit) if limit is not None else 3, p.now(), p.now()))
                    created += 1
                c.execute('INSERT INTO maintenance_coverage VALUES(?)', (domain,))
            p._sync_backup_schedules(c)
        return f'{created} nightly website file schedules added; {skipped} excluded by package settings. Existing, paused and previously removed schedules respected.'

    def website_access(self):
        url=self.p.product_settings().get('public_url','')
        if not url: raise MaintenanceFailure('Set the secure public panel URL in Settings to enable /masspanel on every website.')
        with self.p.db() as c: domains=[r[0] for r in c.execute('SELECT domain FROM domains')]
        self.p.helper({'operation':'website_access_sync','url':url,'domains':domains})
        return f'/masspanel redirects to the secure panel on {len(domains)} websites.'

    def certificates(self):
        result = self.p.helper({'operation': 'maintenance_certificates'})
        if not result.get('checked'):
            raise MaintenanceFailure('No certificates could be checked. Review the panel TLS configuration.')
        if result.get('expiring') or result.get('invalid'):
            raise MaintenanceFailure(f"{result.get('expiring', 0)} certificates expire within 30 days or are invalid. Review Certificates and Certbot renewal logs.")
        if result.get('managed') and not result.get('renewal_active'):
            raise MaintenanceFailure('Certbot-managed certificates exist but certbot.timer is inactive. Enable renewal or verify your alternative renewal scheduler.')
        return f"{result['checked']} certificates checked; none expire within 30 days. " + ('Certbot renewal timer is active.' if result.get('renewal_active') else 'No Certbot-managed certificates found; imported certificates need their own renewal.')

    def register(self):
        p = self.p
        @p.app.get('/api/maintenance')
        @p.require_auth
        @p.require_admin
        def maintenance_status():
            return jsonify(self.status())

        @p.app.post('/api/maintenance/<name>')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def maintenance_control(name):
            body = request.get_json(silent=True)
            if name not in JOBS or not isinstance(body, dict) or set(body) != {'action'} or not isinstance(body.get('action'), str) or body.get('action') not in {'pause', 'resume', 'run'}:
                return jsonify(error='Choose a maintenance job and pause, resume or run.'), 400
            try:
                with maintenance_lock(p.BASE, blocking=False), p.db() as c:
                    if body['action'] == 'pause':
                        c.execute('UPDATE maintenance_jobs SET enabled=0 WHERE name=?', (name,))
                    elif body['action'] == 'resume':
                        c.execute('UPDATE maintenance_jobs SET enabled=1,next_run=0 WHERE name=?', (name,))
                    else:
                        c.execute('UPDATE maintenance_jobs SET next_run=0 WHERE name=? AND enabled=1', (name,))
            except BlockingIOError:
                return jsonify(error='Maintenance is running. Try again shortly.'), 409
            p.audit('maintenance.' + body['action'], name)
            return jsonify(self.status())
