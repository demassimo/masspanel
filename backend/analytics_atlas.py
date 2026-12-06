"""Read-only event atlas: bounded existing logs, local country lookup, no IP export."""
from collections import Counter
from datetime import datetime, timezone
import ipaddress
import os
from pathlib import Path
import re
import tempfile
import time

import maxminddb
from flask import jsonify, request

WINDOWS = {'1h': 3600, '24h': 86400, '7d': 604800}
SOURCE_LIMIT = 2500
MAX_DATABASE = 32 * 1024 * 1024
UNKNOWN = 'ZZ'
LOCAL = 'LOCAL'
LOCAL_NETWORKS = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', 'fc00::/7'))


def stamp_text(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')


def country_for(address, reader):
    try:
        ip = ipaddress.ip_address(address)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if ip.is_multicast or ip.is_reserved or not ip.is_global:
            return LOCAL if ip.is_loopback or ip.is_link_local or any(ip.version == n.version and ip in n for n in LOCAL_NETWORKS) else UNKNOWN
        if not reader:
            return UNKNOWN
        record = reader.get(str(ip)) or {}
        code = (record.get('country') or {}).get('iso_code', '')
        # A registered country is not a source location; do not substitute it.
        return code if re.fullmatch('[A-Z]{2}', code) else UNKNOWN
    except (ValueError, TypeError, AttributeError, OSError, maxminddb.InvalidDatabaseError):
        return UNKNOWN


def result_for(source, action, outcome):
    if source == 'panel':
        return ('success', False) if outcome == 'success' else ('failed', True)
    if outcome == 'quarantined':
        return 'quarantined', True
    if action in {'reject', 'soft reject'}:
        return 'rejected', True
    if action in {'add header', 'rewrite subject', 'greylist'}:
        return 'flagged', True
    if action == 'no action':
        return 'no_action', False
    return 'other', False


def database_info(reader):
    metadata = reader.metadata()
    if (not isinstance(metadata.database_type, str)
            or not any(kind in metadata.database_type.lower() for kind in ('country', 'city'))
            or type(metadata.build_epoch) is not int
            or not 0 < metadata.build_epoch <= time.time() + 86400):
        raise ValueError('Choose a country or city MMDB database.')
    return {'status': 'ready', 'type': metadata.database_type[:80], 'built_at': metadata.build_epoch,
            'stale': time.time() - metadata.build_epoch > 90 * 86400}


class Atlas:
    def __init__(self, panel):
        self.p = panel
        self.path = Path(panel.BASE) / 'geoip' / 'country.mmdb'

    def report(self, window):
        end = int(time.time())
        start = end - WINDOWS[window]
        bucket = WINDOWS[window] // 48
        # Read within one snapshot; ordering and source caps are deterministic.
        with self.p.db() as c:
            c.execute('BEGIN')
            panel = c.execute('SELECT created_at,action,outcome,remote_addr FROM audit '
                              'WHERE created_at>=? AND created_at<=? ORDER BY created_at DESC,id DESC LIMIT ?',
                              (stamp_text(start), stamp_text(end), SOURCE_LIMIT + 1)).fetchall()
            mail = c.execute('SELECT created_at,action,status,source_ip FROM mail_security_events '
                             'WHERE created_at>=? AND created_at<=? ORDER BY created_at DESC,id DESC LIMIT ?',
                             (stamp_text(start), stamp_text(end), SOURCE_LIMIT + 1)).fetchall()
        reader = None
        geo = {'status': 'missing', 'stale': False}
        try:
            reader = maxminddb.open_database(str(self.path))
            geo = database_info(reader)
        except (OSError, ValueError, maxminddb.InvalidDatabaseError):
            if reader:
                reader.close()
                reader = None
            geo['status'] = 'invalid' if self.path.exists() else 'missing'
        groups = Counter()
        addresses = {}
        skipped = 0
        try:
            for source, rows in (('panel', panel), ('mail', mail)):
                for row in rows[:SOURCE_LIMIT]:
                    try:
                        stamp = int(datetime.strptime(row[0], '%Y-%m-%d %H:%M:%S UTC').replace(tzinfo=timezone.utc).timestamp())
                    except (ValueError, TypeError):
                        skipped += 1
                        continue
                    if not start <= stamp <= end:
                        skipped += 1
                        continue
                    address = row[3] or ''
                    if address not in addresses:
                        addresses[address] = country_for(address, reader)
                    # These action identifiers are controlled by the application,
                    # never export actors, targets, IPs, subjects or recipients.
                    action = str(row[1])[:80]
                    outcome, attention = result_for(source, action, row[2])
                    slot = min(47, (stamp - start) // bucket)
                    groups[(slot, addresses[address], source, action, outcome, attention)] += 1
        finally:
            if reader:
                reader.close()
        return dict(start=start, end=end, bucket_seconds=bucket, geo=geo, window=window,
                    source_limit=SOURCE_LIMIT, truncated={'panel': len(panel) > SOURCE_LIMIT, 'mail': len(mail) > SOURCE_LIMIT},
                    skipped=skipped, events=[dict(slot=k[0], country=k[1], source=k[2], action=k[3], outcome=k[4],
                                                 attention=k[5], count=v) for k, v in sorted(groups.items())],
                    scope='Existing panel audit and mail-filter events only. Not website visits, all network traffic, or all SSH/firewall logs.')

    def register(self):
        p = self.p

        @p.app.get('/api/analytics/atlas')
        @p.require_auth
        @p.require_admin
        def atlas_report():
            window = request.args.get('window', '24h')
            if window not in WINDOWS:
                return jsonify(error='Choose 1h, 24h or 7d.'), 400
            if p.security.limited('atlas-read', 60, 60):
                return jsonify(error='Too many atlas refreshes. Try again in one minute.'), 429
            return jsonify(self.report(window))

        @p.app.post('/api/analytics/geoip')
        @p.require_auth
        @p.require_admin
        @p.require_csrf
        def upload_geoip():
            if p.security.limited('geoip-upload', 3, 60):
                return jsonify(error='Wait one minute before uploading again.'), 429
            upload = request.files.get('database')
            if not upload:
                return jsonify(error='Choose an uncompressed country or city .mmdb database.'), 400
            self.path.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as handle:
                    temporary = Path(handle.name)
                    size = 0
                    while chunk := upload.stream.read(65536):
                        size += len(chunk)
                        if size > MAX_DATABASE:
                            return jsonify(error='Database must be 32 MiB or smaller.'), 413
                        handle.write(chunk)
                    handle.flush()
                    os.fsync(handle.fileno())
                with maxminddb.open_database(str(temporary)) as reader:
                    info = database_info(reader)
                    # Decode representative records before replacing a working DB.
                    for address in ('1.1.1.1', '8.8.8.8', '2001:4860:4860::8888'):
                        reader.get(address)
                temporary.chmod(0o640)
                from maintenance import maintenance_lock
                with maintenance_lock(p.BASE, blocking=False), p.db() as c:
                    os.replace(temporary, self.path)
                    c.execute("UPDATE maintenance_jobs SET enabled=0,detail='Manual database installed; automatic replacement paused.' WHERE name='geoip'")
            except (ValueError, OSError, maxminddb.InvalidDatabaseError):
                return jsonify(error='Database could not be validated or saved. The previous database is unchanged.'), 400
            finally:
                if temporary:
                    temporary.unlink(missing_ok=True)
            p.audit('analytics.geoip.updated')
            return jsonify(geo=info)
