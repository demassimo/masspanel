"""Private, bounded host telemetry. Never collects visitor or customer content."""
import json
import time
from pathlib import Path
from flask import jsonify, request
from analytics_atlas import Atlas

RETENTION = 7 * 86400
FIELDS = ('cpu_percent', 'memory_percent', 'swap_percent', 'disk_percent', 'load1', 'rx_bytes_sec', 'tx_bytes_sec')


def sample(psutil):
    cpu = psutil.cpu_times()._asdict()
    # guest time is already included in user/nice on Linux.
    total = sum(v for k, v in cpu.items() if k not in {'guest', 'guest_nice'})
    net = psutil.net_io_counters(pernic=True)
    return dict(stamp=int(time.time()), boot=int(psutil.boot_time()), cpu_total=total,
                cpu_idle=cpu.get('idle', 0) + cpu.get('iowait', 0),
                rx=sum(v.bytes_recv for k, v in net.items() if k != 'lo'),
                tx=sum(v.bytes_sent for k, v in net.items() if k != 'lo'),
                memory_percent=psutil.virtual_memory().percent, swap_percent=psutil.swap_memory().percent,
                disk_percent=psutil.disk_usage('/').percent, load1=psutil.getloadavg()[0])


def rates(current, previous):
    result = dict(current, cpu_percent=None, rx_bytes_sec=None, tx_bytes_sec=None)
    if not previous or current['boot'] != previous['boot']:
        return result
    seconds = current['stamp'] - previous['stamp']
    if not 0 < seconds <= 300:
        return result
    total = current['cpu_total'] - previous['cpu_total']
    idle = current['cpu_idle'] - previous['cpu_idle']
    if total > 0 and 0 <= idle <= total:
        result['cpu_percent'] = round(100 * (1 - idle / total), 2)
    for direction in ('rx', 'tx'):
        delta = current[direction] - previous[direction]
        if delta >= 0:
            result[direction + '_bytes_sec'] = round(delta / seconds, 2)
    return result


class Analytics:
    def __init__(self, panel):
        self.p = panel
        self.atlas = Atlas(panel)

    def initialize(self, c):
        c.execute('CREATE INDEX IF NOT EXISTS audit_created_at_idx ON audit(created_at DESC)')
        c.execute('CREATE TABLE IF NOT EXISTS host_samples(stamp INTEGER PRIMARY KEY, ' +
                  ','.join(field + ' REAL' for field in FIELDS) + ')')

    def collect(self):
        current = sample(self.p.psutil)
        with self.p.db() as c:
            # Serialize baseline and sample writes across manual/worker ticks.
            c.execute('BEGIN IMMEDIATE')
            row = c.execute("SELECT value FROM operations_state WHERE key='analytics_baseline'").fetchone()
            previous = json.loads(row[0]) if row else None
            if previous and 0 <= current['stamp'] - previous['stamp'] < 60:
                return
            result = rates(current, previous)
            c.execute('INSERT OR REPLACE INTO host_samples VALUES(' + ','.join('?' for _ in range(len(FIELDS)+1)) + ')',
                      (current['stamp'] // 60 * 60, *(result[f] for f in FIELDS)))
            c.execute('DELETE FROM host_samples WHERE stamp <= ?', (current['stamp'] - RETENTION,))
            c.execute("INSERT OR REPLACE INTO operations_state VALUES('analytics_baseline',?)", (json.dumps(current),))

    def collect_crypto(self):
        report = self.p.helper({'operation': 'crypto_readiness'})
        with self.p.db() as c:
            c.execute("INSERT OR REPLACE INTO operations_state VALUES('crypto_readiness',?)", (json.dumps(report),))
        return report

    def tick(self):
        self.collect()
        with self.p.db() as c:
            row = c.execute("SELECT value FROM operations_state WHERE key='crypto_readiness'").fetchone()
        if not row or int(time.time()) - json.loads(row[0]).get('checked_at', 0) >= 3600:
            self.collect_crypto()

    def register(self):
        self.atlas.register()
        p = self.p
        @p.app.get('/api/analytics')
        @p.require_auth
        @p.require_admin
        def get_analytics():
            window = request.args.get('window', '24h')
            if window not in {'1h', '24h', '7d'}:
                return jsonify(error='Choose 1h, 24h or 7d.'), 400
            duration, bucket = {'1h': (3600, 60), '24h': (86400, 300), '7d': (RETENTION, 1800)}[window]
            cutoff = int(time.time()) - duration
            with p.db() as c:
                rows = c.execute('SELECT (stamp / ?) * ? AS stamp, COUNT(*) AS samples,' +
                                 ','.join('AVG('+f+') AS '+f for f in FIELDS) +
                                 ' FROM host_samples WHERE stamp >= ? GROUP BY 1 ORDER BY 1', (bucket, bucket, cutoff)).fetchall()
                latest = c.execute('SELECT * FROM host_samples ORDER BY stamp DESC LIMIT 1').fetchone()
                peak = c.execute('SELECT MAX(cpu_percent), MAX(memory_percent), COUNT(*) FROM host_samples WHERE stamp >= ?', (cutoff,)).fetchone()
                crypto = c.execute("SELECT value FROM operations_state WHERE key='crypto_readiness'").fetchone()
                counts = {table: c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for table in ('accounts', 'domains', 'email_accounts', 'backups')}
            return jsonify(window=window, bucket_seconds=bucket, retention_days=7, points=[dict(r) for r in rows],
                           latest=dict(latest) if latest else None, stale=not latest or time.time()-latest['stamp'] > 180,
                           peak_cpu=peak[0], peak_memory=peak[1], sample_count=peak[2], counts=counts,
                           crypto=json.loads(crypto[0]) if crypto else None)

        @p.app.post('/api/analytics/crypto-check')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def check_crypto():
            if p.security.limited('crypto-check', 1, 60):
                return jsonify(error='Wait one minute before checking again.'), 429
            return jsonify(self.collect_crypto())
