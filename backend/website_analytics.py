"""Bounded access-log aggregation. Never persist raw IPs, queries or user agents."""
from collections import Counter
from datetime import datetime
import hashlib
import hmac
import json
import re
import time
from urllib.parse import urlsplit
import maxminddb
from flask import jsonify, request
from analytics_atlas import country_for, database_info
from maintenance import maintenance_lock

RETENTION = 7 * 86400
WINDOWS = {'1h':3600, '24h':86400, '7d':RETENTION}
LOG = re.compile(r'^(\S+) \S+ \S+ \[([^]]+)\] "((?:\\.|[^"\\])*)" (\d{3}) (\d+|-) "((?:\\.|[^"\\])*)" "((?:\\.|[^"\\])*)"')
BOT = re.compile(r'bot|crawl|spider|scanner|headless|curl|wget|python-requests', re.I)
ASSET = re.compile(r'\.(?:css|js|map|png|jpe?g|gif|webp|svg|ico|woff2?|ttf|mp[34]|pdf|zip|xml|txt)$', re.I)


def parse_line(line):
    if len(line) > 8192: return None
    match = LOG.match(line)
    if not match: return None
    address, timestamp, target, status, size, referrer, agent = match.groups()
    if agent.startswith('MassPanel-Health/'): return None
    try:
        stamp = int(datetime.strptime(timestamp, '%d/%b/%Y:%H:%M:%S %z').timestamp())
        method, path, protocol = target.split(' ', 2)
        if not path.startswith('/') or not protocol.startswith('HTTP/'): return None
        path = path.split('?',1)[0].split('#',1)[0][:180]
        if path == '/masspanel' or path.startswith('/masspanel/'): return None
        # Reduce cardinality and avoid common identifiers in persisted paths.
        path = re.sub(r'(?<=/)[^/]*(?:@|%40)[^/]*', ':private', path, flags=re.I)
        path = re.sub(r'(?<=/)(?:[0-9]+|[a-zA-Z0-9_%-]{24,})(?=/|$)', ':id', path)
        ref = urlsplit(referrer).hostname if referrer != '-' else None
        if ref and not re.fullmatch(r'[a-zA-Z0-9.-]{1,253}', ref): ref = None
        code, transferred = int(status), 0 if size == '-' else min(int(size), 2**50)
        if not 100 <= code <= 599: return None
        return dict(stamp=stamp, address=address, path=path, status=code//100, size=transferred,
                    referrer=(ref or 'Direct / unknown').lower(), bot=int(bool(BOT.search(agent))),
                    page=int(method=='GET' and 200<=code<300 and not ASSET.search(path) and not path.startswith('/api/')))
    except (ValueError, OverflowError):
        return None


