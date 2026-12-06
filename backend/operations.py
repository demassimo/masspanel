"""Tenant-aware onboarding, bounded diagnostics, and private support exports."""
import json
import dns.resolver
import dns.exception
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path
from flask import jsonify, request, session


def dns_query(name, kind):
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 3
    resolver.timeout = 2
    try:
        return '\n'.join(str(answer) for answer in resolver.resolve(name, kind))
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return ''
    except dns.exception.DNSException:
        return None


def mail_diagnostics(domain, hostname, selector='mail'):
    checks = []
    queries = [('MX', domain, 'MX', None, 'Point MX to your mail hostname.'),
               ('SPF', domain, 'TXT', 'v=spf1', 'Publish one SPF policy including your sending server or relay.'),
               ('DKIM', selector + '._domainkey.' + domain, 'TXT', 'p=', 'Generate mail DNS in MassPanel, then publish its DKIM key.'),
               ('DMARC', '_dmarc.' + domain, 'TXT', 'v=DMARC1', 'Publish a DMARC policy after validating SPF and DKIM.')]
    for label, name, kind, marker, fix in queries:
        value = dns_query(name, kind)
        present = bool(value and (not marker or marker.lower() in value.lower()))
        checks.append(dict(name=label, status='unknown' if value is None else 'pass' if present else 'warning',
                           detail='Record found; policy alignment is not verified.' if present else 'Lookup unavailable.' if value is None else 'Expected record was not found.', action=fix))
    if hostname:
        addresses = dns_query(hostname, 'A')
        checks.append(dict(name='Mail hostname', status='pass' if addresses else 'warning', detail='IPv4 address published.' if addresses else 'No IPv4 answer.', action='Publish the mail hostname A record.'))
        import ipaddress
        for value in (addresses or '').splitlines()[:4]:
            try:
                address = ipaddress.ip_address(value)
            except ValueError:
                continue
            ptr = dns_query(address.reverse_pointer, 'PTR')
            matches = bool(ptr and hostname.rstrip('.').lower() in [line.rstrip('.').lower() for line in ptr.splitlines()])
            checks.append(dict(name='Reverse DNS', status='unknown' if ptr is None else 'pass' if matches else 'warning', detail='PTR matches the mail hostname.' if matches else 'PTR does not match the mail hostname.', action='Ask the IP provider to set reverse DNS to your mail hostname.'))
    return checks


