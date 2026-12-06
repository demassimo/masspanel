"""Bounded background discovery of existing sites, without provisioning them again."""
import time


class WordPressDiscovery:
    def __init__(self, panel):
        self.p = panel

    def initialize(self, c):
        c.execute('''CREATE TABLE IF NOT EXISTS wordpress_discovery(
          domain TEXT PRIMARY KEY REFERENCES domains(domain) ON DELETE CASCADE,
          checked_at INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'pending',
          detail TEXT NOT NULL DEFAULT '')''')
        columns = {row[1] for row in c.execute('PRAGMA table_info(app_installations)')}
        for name, declaration in (('source', "TEXT NOT NULL DEFAULT 'installed'"),
                                  ('management_error', "TEXT NOT NULL DEFAULT ''")):
            if name not in columns:
                c.execute(f'ALTER TABLE app_installations ADD COLUMN {name} {declaration}')

    def status(self, owner=None):
        with self.p.db() as c:
            rows = c.execute('''SELECT d.domain, COALESCE(w.state,'pending') AS state, w.checked_at,w.detail
              FROM domains d LEFT JOIN wordpress_discovery w ON d.domain=w.domain
              WHERE d.suspended=0 AND (? IS NULL OR d.owner=?) ORDER BY d.domain''', (owner, owner)).fetchall()
            job = c.execute("SELECT enabled,status FROM maintenance_jobs WHERE name='wordpress_discovery'").fetchone()
        return {'enabled': bool(job and job['enabled']), 'pending': sum(r['state'] == 'pending' for r in rows),
                'checked': sum(bool(r['checked_at']) for r in rows), 'total': len(rows),
                'issues': [dict(r) for r in rows if r['state'] == 'error']}

    def queue(self, owner=None):
        with self.p.db() as c:
            job = c.execute("SELECT enabled FROM maintenance_jobs WHERE name='wordpress_discovery'").fetchone()
            if not job or not job['enabled']:
                return False
            c.execute('''INSERT INTO wordpress_discovery(domain,checked_at,state)
              SELECT domain,0,'pending' FROM domains WHERE suspended=0 AND (? IS NULL OR owner=?)
              ON CONFLICT(domain) DO UPDATE SET checked_at=0,state='pending' ''', (owner, owner))
            c.execute("UPDATE maintenance_jobs SET next_run=0 WHERE name='wordpress_discovery'")
        return True

    def scan(self):
        p = self.p
        with p.db() as c:
            rows = c.execute('''SELECT d.* FROM domains d LEFT JOIN wordpress_discovery w ON w.domain=d.domain
              WHERE d.suspended=0 AND COALESCE(w.checked_at,0) < ?
              ORDER BY COALESCE(w.checked_at,0),d.domain LIMIT 10''', (int(time.time()) - 600,)).fetchall()
        detected = 0
        for domain in rows:
            with p.db() as c:
                existing = c.execute('SELECT * FROM app_installations WHERE domain=?', (domain['domain'],)).fetchone()
            # Never race a new installation or reinterpret a different managed application.
            if existing and (existing['source'] != 'detected' or existing['status'] == 'installing'):
                result = {'found': False, 'detail': 'Application already managed by MassPanel.'}
                state = 'managed'
            else:
                try:
                    result = p.helper({'operation': 'wordpress_inspect', 'owner': domain['owner'],
                                       'domain': domain['domain'], 'webroot': domain['webroot']})
                    if 'found' not in result:
                        raise ValueError('Invalid inspection response')
                    state = 'detected' if result.get('ready') else 'error' if result.get('found') else 'empty'
                except Exception:
                    result = {'detail': 'Website inspection failed. Check webroot ownership and server tools, then scan again.'}
                    state = 'error'
            with p.db() as c:
                # Recheck registration after the potentially slow owner-side probe.
                current = c.execute('SELECT owner,webroot,suspended FROM domains WHERE domain=?', (domain['domain'],)).fetchone()
                if not current or current['suspended'] or current['owner'] != domain['owner'] or current['webroot'] != domain['webroot']:
                    continue
                detail = str(result.get('detail', ''))[:500]
                c.execute('''INSERT INTO wordpress_discovery(domain,checked_at,state,detail) VALUES(?,?,?,?)
                  ON CONFLICT(domain) DO UPDATE SET checked_at=excluded.checked_at,state=excluded.state,detail=excluded.detail''',
                          (domain['domain'], int(time.time()), state, detail))
                stamp = p.now()
                if result.get('found'):
                    ready = bool(result.get('ready'))
                    if ready and (result.get('home_host') != domain['domain'] or result.get('site_host') != domain['domain']):
                        ready = False
                        detail = 'WordPress uses a different canonical domain. Correct its website URLs before using these tools.'
                    status = 'active' if ready else 'needs_attention'
                    c.execute('''INSERT OR IGNORE INTO app_installations(domain,owner,app_type,application_slug,
                      version,admin_user,db_name,db_user,maintenance,status,installed_at,updated_at,installed_by,source)
                      VALUES(?,?,'wordpress','wordpress','','','','',0,?,?,?,'discovery','detected')''',
                              (domain['domain'], domain['owner'], status, stamp, stamp))
                    c.execute('''UPDATE app_installations SET version=?,admin_user=?,db_name=?,db_user=?,maintenance=?,
                      status=?,management_error=?,updated_at=? WHERE domain=? AND owner=? AND source='detected' AND status!='installing' ''',
                              (result.get('version', 'unknown'), result.get('admin_user', ''), result.get('db_name', ''),
                               result.get('db_user', ''), int(bool(result.get('maintenance'))), status, '' if ready else detail,
                               stamp, domain['domain'], domain['owner']))
                    detected += 1
                elif existing and existing['source'] == 'detected':
                    c.execute("UPDATE app_installations SET status='needs_attention',management_error=?,updated_at=? WHERE id=? AND source='detected'",
                              (detail or 'WordPress installation is unavailable.', stamp, existing['id']))
        return f'Checked {len(rows)} websites; found {detected} existing WordPress installations. No installation or password changes.'
