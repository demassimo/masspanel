"""Automatic health history and isolated restore tests, driven by the operations worker."""
import json
from pathlib import Path
import subprocess
import sys
import time
from flask import jsonify,request,session
from maintenance import maintenance_lock

INTERVAL=300
RETENTION=30*86400

def probe(kind,domain,scheme='http'):
    script=Path(__file__).with_name('health_probes.py')
    result=subprocess.run([sys.executable,str(script),kind,domain,scheme],capture_output=True,text=True,timeout=35,check=True)
    return json.loads(result.stdout)

class HostingHealth:
    def __init__(self,panel):self.p=panel

    def initialize(self,c):
        c.executescript('''
        CREATE TABLE IF NOT EXISTS health_targets(domain TEXT PRIMARY KEY REFERENCES domains(domain) ON DELETE CASCADE,
          enabled INTEGER NOT NULL DEFAULT 1,next_check INTEGER NOT NULL DEFAULT 0,failures INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS health_samples(id INTEGER PRIMARY KEY,domain TEXT NOT NULL REFERENCES domains(domain) ON DELETE CASCADE,
          stamp INTEGER NOT NULL,state TEXT NOT NULL,code INTEGER,latency_ms INTEGER,cert_days INTEGER,detail TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS health_samples_domain_time ON health_samples(domain,stamp);
        CREATE TABLE IF NOT EXISTS health_incidents(id INTEGER PRIMARY KEY,domain TEXT NOT NULL REFERENCES domains(domain) ON DELETE CASCADE,
          opened_at INTEGER NOT NULL,resolved_at INTEGER,detail TEXT NOT NULL);
        CREATE UNIQUE INDEX IF NOT EXISTS health_one_incident ON health_incidents(domain) WHERE resolved_at IS NULL;
        CREATE TABLE IF NOT EXISTS health_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        INSERT OR IGNORE INTO health_settings VALUES('automatic_drills','1');
        CREATE TABLE IF NOT EXISTS backup_drills(backup_id INTEGER PRIMARY KEY REFERENCES backups(id) ON DELETE CASCADE,
          status TEXT NOT NULL DEFAULT 'queued',requested_at INTEGER NOT NULL,checked_at INTEGER,detail TEXT NOT NULL DEFAULT '',
          sha256 TEXT,files INTEGER,bytes INTEGER);
        ''')

    def record(self,domain,result):
        stamp=int(time.time());p=self.p
        with p.db() as c:
            row=c.execute('SELECT failures FROM health_targets WHERE domain=?',(domain,)).fetchone()
            if not row:return
            failures=0 if result['state']=='up' else row['failures']+1
            c.execute('INSERT INTO health_samples(domain,stamp,state,code,latency_ms,cert_days,detail) VALUES(?,?,?,?,?,?,?)',
                (domain,stamp,result['state'],result['code'],result['latency_ms'],result['cert_days'],result['detail']))
            c.execute('UPDATE health_targets SET failures=?,next_check=? WHERE domain=?',(failures,stamp+INTERVAL,domain))
            if failures>=3:
                c.execute('INSERT OR IGNORE INTO health_incidents(domain,opened_at,detail) VALUES(?,?,?)',(domain,stamp,result['detail']))
            elif failures==0:c.execute('UPDATE health_incidents SET resolved_at=? WHERE domain=? AND resolved_at IS NULL',(stamp,domain))

    def tick(self):
        p=self.p;stamp=int(time.time())
        try:
            with maintenance_lock(p.BASE/'hosting-health',blocking=False):
                with p.db() as c:
                    c.execute('INSERT OR IGNORE INTO health_targets(domain) SELECT domain FROM domains')
                    sites=c.execute('SELECT t.*,d.ssl_mode FROM health_targets t JOIN domains d USING(domain) WHERE t.enabled=1 AND d.suspended=0 AND t.next_check<=? ORDER BY t.next_check,t.domain LIMIT 6',(stamp,)).fetchall()
                for site in sites:
                    try:result=probe('website',site['domain'],'https' if site['ssl_mode']!='disabled' else 'http')
                    except Exception:result=dict(state='down',code=None,latency_ms=None,cert_days=None,detail='Probe could not complete within its time limit.')
                    self.record(site['domain'],result)
                with p.db() as c:
                    c.execute('DELETE FROM health_samples WHERE stamp<?',(stamp-RETENTION,))
                    c.execute('DELETE FROM health_incidents WHERE resolved_at IS NOT NULL AND resolved_at<?',(stamp-RETENTION,))
                    mail=c.execute("SELECT value FROM health_settings WHERE key='mail_service'").fetchone()
                if not mail or json.loads(mail[0])['checked_at']<stamp-3600:
                    try:checks=probe('mail',p.product_settings().get('mail_hostname',''))
                    except Exception:checks=[dict(name='Mail services',status='warning',detail='Local mail checks could not complete in time.')]
                    if not isinstance(checks,list):checks=[dict(name='Mail services',status='warning',detail='Local mail checks unavailable.')]
                    with p.db() as c:c.execute("INSERT OR REPLACE INTO health_settings VALUES('mail_service',?)",(json.dumps(dict(checked_at=stamp,checks=checks)),))
                self.drill_tick()
                return True
        except BlockingIOError:return False

    def drill_tick(self):
        p=self.p;stamp=int(time.time())
        with p.db() as c:
            c.execute("UPDATE backup_drills SET status='failed',detail='Previous test was interrupted; queue it again.',checked_at=? WHERE status='running' AND requested_at<?",(stamp,stamp-600))
            automatic=c.execute("SELECT value FROM health_settings WHERE key='automatic_drills'").fetchone()[0]=='1'
            if automatic:
                # Latest available copy per site. One test per tick, oldest queued first.
                c.execute("INSERT OR IGNORE INTO backup_drills(backup_id,requested_at) SELECT MAX(b.id),? FROM backups b JOIN domains d ON d.domain=b.domain GROUP BY b.domain",(stamp,))
            row=c.execute("SELECT v.backup_id,b.filename FROM backup_drills v JOIN backups b ON b.id=v.backup_id WHERE v.status='queued' ORDER BY v.requested_at,v.backup_id LIMIT 1").fetchone()
            if not row:return
            c.execute("UPDATE backup_drills SET status='running',requested_at=? WHERE backup_id=?",(stamp,row['backup_id']))
        try:
            result=subprocess.run([sys.executable,str(Path(__file__).with_name('backup_drill.py')),row['filename'],str(p.BACKUP_DIR),str(p.BASE/'restore-tests')],capture_output=True,text=True,timeout=100,check=True)
            report=json.loads(result.stdout)
            if report.get('status') not in ('passed','failed','limited'):raise ValueError('invalid result')
        except Exception:report=dict(status='failed',detail='Restore test failed or exceeded its time limit. Live website files were not changed.')
        # A timed-out subprocess may leave a private staging directory. Clean only our own prefix.
        import shutil
        scratch=p.BASE/'restore-tests'
        if scratch.is_dir():
            for child in scratch.glob('restore-*'):
                if child.is_dir() and not child.is_symlink():shutil.rmtree(child)
        with p.db() as c:
            c.execute('UPDATE backup_drills SET status=?,checked_at=?,detail=?,sha256=?,files=?,bytes=? WHERE backup_id=?',
                (report['status'],int(time.time()),report['detail'],report.get('sha256'),report.get('files'),report.get('bytes'),row['backup_id']))

    def alerts(self,c):
        active={};stamp=int(time.time())
        for r in c.execute('SELECT i.domain FROM health_incidents i JOIN health_targets t USING(domain) JOIN domains d USING(domain) WHERE i.resolved_at IS NULL AND t.enabled=1 AND d.suspended=0'):
            active['website:'+r['domain']]=('critical','Website availability checks failed repeatedly for '+r['domain'])
        for r in c.execute('SELECT s.domain,s.cert_days,s.stamp FROM health_samples s JOIN health_targets t USING(domain) JOIN domains d USING(domain) WHERE t.enabled=1 AND d.suspended=0 AND s.id=(SELECT MAX(h.id) FROM health_samples h WHERE h.domain=s.domain)'):
            if r['cert_days'] is not None and r['cert_days']<=14:active['web-certificate:'+r['domain']]=('warning','Website certificate expires soon: '+r['domain'])
            if r['stamp']<stamp-1800:active['web-monitor:'+r['domain']]=('warning','Website checks are overdue: '+r['domain'])
        for r in c.execute("SELECT b.domain FROM backup_drills v JOIN backups b ON b.id=v.backup_id JOIN domains d ON d.domain=b.domain WHERE v.status IN ('failed','limited') AND b.id=(SELECT MAX(id) FROM backups WHERE domain=b.domain)"):
            active['restore-test:'+r['domain']]=('warning','Latest backup restore test needs attention: '+r['domain'])
        row=c.execute("SELECT value FROM health_settings WHERE key='mail_service'").fetchone()
        if row:
            data=json.loads(row[0])
            if any(check['status']!='pass' for check in data['checks']):active['mail-health']=('warning','Mail greeting or TLS checks need attention. Review Hosting health.')
        return active

    def status(self):
        stamp=int(time.time());p=self.p
        with p.db() as c:
            sites=[]
            for r in c.execute('SELECT d.domain,d.suspended,COALESCE(t.enabled,1) enabled,t.next_check FROM domains d LEFT JOIN health_targets t USING(domain) ORDER BY d.domain'):
                domain=r['domain'];last=c.execute('SELECT * FROM health_samples WHERE domain=? ORDER BY id DESC LIMIT 1',(domain,)).fetchone()
                counts=c.execute("SELECT COUNT(*) samples,SUM(state='up') up,AVG(latency_ms) latency FROM health_samples WHERE domain=? AND stamp>=?",(domain,stamp-86400)).fetchone()
                history=[dict(x) for x in c.execute('SELECT stamp,state,latency_ms FROM health_samples WHERE domain=? ORDER BY id DESC LIMIT 36',(domain,))][::-1]
                sites.append(dict(dict(r),last=dict(last) if last else None,samples=counts['samples'],availability=round(100*(counts['up'] or 0)/counts['samples'],2) if counts['samples'] else None,average_ms=round(counts['latency']) if counts['latency'] is not None else None,history=history))
            drills=[dict(r) for r in c.execute('SELECT b.id,b.domain,b.created_at,v.status,v.checked_at,v.detail,v.files,v.bytes,v.sha256 FROM backups b JOIN domains d ON d.domain=b.domain LEFT JOIN backup_drills v ON v.backup_id=b.id WHERE b.id=(SELECT MAX(id) FROM backups WHERE domain=b.domain) ORDER BY b.domain')]
            incidents=[dict(r) for r in c.execute('SELECT * FROM health_incidents ORDER BY id DESC LIMIT 50')]
            mail=c.execute("SELECT value FROM health_settings WHERE key='mail_service'").fetchone()
            auto=c.execute("SELECT value FROM health_settings WHERE key='automatic_drills'").fetchone()[0]=='1'
        return dict(sites=sites,incidents=incidents,drills=drills,automatic_drills=auto,mail=json.loads(mail[0]) if mail else None,interval_seconds=INTERVAL,retention_days=30,
            note='Checks run from this server, approximately every five minutes (six due sites per worker tick). Availability is the percentage of recorded successful samples in 24 hours, not continuous or worldwide uptime. Paused periods and missing samples are excluded; suspended sites are skipped. HTTP 2xx/3xx counts as reachable, and external redirect destinations are not checked. Only one resolved address is sampled. No response bodies are stored.')

    def register(self):
        p=self.p
        @p.app.get('/api/hosting-health')
        @p.require_auth
        @p.require_admin
        def health_status():return jsonify(self.status())

        @p.app.post('/api/hosting-health/control')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def control():
            data=request.get_json(silent=True) or {};action=data.get('action');domain=data.get('domain')
            if action not in ('check','pause','resume','drills_on','drills_off'):return jsonify(error='Unknown health action.'),400
            if p.security.limited('health-control:'+session['username'],20,300):return jsonify(error='Wait before changing health checks again.'),429
            with p.db() as c:
                if action.startswith('drills_'):
                    c.execute("UPDATE health_settings SET value=? WHERE key='automatic_drills'",('1' if action=='drills_on' else '0',))
                else:
                    if not c.execute('SELECT 1 FROM domains WHERE domain=?',(domain,)).fetchone():return jsonify(error='Website not found.'),404
                    c.execute('INSERT OR IGNORE INTO health_targets(domain) VALUES(?)',(domain,))
                    if action=='check':c.execute('UPDATE health_targets SET next_check=0 WHERE domain=? AND enabled=1',(domain,))
                    else:c.execute('UPDATE health_targets SET enabled=?,next_check=0,failures=0 WHERE domain=?',(int(action=='resume'),domain))
            p.audit('health.'+action,domain)
            return jsonify(self.status())

        @p.app.post('/api/backups/<int:backup_id>/verify')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def verify(backup_id):
            if p.security.limited('restore-test:'+session['username'],10,3600):return jsonify(error='Wait before queuing another restore test.'),429
            with p.db() as c:
                if not c.execute('SELECT 1 FROM backups b JOIN domains d ON d.domain=b.domain WHERE b.id=?',(backup_id,)).fetchone():return jsonify(error='Backup not found.'),404
                if c.execute("SELECT 1 FROM backup_drills WHERE backup_id=? AND status='running'",(backup_id,)).fetchone():return jsonify(error='This test is already running.'),409
                c.execute("INSERT INTO backup_drills(backup_id,requested_at) VALUES(?,?) ON CONFLICT(backup_id) DO UPDATE SET status='queued',requested_at=excluded.requested_at,checked_at=NULL,sha256=NULL,files=NULL,bytes=NULL,detail='Queued for an isolated restore test.'",(backup_id,int(time.time())))
            p.audit('backup.verify.queue',str(backup_id))
            return jsonify(ok=True,status='queued'),202