class Operations:
    def __init__(self, panel):
        self.p = panel

    def initialize(self, c):
        c.executescript('''CREATE TABLE IF NOT EXISTS operational_alerts(
          key TEXT PRIMARY KEY, severity TEXT NOT NULL, summary TEXT NOT NULL,
          first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL, resolved_at INTEGER);
        CREATE TABLE IF NOT EXISTS operations_state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        ''')

    def collect_alerts(self):
        p = self.p
        stamp = int(time.time())
        active = {}
        disk = p.psutil.disk_usage('/')
        if disk.percent >= 85:
            active['disk'] = ('critical' if disk.percent >= 95 else 'warning', 'Server disk usage is above ' + ('95%' if disk.percent >= 95 else '85%'))
        try:
            services = p.helper({'operation': 'service_list'})['services']
            for service in services:
                if (service.get('critical') or service.get('enabled')) and service['state'] not in {'active', 'activating'}:
                    active['service:' + service['name']] = ('critical', service['name'] + ' is not active')
        except (RuntimeError, KeyError):
            active['service-monitor'] = ('warning', 'Service checks are unavailable')
        with p.db() as c:
            failed = c.execute("SELECT COUNT(*) FROM backup_schedules WHERE enabled=1 AND last_status='failed'").fetchone()[0]
            if failed:
                active['backup-failure'] = ('critical', f'{failed} backup schedule(s) failed')
            unhealthy = c.execute("SELECT COUNT(*) FROM website_log_state WHERE status='unavailable' OR checked_at<?", (stamp-900,)).fetchone()[0]
            if unhealthy: active['website-analytics'] = ('warning', f'{unhealthy} website analytics source(s) need attention.')
            for row in c.execute("SELECT name,status,next_run,detail FROM maintenance_jobs WHERE enabled=1"):
                if row['status'] == 'failed' or (row['next_run'] and row['next_run'] < stamp - 1800) or (row['status'] == 'running' and row['next_run'] < stamp):
                    active['maintenance:' + row['name']] = ('warning', 'Automatic ' + row['name'].replace('_', ' ') + ' needs attention. Review Automatic maintenance.')
            for key, (severity, summary) in active.items():
                c.execute('INSERT INTO operational_alerts VALUES(?,?,?,?,?,NULL) ON CONFLICT(key) DO UPDATE SET severity=excluded.severity,summary=excluded.summary,first_seen=CASE WHEN resolved_at IS NOT NULL THEN excluded.first_seen ELSE first_seen END,last_seen=excluded.last_seen,resolved_at=NULL', (key, severity, summary, stamp, stamp))
            rows = c.execute('SELECT key FROM operational_alerts WHERE resolved_at IS NULL').fetchall()
            for row in rows:
                if row['key'] not in active:
                    c.execute('UPDATE operational_alerts SET resolved_at=? WHERE key=?', (stamp, row['key']))
            c.execute("INSERT OR REPLACE INTO operations_state VALUES('last_monitor_run',?)", (str(stamp),))
        return active

    def register(self):
        p = self.p
        @p.app.get('/api/onboarding')
        @p.require_auth
        def onboarding_status():
            with p.db() as c:
                query = 'SELECT domain,ssl_mode,owner FROM domains'
                rows = c.execute(query + (' ORDER BY domain' if session['role'] == 'admin' else ' WHERE owner=? ORDER BY domain'), () if session['role'] == 'admin' else (session.get('system_username'),)).fetchall()
                items = []
                features = p._session_features()
                for row in rows:
                    domain = row['domain']
                    checks = [dict(label='Website created', done=True, page='websites')]
                    if features.get('dns'):
                        checks.append(dict(label='DNS records configured', done=bool(c.execute('SELECT 1 FROM dns_records WHERE domain=?', (domain,)).fetchone()), page='dns'))
                    if features.get('ssl'):
                        checks.append(dict(label='Trusted HTTPS selected', done=row['ssl_mode'] == 'letsencrypt', page='ssl'))
                    if features.get('mail'):
                        checks.append(dict(label='First mailbox created', done=bool(c.execute("SELECT 1 FROM email_accounts WHERE domain=? AND destination IS NULL", (domain,)).fetchone()), page='email'))
                    if features.get('backups'):
                        checks.append(dict(label='First website backup completed', done=bool(c.execute('SELECT 1 FROM backups WHERE domain=?', (domain,)).fetchone()), page='backups'))
                    items.append(dict(domain=domain, steps=checks))
            return jsonify(panel_url=p.product_settings().get('public_url', ''), domains=items, mfa_enabled=p.security.enabled(session['username']), note='Configuration checklist. Run diagnostics and a restore test before putting clients into production.')

        @p.app.post('/api/mail/diagnostics')
        @p.require_auth
        @p.require_csrf
        def diagnose_mail():
            if not p._session_features().get('mail'):
                return jsonify(error='Mail is not included in your package.'), 403
            domain = str((request.get_json(silent=True) or {}).get('domain', '')).lower().strip('.')
            with p.db() as c:
                context = p._mail_domain_context(c, domain, session.get('system_username'))
            if not context:
                return jsonify(error='Mail domain not found.'), 404
            if p.security.limited('diagnostics:' + session['username'], 10, 300):
                return jsonify(error='Please wait before running diagnostics again.'), 429
            checks = mail_diagnostics(domain, p.product_settings().get('mail_hostname', ''))
            return jsonify(domain=domain, checks=checks, limitations=['DNS records alone do not prove deliverability.', 'Outbound port 25, SMTP delivery and certificate validation require the acceptance test.'])

        @p.app.get('/api/operations/alerts')
        @p.require_auth
        @p.require_admin
        def list_operational_alerts():
            with p.db() as c:
                rows = c.execute('SELECT * FROM operational_alerts ORDER BY resolved_at IS NULL DESC,last_seen DESC LIMIT 100').fetchall()
                stamp = c.execute("SELECT value FROM operations_state WHERE key='last_monitor_run'").fetchone()
            return jsonify(alerts=[dict(r) for r in rows], last_monitor_run=int(stamp[0]) if stamp else None)

        @p.app.post('/api/operations/check')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def run_operational_check():
            if p.security.limited('monitor:' + session['username'], 5, 60):
                return jsonify(error='Please wait before checking again.'), 429
            self.collect_alerts()
            return list_operational_alerts()

        @p.app.get('/api/operations/support-bundle')
        @p.require_auth
        @p.require_admin
        def support_bundle():
            # Allowlist only: never copy logs/config files and try to redact afterward.
            with p.db() as c:
                counts = {table: c.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0] for table in ('accounts', 'domains', 'email_accounts', 'backups')}
                failed = c.execute("SELECT COUNT(*) FROM backup_schedules WHERE last_status='failed'").fetchone()[0]
            version_path = Path(__file__).resolve().parent.parent / 'VERSION'
            data = dict(schema=1, version=version_path.read_text().strip() if version_path.is_file() else 'unknown',
                        python=platform.python_version(), architecture=platform.machine(),
                        counts=counts, failed_backup_schedules=failed,
                        disk_percent=round(p.psutil.disk_usage('/').percent), generated_at=p.now(),
                        excludes=['credentials', 'hostnames', 'IP addresses', 'account names', 'mail content', 'raw logs', 'configuration files'])
            response = jsonify(data)
            response.headers['Content-Disposition'] = 'attachment; filename="masspanel-support.json"'
            p.audit('support.bundle.download')
            return response