class WebsiteAnalytics:
    def __init__(self, panel): self.p = panel

    def initialize(self, c):
        c.executescript('''
        CREATE TABLE IF NOT EXISTS website_log_state(domain TEXT PRIMARY KEY REFERENCES domains(domain) ON DELETE CASCADE,
          cursor TEXT NOT NULL DEFAULT '{}', checked_at INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'waiting',
          skipped INTEGER NOT NULL DEFAULT 0, limited INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS website_traffic(domain TEXT REFERENCES domains(domain) ON DELETE CASCADE,
          stamp INTEGER, country TEXT, status INTEGER, bot INTEGER, requests INTEGER, pages INTEGER, bytes INTEGER,
          PRIMARY KEY(domain,stamp,country,status,bot));
        CREATE TABLE IF NOT EXISTS website_dimensions(domain TEXT REFERENCES domains(domain) ON DELETE CASCADE,
          stamp INTEGER, country TEXT, kind TEXT, value TEXT, requests INTEGER, PRIMARY KEY(domain,stamp,country,kind,value));
        CREATE TABLE IF NOT EXISTS website_visitors(domain TEXT REFERENCES domains(domain) ON DELETE CASCADE,
          day INTEGER, visitor TEXT, country TEXT, last_seen INTEGER, PRIMARY KEY(domain,day,visitor));
        CREATE INDEX IF NOT EXISTS website_traffic_time ON website_traffic(stamp);
        CREATE INDEX IF NOT EXISTS website_dimensions_time ON website_dimensions(stamp);
        CREATE INDEX IF NOT EXISTS website_visitors_time ON website_visitors(last_seen);
        ''')

    def tick(self):
        p = self.p
        try:
            with maintenance_lock(p.BASE / 'website-analytics', blocking=False):
                with p.db() as c:
                    c.execute('INSERT OR IGNORE INTO website_log_state(domain) SELECT domain FROM domains')
                    sites = c.execute('SELECT * FROM website_log_state ORDER BY checked_at,domain LIMIT 100').fetchall()
                reader = None
                try:
                    try: reader = maxminddb.open_database(str(p.BASE/'geoip/country.mmdb'))
                    except (OSError, ValueError, maxminddb.InvalidDatabaseError): pass
                    for site in sites:
                        try:
                            result = p.helper({'operation':'website_analytics_read','domain':site['domain'],'cursor':json.loads(site['cursor'])})
                            self.ingest(site['domain'], result, reader)
                        except Exception:
                            with p.db() as c:
                                c.execute("UPDATE website_log_state SET status='unavailable',checked_at=? WHERE domain=?", (int(time.time()),site['domain']))
                    with p.db() as c:
                        cutoff = int(time.time()) - RETENTION
                        for table,field in (('website_traffic','stamp'),('website_dimensions','stamp'),('website_visitors','last_seen')):
                            c.execute(f'DELETE FROM {table} WHERE {field}<?', (cutoff,))
                finally:
                    if reader: reader.close()
        except BlockingIOError: pass

    def ingest(self, domain, result, reader):
        now = int(time.time()); skipped = 0
        totals, dimensions, visitors = {}, Counter(), {}
        for line in result['lines']:
            item = parse_line(line)
            if not item:
                skipped += 1; continue
            if not now-RETENTION <= item['stamp'] <= now+60: continue
            country = country_for(item['address'], reader)
            bucket, day = item['stamp']//300*300, item['stamp']//86400
            key = (bucket,country,item['status'],item['bot'])
            values = totals.setdefault(key,[0,0,0]); values[0]+=1;values[1]+=item['page'];values[2]+=item['size']
            for kind,value in (('path',item['path']),('referrer',item['referrer'])):
                dimensions[(bucket,country,kind,value)] += 1
            if not item['bot'] and country != 'LOCAL':
                digest = hmac.new(str(self.p.app.secret_key).encode(), f'{domain}|{day}|{item["address"]}'.encode(), hashlib.sha256).hexdigest()
                previous=visitors.get((day,digest));visitors[(day,digest)]=(country,max(item['stamp'],previous[1] if previous else 0))
        with self.p.db() as c:
            c.execute('BEGIN IMMEDIATE')
            for key,values in totals.items():
                c.execute('INSERT INTO website_traffic VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(domain,stamp,country,status,bot) DO UPDATE SET requests=requests+excluded.requests,pages=pages+excluded.pages,bytes=bytes+excluded.bytes', (domain,*key,*values))
            # Bound attacker-controlled path/referrer cardinality to 200 values per site/day/kind.
            known={}
            for (stamp,country,kind,value),count in dimensions.items():
                day=stamp//86400*86400
                if (day,kind) not in known:
                    known[(day,kind)]={r[0] for r in c.execute('SELECT DISTINCT value FROM website_dimensions WHERE domain=? AND stamp>=? AND stamp<? AND kind=?',(domain,day,day+86400,kind))}
                keys=known[(day,kind)]
                if value not in keys and len(keys)>=200: value='Other (cardinality limit)'
                keys.add(value)
                c.execute('INSERT INTO website_dimensions VALUES(?,?,?,?,?,?) ON CONFLICT(domain,stamp,country,kind,value) DO UPDATE SET requests=requests+excluded.requests',(domain,stamp,country,kind,value,count))
            limited = 0
            counts={}
            for (day,digest),(country,stamp) in visitors.items():
                if day not in counts: counts[day]=c.execute('SELECT COUNT(*) FROM website_visitors WHERE domain=? AND day=?',(domain,day)).fetchone()[0]
                exists=c.execute('SELECT 1 FROM website_visitors WHERE domain=? AND day=? AND visitor=?',(domain,day,digest)).fetchone()
                if not exists and counts[day]>=50000: limited=1;continue
                c.execute('INSERT INTO website_visitors VALUES(?,?,?,?,?) ON CONFLICT(domain,day,visitor) DO UPDATE SET last_seen=MAX(last_seen,excluded.last_seen)',(domain,day,digest,country,stamp))
                if not exists: counts[day]+=1
            c.execute('UPDATE website_log_state SET cursor=?,checked_at=?,status=?,skipped=skipped+?,limited=MAX(limited,?) WHERE domain=?',
                (json.dumps(result['cursor']),now,'catching_up' if result.get('more') else 'ready' if result.get('available') else 'waiting',skipped,limited,domain))

    def report(self, window, domain, country):
        cutoff=int(time.time())-WINDOWS[window]
        clauses=['stamp>=?']; args=[cutoff]
        if domain: clauses.append('domain=?');args.append(domain)
        where=' AND '.join(clauses)
        with self.p.db() as c:
            countries=[dict(r) for r in c.execute('SELECT country,SUM(requests) requests,SUM(bytes) bytes,SUM(CASE WHEN status>=4 THEN requests ELSE 0 END) errors FROM website_traffic WHERE '+where+' GROUP BY country ORDER BY requests DESC',args)]
            if country: where+=' AND country=?';args.append(country)
            total=dict(c.execute('SELECT COALESCE(SUM(requests),0) requests,COALESCE(SUM(pages),0) pages,COALESCE(SUM(bytes),0) bytes,COALESCE(SUM(CASE WHEN status=4 THEN requests ELSE 0 END),0) errors4,COALESCE(SUM(CASE WHEN status=5 THEN requests ELSE 0 END),0) errors5,COALESCE(SUM(CASE WHEN bot=1 THEN requests ELSE 0 END),0) bots FROM website_traffic WHERE '+where,args).fetchone())
            total['daily_visitors']=c.execute('SELECT COUNT(*) FROM website_visitors WHERE '+where.replace('stamp>=?','last_seen>=?'),args).fetchone()[0]
            bucket=300 if window!='7d' else 3600
            recorded=[dict(r) for r in c.execute('SELECT (stamp / ?) * ? stamp,SUM(requests) requests FROM website_traffic WHERE '+where+' GROUP BY 1 ORDER BY 1',[bucket,bucket,*args])]
            counts={r['stamp']:r['requests'] for r in recorded}
            timeline=[{'stamp':stamp,'requests':counts.get(stamp,0)} for stamp in range((cutoff//bucket+1)*bucket,int(time.time())//bucket*bucket+1,bucket)]
            dimensions={kind:[dict(r) for r in c.execute('SELECT value,SUM(requests) requests FROM website_dimensions WHERE '+where+' AND kind=? GROUP BY value ORDER BY requests DESC,value LIMIT 10',[*args,kind])] for kind in ('path','referrer')}
            sites=[dict(r) for r in c.execute('SELECT d.domain,s.checked_at,s.status,s.skipped,s.limited FROM domains d LEFT JOIN website_log_state s USING(domain) ORDER BY d.domain')]
        geo={'status':'missing'}
        try:
            with maxminddb.open_database(str(self.p.BASE/'geoip/country.mmdb')) as reader: geo=database_info(reader)
        except (OSError, ValueError, maxminddb.InvalidDatabaseError): pass
        return dict(geo=geo,totals=total,timeline=timeline,countries=countries,paths=dimensions['path'],referrers=dimensions['referrer'],sites=sites,bucket_seconds=bucket,
                    note='Nginx requests, not verified people. Page requests are estimated from successful GETs excluding common assets. Daily visitor estimates exclude recognizable bots and sum distinct daily IP hashes per site; NAT and proxies affect them. Seven-day retention; no raw IPs, query strings or user agents are stored in analytics. Existing access logs retain their own policy. Timeline gaps mean no recorded requests, not proof of no traffic. Collection starts with a bounded log tail; gaps may occur if rotation outpaces collection.')

    def register(self):
        p=self.p
        @p.app.get('/api/analytics/websites')
        @p.require_auth
        @p.require_admin
        def website_report():
            window=request.args.get('window','24h');domain=request.args.get('domain','');country=request.args.get('country','')
            if window not in WINDOWS or (country and not re.fullmatch('[A-Z]{2}|LOCAL',country)):
                return jsonify(error='Choose a valid range and country.'),400
            with p.db() as c:
                if domain and not c.execute('SELECT 1 FROM domains WHERE domain=?',(domain,)).fetchone():return jsonify(error='Website not found.'),404
            if p.security.limited('website-analytics',60,60):return jsonify(error='Wait a moment before refreshing.'),429
            return jsonify(self.report(window,domain,country))
