"""Scoped automation credentials, durable provisioning jobs and signed webhooks."""
import functools
import hashlib
import hmac
import http.client
import ipaddress
import json
import secrets
import socket
import ssl
import time
from urllib.parse import urlsplit

from flask import jsonify, request, session
from account_security import digest

SCOPES = {'sites:read', 'backups:read', 'monitor:read', 'provision:write'}


def deliver_webhook(url, secret, payload):
    """Pin a public DNS answer, verify TLS against hostname, never follow redirects."""
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment or parsed.port not in (None, 443):
        raise ValueError('Use an HTTPS webhook URL on port 443 without credentials or fragments.')
    addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError('Webhook destinations must resolve only to public addresses.')
    target = addresses[0][4][0]
    stamp = str(int(time.time()))
    body = json.dumps(payload, separators=(',', ':'), sort_keys=True).encode()
    signature = hmac.new(secret.encode(), stamp.encode() + b'.' + body, hashlib.sha256).hexdigest()
    connection = http.client.HTTPSConnection(parsed.hostname, timeout=8, context=ssl.create_default_context())
    raw = socket.create_connection((target, 443), timeout=8)
    try:
        connection.sock = connection._context.wrap_socket(raw, server_hostname=parsed.hostname)
        connection.request('POST', parsed.path or '/' if not parsed.query else (parsed.path or '/') + '?' + parsed.query,
                           body, {'Content-Type': 'application/json', 'X-MassPanel-Timestamp': stamp, 'X-MassPanel-Signature': signature})
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise RuntimeError('Webhook returned HTTP ' + str(response.status))
    finally:
        connection.close()
        raw.close()


