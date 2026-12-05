"""Persistent browser sessions and RFC 6238 authenticators.

Secrets are encrypted at rest; cookies contain only random session identifiers.
The SQLite transactions serialize OTP consumption across gunicorn workers.
"""
import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from urllib.parse import quote

from argon2.exceptions import VerificationError, InvalidHashError
from cryptography.fernet import Fernet
from flask import jsonify, request, session
from passwords import verify_password


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def totp(secret, step, digits=6):
    key = base64.b32decode(secret)
    mac = hmac.new(key, struct.pack('>Q', step), hashlib.sha1).digest()
    offset = mac[-1] & 15
    return str((struct.unpack('>I', mac[offset:offset + 4])[0] & 0x7fffffff) % (10 ** digits)).zfill(digits)


class Security:
    def __init__(self, panel):
        self.p = panel
        self.cipher = Fernet(base64.urlsafe_b64encode(hashlib.sha256(
            ('masspanel-mfa-v1:' + panel.app.secret_key).encode()).digest()))

    def initialize(self, conn):
        conn.executescript('''
          CREATE TABLE IF NOT EXISTS browser_sessions(
            id TEXT PRIMARY KEY, username TEXT NOT NULL, created_at INTEGER NOT NULL,
            last_seen INTEGER NOT NULL, expires_at INTEGER NOT NULL, user_agent TEXT NOT NULL,
            remote_addr TEXT NOT NULL, FOREIGN KEY(username) REFERENCES accounts(username) ON DELETE CASCADE);
          CREATE TABLE IF NOT EXISTS authenticators(
            username TEXT PRIMARY KEY, secret TEXT, pending TEXT, pending_until INTEGER,
            last_step INTEGER NOT NULL DEFAULT -1, recovery TEXT NOT NULL DEFAULT '[]',
            FOREIGN KEY(username) REFERENCES accounts(username) ON DELETE CASCADE);
          CREATE TABLE IF NOT EXISTS auth_limits(key TEXT PRIMARY KEY, started INTEGER NOT NULL, attempts INTEGER NOT NULL);
        ''')

    def limited(self, key, maximum=8, window=900):
        stamp = int(time.time())
        with self.p.db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM auth_limits WHERE started < ?', (stamp - 86400,))
            row = c.execute('SELECT * FROM auth_limits WHERE key=?', (digest(key),)).fetchone()
            count = row['attempts'] if row and row['started'] > stamp - window else 0
            start = row['started'] if count else stamp
            c.execute('INSERT OR REPLACE INTO auth_limits VALUES(?,?,?)', (digest(key), start, count + 1))
            return count >= maximum

    def create_session(self, username):
        raw = secrets.token_urlsafe(32)
        stamp = int(time.time())
        with self.p.db() as c:
            c.execute('DELETE FROM browser_sessions WHERE expires_at < ?', (stamp,))
            c.execute('INSERT INTO browser_sessions VALUES(?,?,?,?,?,?,?)',
                      (digest(raw), username, stamp, stamp, stamp + 1800,
                       request.user_agent.string[:256], request.remote_addr or ''))
        session['sid'] = raw

    def validate(self):
        if not session.get('username'):
            return None
        owner = session.get('_impersonator_username', session['username'])
        stamp = int(time.time())
        with self.p.db() as c:
            row = c.execute('SELECT s.*,a.active,a.role FROM browser_sessions s JOIN accounts a USING(username) WHERE s.id=? AND s.username=?',
                            (digest(session.get('sid', '')), owner)).fetchone()
            target = c.execute('SELECT active,role,system_username FROM accounts WHERE username=?', (session['username'],)).fetchone()
            valid = row and row['active'] and row['expires_at'] > stamp and target and target['active']
            if session.get('_impersonator_username'):
                valid = valid and row['role'] == 'admin' and target['role'] == 'client'
            else:
                valid = valid and target['role'] == session.get('role')
            if valid:
                session['system_username'] = target['system_username']
                c.execute('UPDATE browser_sessions SET last_seen=?,expires_at=? WHERE id=?', (stamp, stamp + 1800, row['id']))
                return None
        session.clear()
        return jsonify(error='Your session has expired or was revoked. Sign in again.'), 401

    def revoke(self, username, keep=None):
        with self.p.db() as c:
            c.execute('DELETE FROM browser_sessions WHERE username=? AND id<>?', (username, digest(keep or '')))

    def enabled(self, username):
        with self.p.db() as c:
            row = c.execute('SELECT secret FROM authenticators WHERE username=?', (username,)).fetchone()
            return bool(row and row['secret'])

    def verify(self, username, code):
        code = str(code or '').strip()
        if not code.isascii() or len(code) > 128: return False
        with self.p.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT * FROM authenticators WHERE username=?', (username,)).fetchone()
            if not row or not row['secret']:
                return True
            hashes = json.loads(row['recovery'])
            matched = next((v for v in hashes if hmac.compare_digest(v, digest(code))), None)
            if matched:
                hashes.remove(matched)
                c.execute('UPDATE authenticators SET recovery=? WHERE username=?', (json.dumps(hashes), username))
                return True
            secret = self.cipher.decrypt(row['secret'].encode()).decode()
            step = int(time.time()) // 30
            for candidate in (step, step - 1, step + 1):
                if candidate > row['last_step'] and hmac.compare_digest(totp(secret, candidate), code):
                    c.execute('UPDATE authenticators SET last_step=? WHERE username=?', (candidate, username))
                    return True
        return False

    def reauthenticate(self, payload):
        if session.get('_impersonator_username'):
            return False
        username = session['username']
        if self.limited('reauth:' + username):
            return False
        with self.p.db() as c:
            row = c.execute('SELECT password_hash FROM accounts WHERE username=? AND active=1', (username,)).fetchone()
        try:
            valid = row and verify_password(self.p.ph, row['password_hash'], str(payload.get('password', '')))
        except (VerificationError, InvalidHashError):
            valid = False
        return valid and self.verify(username, payload.get('code'))

    def register(self):
        p = self.p
        # Register before the package feature hook: stale sessions never authorize requests.
        p.app.before_request_funcs.setdefault(None, []).insert(0, self.validate)

        @p.app.get('/api/account/security')
        @p.require_auth
        def security_status():
            if session.get('_impersonator_username'):
                return jsonify(error='Leave impersonation to manage security.'), 403
            with p.db() as c:
                rows = c.execute('SELECT id,created_at,last_seen,user_agent,remote_addr FROM browser_sessions WHERE username=? AND expires_at>? ORDER BY last_seen DESC', (session['username'], int(time.time()))).fetchall()
                row = c.execute('SELECT recovery FROM authenticators WHERE username=?', (session['username'],)).fetchone()
            return jsonify(mfa_enabled=self.enabled(session['username']), recovery_remaining=len(json.loads(row['recovery'])) if row else 0,
                           sessions=[dict(r, current=r['id'] == digest(session.get('sid', ''))) for r in rows])

        @p.app.post('/api/account/security/enroll')
        @p.require_auth
        @p.require_csrf
        def enroll_authenticator():
            data = request.get_json(silent=True) or {}
            if not self.reauthenticate(data):
                return jsonify(error='Password and current second factor required.'), 403
            secret = base64.b32encode(secrets.token_bytes(20)).decode()
            with p.db() as c:
                c.execute('INSERT INTO authenticators(username,pending,pending_until) VALUES(?,?,?) ON CONFLICT(username) DO UPDATE SET pending=excluded.pending,pending_until=excluded.pending_until',
                          (session['username'], self.cipher.encrypt(secret.encode()).decode(), int(time.time()) + 600))
            p.audit('security.mfa.enroll')
            return jsonify(secret=secret, uri='otpauth://totp/' + quote('MassPanel:' + session['username'], safe='') + '?secret=' + secret + '&issuer=MassPanel&algorithm=SHA1&digits=6&period=30')

        @p.app.post('/api/account/security/confirm')
        @p.require_auth
        @p.require_csrf
        def confirm_authenticator():
            if session.get('_impersonator_username') or self.limited('enroll:' + session['username']):
                return jsonify(error='Confirmation unavailable. Try again later.'), 403
            code = str((request.get_json(silent=True) or {}).get('code', ''))
            if not code.isascii() or len(code) != 6: return jsonify(error='Enter a six-digit code.'), 400
            with p.db() as c:
                c.execute('BEGIN IMMEDIATE')
                row = c.execute('SELECT * FROM authenticators WHERE username=?', (session['username'],)).fetchone()
                if not row or not row['pending'] or row['pending_until'] < time.time():
                    return jsonify(error='Enrollment expired. Start again.'), 400
                secret = self.cipher.decrypt(row['pending'].encode()).decode()
                step = int(time.time()) // 30
                match = next((s for s in (step, step - 1, step + 1) if hmac.compare_digest(totp(secret, s), code)), None)
                if match is None:
                    return jsonify(error='Incorrect authenticator code.'), 400
                codes = [secrets.token_hex(10) for _ in range(10)]
                c.execute('UPDATE authenticators SET secret=pending,pending=NULL,pending_until=NULL,last_step=?,recovery=? WHERE username=?',
                          (match, json.dumps([digest(v) for v in codes]), session['username']))
            self.revoke(session['username'])
            self.create_session(session['username'])
            p.audit('security.mfa.enabled')
            return jsonify(ok=True, recovery_codes=codes)

        @p.app.post('/api/account/security/disable')
        @p.require_auth
        @p.require_csrf
        def disable_authenticator():
            if not self.reauthenticate(request.get_json(silent=True) or {}):
                return jsonify(error='Password and second factor required.'), 403
            with p.db() as c:
                c.execute('DELETE FROM authenticators WHERE username=?', (session['username'],))
            self.revoke(session['username'])
            self.create_session(session['username'])
            p.audit('security.mfa.disabled')
            return jsonify(ok=True)

        @p.app.delete('/api/account/sessions/<session_id>')
        @p.require_auth
        @p.require_csrf
        def revoke_session(session_id):
            if session.get('_impersonator_username'):
                return jsonify(error='Leave impersonation to manage security.'), 403
            with p.db() as c:
                if session_id == 'all':
                    c.execute('DELETE FROM browser_sessions WHERE username=?', (session['username'],))
                else:
                    c.execute('DELETE FROM browser_sessions WHERE username=? AND id=?', (session['username'], session_id))
            if session_id in ('all', digest(session.get('sid', ''))):
                session.clear()
            p.audit('security.sessions.revoked', session_id)
            return jsonify(ok=True)
