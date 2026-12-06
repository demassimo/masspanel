import gzip
import hashlib
import io
import json
import shutil
import sqlite3
import tarfile
import time
import unittest
from unittest.mock import patch, MagicMock
import test_backend
from maintenance import Maintenance, maintenance_lock, bounded_copy

panel = test_backend.panel

class MaintenanceTests(unittest.TestCase):
    tearDown = test_backend.BackendFeatureTests.tearDown
    login_as = test_backend.BackendFeatureTests.login_as

    def setUp(self):
        test_backend.BackendFeatureTests.setUp(self)
        with panel.db() as c:
            c.execute('DELETE FROM maintenance_jobs')
            c.execute('DELETE FROM maintenance_coverage')
            panel.maintenance.initialize(c)
        self.worker = panel.maintenance
        self.folder = panel.BASE / 'geoip'
        shutil.rmtree(self.folder, ignore_errors=True)
        shutil.rmtree(panel.BASE / 'maintenance', ignore_errors=True)
        self.login_as('admin', 'admin')

    def managed_geo(self):
        self.folder.mkdir(exist_ok=True)
        (self.folder / 'country.mmdb').write_bytes(b'old-database')
        (self.folder / 'database-source.json').write_text(json.dumps({'provider': 'DB-IP', 'sha256': hashlib.sha256(b'old-database').hexdigest()}))

    def test_access_and_controls(self):
        self.login_as('alice', 'client', 'alice')
        self.assertEqual(self.client.get('/api/maintenance').status_code, 403)
        self.login_as('admin', 'admin')
        self.assertEqual(self.client.post('/api/maintenance/geoip', json={'action': 'pause'}).status_code, 403)
        headers = {'X-CSRF-Token': 'token'}
        self.assertEqual(self.client.post('/api/maintenance/geoip', json=[], headers=headers).status_code, 400)
        self.assertEqual(self.client.post('/api/maintenance/geoip', json={'action': 'pause'}, headers=headers).status_code, 200)
        with panel.db() as c:
            self.assertEqual(c.execute("SELECT enabled FROM maintenance_jobs WHERE name='geoip'").fetchone()[0], 0)
        with maintenance_lock(panel.BASE):
            self.assertEqual(self.client.post('/api/maintenance/geoip', json={'action':'resume'}, headers=headers).status_code, 409)

    def test_custom_geo_preserved(self):
        self.folder.mkdir()
        path = self.folder / 'country.mmdb'
        path.write_bytes(b'custom')
        with patch('maintenance.urllib.request.urlopen') as fetch:
            self.assertIn('preserved', self.worker.geoip())
            fetch.assert_not_called()
        self.assertEqual(path.read_bytes(), b'custom')
        with panel.db() as c:
            self.assertEqual(c.execute("SELECT enabled FROM maintenance_jobs WHERE name='geoip'").fetchone()[0], 0)

    def test_current_database_skips_download(self):
        self.managed_geo()
        with patch('maintenance.read_geo', return_value={'built_at':int(time.time())}), patch('maintenance.urllib.request.urlopen') as fetch:
            self.assertIn('current', self.worker.geoip())
            fetch.assert_not_called()

    def test_bad_download_preserves_database(self):
        self.managed_geo()
        response = io.BytesIO(gzip.compress(b'not-an-mmdb'))
        response.geturl = lambda: 'https://download.db-ip.com/free/country.gz'
        with patch('maintenance.read_geo', side_effect=[{'built_at':1}, ValueError('bad database')]), patch('maintenance.urllib.request.urlopen', return_value=response):
            with self.assertRaises(ValueError): self.worker.geoip()
        self.assertEqual((self.folder / 'country.mmdb').read_bytes(), b'old-database')

    def test_download_size_is_bounded_after_decompression(self):
        with gzip.GzipFile(fileobj=io.BytesIO(gzip.compress(b'A' * 2048))) as source:
            with self.assertRaises(ValueError): bounded_copy(source, io.BytesIO(), limit=1024)

    def test_valid_download_replaces_atomically_and_keeps_previous(self):
        self.managed_geo()
        response = io.BytesIO(gzip.compress(b'new-database'))
        response.geturl = lambda: 'https://download.db-ip.com/free/country.gz'
        info = {'built_at':int(time.time()), 'type':'DBIP-Country-Lite', 'stale':False}
        with patch('maintenance.read_geo', side_effect=[{'built_at':1}, info]), patch('maintenance.urllib.request.urlopen', return_value=response):
            self.worker.geoip()
        self.assertEqual((self.folder / 'country.mmdb').read_bytes(), b'new-database')
        self.assertEqual((self.folder / 'country.previous.mmdb').read_bytes(), b'old-database')
        self.assertEqual(json.loads((self.folder / 'database-source.json').read_text())['sha256'], hashlib.sha256(b'new-database').hexdigest())

    def test_retry_is_persistent_isolated_and_bounded(self):
        with patch.object(self.worker, 'geoip', side_effect=RuntimeError('secret')), patch.object(self.worker, 'panel_backup', return_value='ok'), patch.object(self.worker, 'website_defaults', return_value='ok'), patch.object(self.worker, 'certificates', return_value='ok'):
            self.assertTrue(self.worker.tick())
            rows = {r['name']:r for r in self.worker.status()['jobs']}
            self.assertEqual(rows['geoip']['status'], 'failed')
            self.assertNotIn('secret', rows['geoip']['detail'])
            self.assertEqual(rows['panel_backup']['status'], 'success')
            self.assertGreater(rows['geoip']['next_run'], time.time()+800)
            self.assertTrue(self.worker.tick())
            self.assertEqual(self.worker.status()['jobs'][1]['failures'], 1)
        with maintenance_lock(panel.BASE): self.assertFalse(self.worker.tick())

    def test_panel_backup_restores_and_retains_seven_private_archives(self):
        for _ in range(8): self.worker.panel_backup()
        backups = list((panel.BASE / 'maintenance' / 'backups').glob('panel-*.tar.gz'))
        self.assertEqual(len(backups), 7)
        self.assertEqual(backups[0].stat().st_mode & 0o777, 0o600)
        with tarfile.open(backups[0]) as archive:
            data = archive.extractfile('masspanel.db').read()
            recovered = panel.BASE / 'restore-test.db'; recovered.write_bytes(data)
            with sqlite3.connect(recovered) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                self.assertEqual(db.execute('SELECT COUNT(*) FROM accounts').fetchone()[0], 3)
            self.assertEqual(json.load(archive.extractfile('recovery.json'))['MASSPANEL_SECRET_KEY'], panel.app.secret_key)

    def test_backup_disk_guard_keeps_existing(self):
        with patch('maintenance.shutil.disk_usage', return_value=MagicMock(free=0)):
            with self.assertRaises(RuntimeError): self.worker.panel_backup()
        self.assertFalse(list((panel.BASE/'maintenance'/'backups').glob('panel-*.tar.gz')))

    def test_default_schedules_idempotent_and_respect_removal_and_pause(self):
        self.worker.website_defaults()
        with panel.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM backup_schedules').fetchone()[0], 2)
            c.execute("DELETE FROM backup_schedules WHERE owner='alice'")
            c.execute("UPDATE backup_schedules SET enabled=0 WHERE owner='bob'")
        self.worker.website_defaults()
        with panel.db() as c:
            rows = c.execute('SELECT * FROM backup_schedules').fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['enabled'], 0)

    def test_package_exclusion(self):
        with panel.db() as c:
            c.execute("INSERT INTO account_feature_overrides VALUES('alice','backups',0)")
        self.worker.website_defaults()
        with panel.db() as c:
            self.assertEqual(c.execute('SELECT owner FROM backup_schedules').fetchone()[0], 'bob')

    def test_certificate_failures_become_alerts(self):
        with patch.object(panel, 'helper', return_value={'checked':2,'expiring':1,'managed':2,'renewal_active':True}):
            with self.assertRaises(RuntimeError): self.worker.certificates()
        with panel.db() as c:
            c.execute("UPDATE maintenance_jobs SET status='failed' WHERE name='certificates'")
        self.assertIn('maintenance:certificates', panel.operations.collect_alerts())