class Automation:
    def __init__(self, panel):
        self.p = panel

    def initialize(self, c):
        c.executescript('''
          CREATE TABLE IF NOT EXISTS automation_tokens(id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL,
            username TEXT NOT NULL, name TEXT NOT NULL, scopes TEXT NOT NULL, created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL, last_used INTEGER, FOREIGN KEY(username) REFERENCES accounts(username) ON DELETE CASCADE);
          CREATE TABLE IF NOT EXISTS provisioning_jobs(id TEXT PRIMARY KEY, token_id TEXT NOT NULL, username TEXT NOT NULL,
            idempotency_key TEXT NOT NULL, request_hash TEXT NOT NULL, payload TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued', created_at INTEGER NOT NULL, completed_at INTEGER,
            result TEXT, UNIQUE(token_id,idempotency_key));
          CREATE TABLE IF NOT EXISTS webhook_settings(id INTEGER PRIMARY KEY CHECK(id=1), url TEXT NOT NULL, secret TEXT NOT NULL, enabled INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS webhook_events(id TEXT PRIMARY KEY, payload TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
            next_attempt INTEGER NOT NULL, delivered_at INTEGER, last_error TEXT);
        ''')

    def authenticate(self, scope):
        def decorate(fn):
            @functools.wraps(fn)
            def wrapped(*args, **kwargs):
                raw = request.headers.get('Authorization', '')
                if not raw.startswith('Bearer mp_') or len(raw) > 150:
                    return jsonify(error='Bearer token required.'), 401
                with self.p.db() as c:
                    token = c.execute("SELECT t.* FROM automation_tokens t JOIN accounts a USING(username) WHERE t.token_hash=? AND t.expires_at>? AND a.active=1 AND a.role='admin'", (digest(raw[7:]), int(time.time()))).fetchone()
                    if not token:
                        return jsonify(error='Token expired or revoked.'), 401
                    if scope not in json.loads(token['scopes']):
                        return jsonify(error='Token does not have the required scope.'), 403
                    c.execute('UPDATE automation_tokens SET last_used=? WHERE id=?', (int(time.time()), token['id']))
                if self.p.security.limited('api:' + token['id'], 120, 60):
                    return jsonify(error='Rate limit exceeded.'), 429
                return fn(dict(token), *args, **kwargs)
            return wrapped
        return decorate

    def event(self, kind, detail):
        with self.p.db() as c:
            if not c.execute('SELECT 1 FROM webhook_settings WHERE enabled=1').fetchone():
                return
            event_id = secrets.token_hex(16)
            payload = json.dumps(dict(id=event_id, event=kind, created_at=int(time.time()), data=detail))
            c.execute('INSERT INTO webhook_events(id,payload,next_attempt) VALUES(?,?,?)', (event_id, payload, int(time.time())))

    def process_job(self):
        p = self.p
        with p.db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute("UPDATE provisioning_jobs SET status='needs_review' WHERE status='running' AND created_at<?", (int(time.time()) - 3600,))
            row = c.execute("SELECT * FROM provisioning_jobs WHERE status='queued' ORDER BY created_at LIMIT 1").fetchone()
            if not row:
                return
            c.execute("UPDATE provisioning_jobs SET status='running' WHERE id=?", (row['id'],))
            active = c.execute("SELECT 1 FROM automation_tokens t JOIN accounts a USING(username) WHERE t.id=? AND t.expires_at>? AND a.active=1 AND a.role='admin'", (row['token_id'], int(time.time()))).fetchone()
        if not active:
            status, code = 'failed', 401
        else:
            try:
                with p.app.test_request_context('/api/domains', method='POST', json=json.loads(row['payload']), headers={'X-CSRF-Token': 'job'}):
                    session.update(username=row['username'], role='admin', csrf='job')
                    response = p.app.make_response(p.create_domain())
                    code = response.status_code
                    status = 'succeeded' if code < 400 else 'failed'
            except Exception:
                # A partial mutation cannot safely be retried automatically.
                status, code = 'needs_review', 500
        with p.db() as c:
            c.execute('UPDATE provisioning_jobs SET status=?,completed_at=?,result=? WHERE id=?', (status, int(time.time()), json.dumps({'http_status': code}), row['id']))
        self.event('provisioning.completed', {'job_id': row['id'], 'status': status})

    def process_webhook(self):
        p = self.p
        stamp = int(time.time())
        with p.db() as c:
            c.execute('BEGIN IMMEDIATE')
            config = c.execute('SELECT * FROM webhook_settings WHERE enabled=1').fetchone()
            row = c.execute('SELECT * FROM webhook_events WHERE delivered_at IS NULL AND attempts<8 AND next_attempt<=? ORDER BY next_attempt LIMIT 1', (stamp,)).fetchone()
            if not row or not config:
                return
            c.execute('UPDATE webhook_events SET attempts=attempts+1,next_attempt=? WHERE id=?', (stamp + min(3600, 30 * 2 ** row['attempts']), row['id']))
        try:
            deliver_webhook(config['url'], p.security.cipher.decrypt(config['secret'].encode()).decode(), json.loads(row['payload']))
            with p.db() as c:
                c.execute('UPDATE webhook_events SET delivered_at=?,last_error=NULL WHERE id=?', (stamp, row['id']))
        except Exception:
            with p.db() as c:
                c.execute("UPDATE webhook_events SET last_error='Delivery failed; verify endpoint connectivity and response.' WHERE id=?", (row['id'],))

    def register(self):
        p = self.p
        @p.app.get('/api/automation')
        @p.require_auth
        @p.require_admin
        def automation_status():
            with p.db() as c:
                tokens = [dict(r, scopes=json.loads(r['scopes'])) for r in c.execute('SELECT id,name,scopes,created_at,expires_at,last_used FROM automation_tokens WHERE username=?', (session['username'],))]
                jobs = [dict(r) for r in c.execute('SELECT id,status,created_at,completed_at FROM provisioning_jobs ORDER BY created_at DESC LIMIT 50')]
                webhook = c.execute('SELECT url,enabled FROM webhook_settings WHERE id=1').fetchone()
                failures = c.execute('SELECT COUNT(*) FROM webhook_events WHERE delivered_at IS NULL AND attempts>=8').fetchone()[0]
            return jsonify(tokens=tokens, jobs=jobs, scopes=sorted(SCOPES), webhook=dict(webhook) if webhook else None, failed_deliveries=failures)

        @p.app.post('/api/automation/tokens')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def create_automation_token():
            data = request.get_json(silent=True) or {}
            if not p.security.reauthenticate(data):
                return jsonify(error='Password and current second factor required.'), 403
            scopes = data.get('scopes', [])
            name = str(data.get('name', '')).strip()
            days = data.get('days', 90)
            if not isinstance(scopes, list) or not scopes or any(v not in SCOPES for v in scopes) or not 1 <= len(name) <= 80 or type(days) is not int or not 1 <= days <= 365:
                return jsonify(error='Provide a name, allowed scopes and expiry between 1 and 365 days.'), 400
            raw = 'mp_' + secrets.token_urlsafe(32)
            with p.db() as c:
                c.execute('INSERT INTO automation_tokens VALUES(?,?,?,?,?,?,?,NULL)', (secrets.token_hex(12), digest(raw), session['username'], name, json.dumps(sorted(set(scopes))), int(time.time()), int(time.time()) + days * 86400))
            p.audit('automation.token.created', name)
            return jsonify(token=raw), 201

        @p.app.delete('/api/automation/tokens/<token_id>')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def delete_automation_token(token_id):
            with p.db() as c:
                c.execute('DELETE FROM automation_tokens WHERE id=? AND username=?', (token_id, session['username']))
            p.audit('automation.token.revoked', token_id)
            return jsonify(ok=True)

        @p.app.put('/api/automation/webhook')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def set_webhook():
            data = request.get_json(silent=True) or {}
            if not p.security.reauthenticate(data):
                return jsonify(error='Password and current second factor required.'), 403
            url = str(data.get('url', '')).strip()
            parsed = urlsplit(url)
            try:
                valid = len(url) <= 2048 and parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password and not parsed.fragment and parsed.port in (None, 443)
            except ValueError:
                valid = False
            if not valid:
                return jsonify(error='Enter an HTTPS webhook URL on port 443.'), 400
            secret = secrets.token_urlsafe(32)
            with p.db() as c:
                c.execute('INSERT OR REPLACE INTO webhook_settings VALUES(1,?,?,?)', (url, p.security.cipher.encrypt(secret.encode()).decode(), int(bool(data.get('enabled', True)))))
            p.audit('automation.webhook.updated')
            return jsonify(ok=True, signing_secret=secret)

        @p.app.get('/api/v1/domains')
        @self.authenticate('sites:read')
        def api_domains(token):
            with p.db() as c:
                rows = c.execute('SELECT domain,owner,ssl_mode,suspended FROM domains ORDER BY domain').fetchall()
            return jsonify(domains=[dict(r) for r in rows])

        @p.app.get('/api/v1/backups')
        @self.authenticate('backups:read')
        def api_backups(token):
            with p.db() as c:
                rows = c.execute('SELECT id,domain,size_bytes,created_at FROM backups ORDER BY id DESC LIMIT 100').fetchall()
            return jsonify(backups=[dict(r) for r in rows], coverage='website-files-only')

        @p.app.get('/api/v1/alerts')
        @self.authenticate('monitor:read')
        def api_alerts(token):
            with p.db() as c:
                rows = c.execute('SELECT * FROM operational_alerts WHERE resolved_at IS NULL ORDER BY first_seen').fetchall()
            return jsonify(alerts=[dict(r) for r in rows])

        @p.app.post('/api/v1/jobs')
        @self.authenticate('provision:write')
        def queue_job(token):
            data = request.get_json(silent=True) or {}
            key = request.headers.get('Idempotency-Key', '')
            if not 8 <= len(key) <= 128 or data.get('operation') != 'create_domain':
                return jsonify(error='Provide an Idempotency-Key (8–128 characters) and operation=create_domain.'), 400
            domain, owner = str(data.get('domain', '')).lower().strip('.'), str(data.get('owner', ''))
            if not p.DOMAIN.fullmatch(domain) or not p.USERNAME.fullmatch(owner):
                return jsonify(error='Valid domain and existing client owner required.'), 400
            payload = json.dumps({'domain': domain, 'owner': owner}, sort_keys=True)
            with p.db() as c:
                c.execute('BEGIN IMMEDIATE')
                existing = c.execute('SELECT * FROM provisioning_jobs WHERE token_id=? AND idempotency_key=?', (token['id'], key)).fetchone()
                if existing:
                    if existing['request_hash'] != digest(payload):
                        return jsonify(error='Idempotency-Key already used with different input.'), 409
                    return jsonify(id=existing['id'], status=existing['status']), 200
                job_id = secrets.token_hex(16)
                c.execute('INSERT INTO provisioning_jobs(id,token_id,username,idempotency_key,request_hash,payload,created_at) VALUES(?,?,?,?,?,?,?)', (job_id, token['id'], token['username'], key, digest(payload), payload, int(time.time())))
            return jsonify(id=job_id, status='queued'), 202

        @p.app.get('/api/v1/jobs/<job_id>')
        @self.authenticate('provision:write')
        def get_job(token, job_id):
            with p.db() as c:
                row = c.execute('SELECT id,status,created_at,completed_at,result FROM provisioning_jobs WHERE id=? AND token_id=?', (job_id, token['id'])).fetchone()
            return jsonify(dict(row)) if row else (jsonify(error='Job not found.'), 404)
