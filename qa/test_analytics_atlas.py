import io
import json
import shutil
import time
import unittest
from unittest.mock import MagicMock, patch
import test_backend
from analytics_atlas import country_for, result_for, stamp_text, SOURCE_LIMIT

panel = test_backend.panel


class AtlasTests(unittest.TestCase):
    tearDown = test_backend.BackendFeatureTests.tearDown
    login_as = test_backend.BackendFeatureTests.login_as

    def setUp(self):
        test_backend.BackendFeatureTests.setUp(self)
        self.path = panel.analytics.atlas.path
        shutil.rmtree(self.path.parent, ignore_errors=True)
        with panel.db() as c:
            c.execute('DELETE FROM mail_security_events')
        self.login_as('admin', 'admin')

    def seed(self, count=1, address='8.8.8.8', stamp=None):
        with panel.db() as c:
            c.executemany('INSERT INTO audit(created_at,actor,action,target,outcome,remote_addr) VALUES(?,?,?,?,?,?)',
                          [(stamp or panel.now(), 'secret-user', 'login', 'secret-target', 'failed', address)] * count)

    def fake_reader(self):
        reader = MagicMock()
        reader.metadata.return_value.database_type = 'GeoIP2-Country'
        reader.metadata.return_value.build_epoch = int(time.time())
        reader.get.return_value = {'country': {'iso_code': 'ZA'}}
        reader.__enter__.return_value = reader
        return reader

    def test_geography_is_local_and_non_public_is_never_guessed(self):
        reader = self.fake_reader()
        for address in ('127.0.0.1', '10.2.3.4', '192.168.1.5', '172.16.0.1', '::1', 'fc01::1', '::ffff:192.168.1.5'):
            self.assertEqual(country_for(address, reader), 'LOCAL')
        for address in ('garbage', '', None, '192.0.2.1', '198.51.100.1', '203.0.113.1', '224.0.0.1', '2001:db8::1'):
            self.assertEqual(country_for(address, reader), 'ZZ')
        reader.get.assert_not_called()
        self.assertEqual(country_for('8.8.8.8', reader), 'ZA')
        self.assertEqual(country_for('::ffff:8.8.8.8', reader), 'ZA')
        reader.get.return_value = {'registered_country': {'iso_code': 'GB'}}
        self.assertEqual(country_for('8.8.8.8', reader), 'ZZ')
        reader.get.return_value = 'bad record'
        self.assertEqual(country_for('8.8.8.8', reader), 'ZZ')

    def test_access_control_and_csrf(self):
        with self.client.session_transaction() as s: s.clear()
        self.assertEqual(self.client.get('/api/analytics/atlas').status_code, 401)
        self.assertEqual(self.client.post('/api/analytics/geoip').status_code, 401)
        self.login_as('alice', 'client', 'alice')
        self.assertEqual(self.client.get('/api/analytics/atlas').status_code, 403)
        self.assertEqual(self.client.post('/api/analytics/geoip', headers={'X-CSRF-Token':'token'}).status_code, 403)
        self.login_as('admin', 'admin')
        self.assertEqual(self.client.post('/api/analytics/geoip').status_code, 403)
        self.assertEqual(self.client.get('/api/analytics/atlas?window=forever').status_code, 400)

    def test_aggregate_contains_no_private_log_details(self):
        self.seed(3)
        with panel.db() as c:
            c.execute("INSERT INTO mail_security_events(id,message_key,sender,recipients_json,subject,source_ip,action,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)", ('m1','message-secret','private@sender.test','[\"private@recipient.test\"]','private-subject','8.8.8.8','reject','tracked',panel.now()))
        with patch('analytics_atlas.maxminddb.open_database', return_value=self.fake_reader()):
            response = self.client.get('/api/analytics/atlas')
        data = response.get_json()
        self.assertEqual(sum(e['count'] for e in data['events']), 4)
        self.assertTrue(all(e['country']=='ZA' and e['attention'] for e in data['events']))
        self.assertEqual({e['outcome'] for e in data['events']}, {'failed','rejected'})
        for secret in ('8.8.8.8', 'secret-user', 'secret-target', 'private-subject', 'sender.test', 'recipient.test', 'message-secret'):
            self.assertNotIn(secret, response.get_data(as_text=True))
        self.assertEqual(response.headers['Cache-Control'],'no-store')

    def test_missing_invalid_and_stale_database_are_explicit(self):
        self.seed()
        data = self.client.get('/api/analytics/atlas').get_json()
        self.assertEqual(data['geo']['status'],'missing')
        self.assertEqual(data['events'][0]['country'],'ZZ')
        self.path.parent.mkdir(parents=True, exist_ok=True);self.path.write_bytes(b'broken')
        self.assertEqual(self.client.get('/api/analytics/atlas').get_json()['geo']['status'],'invalid')
        reader = self.fake_reader();reader.metadata.return_value.build_epoch = 1
        with patch('analytics_atlas.maxminddb.open_database', return_value=reader):
            self.assertTrue(self.client.get('/api/analytics/atlas').get_json()['geo']['stale'])
        reader.close.assert_called_once()

    def test_window_cutoff_future_records_and_invalid_timestamps(self):
        now = int(time.time())
        for stamp in (now-10, now-4000, now-604801, now+3600): self.seed(stamp=stamp_text(stamp))
        self.seed(stamp=stamp_text(now).replace(' UTC',' BAD'))
        data = self.client.get('/api/analytics/atlas?window=1h').get_json()
        self.assertEqual(sum(e['count'] for e in data['events']), 1)
        self.assertTrue(all(0<=e['slot']<=47 for e in data['events']))
        self.assertEqual(data['skipped'], 1)
        self.assertEqual(sum(e['count'] for e in self.client.get('/api/analytics/atlas?window=7d').get_json()['events']), 2)

    def test_caps_are_visible_and_query_is_indexed(self):
        self.seed(SOURCE_LIMIT+1)
        data = self.client.get('/api/analytics/atlas').get_json()
        self.assertEqual(sum(e['count'] for e in data['events']),SOURCE_LIMIT)
        self.assertEqual(data['truncated'],{'panel':True,'mail':False})
        self.assertLessEqual(len(data['events']), SOURCE_LIMIT*2)
        with panel.db() as c:
            plan = c.execute('EXPLAIN QUERY PLAN SELECT created_at FROM audit WHERE created_at>=? AND created_at<=? ORDER BY created_at DESC,id DESC LIMIT 2501', ('a','z')).fetchall()
        self.assertIn('audit_created_at_idx',str([tuple(r) for r in plan]))

    def test_upload_bad_or_oversized_keeps_previous_database(self):
        self.path.parent.mkdir(parents=True); self.path.write_bytes(b'previous')
        headers = {'X-CSRF-Token':'token'}
        response = self.client.post('/api/analytics/geoip', data={'database':(io.BytesIO(b'invalid'), '../../country.mmdb')}, headers=headers)
        self.assertEqual(response.status_code,400)
        with patch('analytics_atlas.MAX_DATABASE', 5):
            response = self.client.post('/api/analytics/geoip',data={'database':(io.BytesIO(b'x'*6),'db.mmdb')},headers=headers)
        self.assertEqual(response.status_code,413)
        self.assertEqual(self.path.read_bytes(),b'previous')
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ['country.mmdb'])

    def test_valid_upload_is_atomic_private_and_audited(self):
        with patch('analytics_atlas.maxminddb.open_database', return_value=self.fake_reader()):
            response = self.client.post('/api/analytics/geoip',data={'database':(io.BytesIO(b'fixture'),'../../evil.mmdb')},headers={'X-CSRF-Token':'token'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.path.read_bytes(),b'fixture')
        self.assertEqual(self.path.stat().st_mode & 0o777,0o640)
        with panel.db() as c: self.assertEqual(c.execute("SELECT COUNT(*) FROM audit WHERE action='analytics.geoip.updated'").fetchone()[0],1)

    def test_security_labels_do_not_claim_mail_delivery_or_compromise(self):
        self.assertEqual(result_for('mail','no action','tracked'),('no_action',False))
        self.assertEqual(result_for('mail','greylist','tracked'),('flagged',True))
        self.assertEqual(result_for('mail','add header','quarantined'),('quarantined',True))
        self.assertEqual(result_for('mail','reject','released'),('rejected',True))
        self.assertEqual(result_for('panel','login','failed'),('failed',True))
        self.assertEqual(result_for('panel','login','success'),('success',False))

    def test_invalid_metadata_does_not_replace_database(self):
        self.path.parent.mkdir(parents=True); self.path.write_bytes(b'previous')
        reader = self.fake_reader(); reader.metadata.return_value.build_epoch = 'bad date'
        with patch('analytics_atlas.maxminddb.open_database', return_value=reader):
            response = self.client.post('/api/analytics/geoip', data={'database':(io.BytesIO(b'fixture'),'db.mmdb')}, headers={'X-CSRF-Token':'token'})
        self.assertEqual(response.status_code,400)
        self.assertEqual(self.path.read_bytes(),b'previous')

    def test_report_rate_limit(self):
        with patch.object(panel.security,'limited',return_value=True):
            self.assertEqual(self.client.get('/api/analytics/atlas').status_code,429)
