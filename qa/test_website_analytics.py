import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch,MagicMock
import test_backend
from website_analytics import parse_line
panel=test_backend.panel
spec=importlib.util.spec_from_file_location('website_helper',Path(__file__).resolve().parents[1]/'backend/helper.py')
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)

def line(path='/',ip='8.8.8.8',status=200,agent='Mozilla/5.0',stamp=None):
    stamp=datetime.fromtimestamp(stamp or time.time(),timezone.utc).strftime('%d/%b/%Y:%H:%M:%S %z')
    return f'{ip} - - [{stamp}] "GET {path} HTTP/1.1" {status} 1024 "https://example.org/private?secret=hidden" "{agent}"'

class WebsiteAnalyticsTests(unittest.TestCase):
    tearDown=test_backend.BackendFeatureTests.tearDown
    login_as=test_backend.BackendFeatureTests.login_as
    def setUp(self):
        test_backend.BackendFeatureTests.setUp(self)
        self.login_as('admin','admin')
        with panel.db() as c:
            c.execute('INSERT INTO website_log_state(domain) SELECT domain FROM domains')
        self.reader=MagicMock();self.reader.get.return_value={'country':{'iso_code':'ZA'}}
    def ingest(self, lines, domain='alice.example.com'):
        panel.website_analytics.ingest(domain,dict(lines=lines,cursor={'inode':1,'offset':100},available=True,more=False),self.reader)
    def test_parser_removes_queries_and_private_identifiers(self):
        parsed=parse_line(line('/users/person@example.com/12345?password=hidden'))
        self.assertEqual(parsed['path'],'/users/:private/:id')
        self.assertEqual(parsed['referrer'],'example.org')
        self.assertIsNone(parse_line('invalid'))
        self.assertIsNone(parse_line(line(agent='MassPanel-Health/1.0')))
        self.assertIsNone(parse_line(line('/masspanel/login?secret=hidden')))
        self.assertEqual(parse_line(line('/image.png'))['page'],0)
    def test_aggregation_and_daily_visitors_not_raw_addresses(self):
        self.ingest([line('/hello?secret=hidden'),line('/hello'),line('/bad',status=404),line('/robot',agent='ExampleBot')])
        result=self.client.get('/api/analytics/websites?domain=alice.example.com').get_json()
        self.assertEqual(result['totals']['requests'],4)
        self.assertEqual(result['totals']['daily_visitors'],1)
        self.assertEqual(result['totals']['bots'],1)
        self.assertEqual(result['totals']['errors4'],1)
        self.assertEqual(result['countries'][0]['country'],'ZA')
        with panel.db() as c:
            dump='\n'.join(c.iterdump())
            # Existing account fixtures are irrelevant; check only analytics tables.
            rows=[tuple(r) for r in c.execute('SELECT * FROM website_visitors')]
            self.assertNotIn('8.8.8.8',str(rows))
            self.assertNotIn('hidden',str([tuple(r) for r in c.execute('SELECT * FROM website_dimensions')]))
        self.assertNotIn('8.8.8.8',json.dumps(result))
    def test_domain_country_filters_and_admin_boundary(self):
        self.ingest([line()]);self.ingest([line(status=503)],'bob.example.com')
        self.assertEqual(self.client.get('/api/analytics/websites?domain=bob.example.com').get_json()['totals']['errors5'],1)
        self.assertEqual(self.client.get('/api/analytics/websites?country=US').get_json()['totals']['requests'],0)
        self.assertEqual(self.client.get('/api/analytics/websites?domain=other.example').status_code,404)
        self.assertEqual(self.client.get('/api/analytics/websites?window=oops').status_code,400)
        self.login_as('alice','client','alice')
        self.assertEqual(self.client.get('/api/analytics/websites').status_code,403)
    def test_old_events_excluded_and_cardinality_bounded(self):
        self.ingest([line('/old',stamp=time.time()-8*86400)]+[line('/p'+chr(65+i//26)+chr(65+i%26)) for i in range(230)])
        with panel.db() as c:
            count=c.execute("SELECT COUNT(DISTINCT value) FROM website_dimensions WHERE kind='path'").fetchone()[0]
            self.assertLessEqual(count,201)
            self.assertFalse(c.execute("SELECT 1 FROM website_dimensions WHERE value='/old'").fetchone())
    def test_worker_errors_isolate_domains_and_retry_cursors(self):
        def respond(payload):
            if payload['domain']=='alice.example.com':raise RuntimeError('private-output')
            return dict(lines=[line()],cursor={'inode':1,'offset':100},available=True,more=False)
        with patch.object(panel,'helper',side_effect=respond):panel.website_analytics.tick()
        with panel.db() as c:
            statuses=dict(c.execute('SELECT domain,status FROM website_log_state').fetchall())
        self.assertEqual(statuses['alice.example.com'],'unavailable');self.assertEqual(statuses['bob.example.com'],'ready')
    def test_reserved_redirect_path(self):
        response=self.client.post('/api/domains/alice.example.com/redirects',json={'source_path':'/masspanel','target_url':'https://evil.example'},headers={'X-CSRF-Token':'token'})
        self.assertEqual(response.status_code,400)

class WebsiteHelperTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.path=self.root/'masspanel-domain-example.com.access.log'
        self.patcher=patch.object(helper,'WEBSITE_LOG_DIR',self.root);self.patcher.start()
    def tearDown(self):self.patcher.stop();self.temp.cleanup()
    def read(self,cursor=None):return helper.website_analytics_read({'domain':'example.com','cursor':cursor or {}})
    def test_incremental_rotation_and_partial_lines(self):
        self.path.write_text(line()+'\n'+line('/partial'))
        first=self.read();self.assertEqual(len(first['lines']),1)
        with self.path.open('a') as f:f.write('\n')
        second=self.read(first['cursor']);self.assertEqual(len(second['lines']),1)
        with self.path.open('a') as f:f.write(line('/rotated')+'\n')
        self.path.rename(str(self.path)+'.1');self.path.write_text(line('/new')+'\n')
        third=self.read(second['cursor']);self.assertIn('/rotated',third['lines'][0]);self.assertTrue(third['more'])
        fourth=self.read(third['cursor']);self.assertIn('/new',fourth['lines'][0])
        self.assertEqual(self.read(fourth['cursor'])['lines'],[])
    def test_truncation_and_symlinks(self):
        self.path.write_text(line('/longer-path')+'\n');first=self.read()
        self.path.write_text(line('/')+'\n');second=self.read(first['cursor']);self.assertEqual(len(second['lines']),1)
        self.path.unlink();self.path.symlink_to('/etc/passwd')
        with self.assertRaises(OSError):self.read()
    def test_invalid_input_and_bounded_tail(self):
        with self.assertRaises(SystemExit):helper.website_analytics_read({'domain':'../../etc/passwd'})
        with self.assertRaises(SystemExit):self.read({'inode':1,'offset':-1})
        self.path.write_text((line()+'\n')*6000)
        result=self.read();self.assertLess(sum(map(len,result['lines'])),512*1024)
        self.assertEqual(result['cursor']['offset'],self.path.stat().st_size)
    def test_redirects_are_canonical_and_idempotent(self):
        content='server { listen 80; server_name example.com www.example.com; location / { return 200; } }\nserver { listen 443 ssl; server_name example.com; }'
        first=helper.with_panel_access(content,'example.com')
        self.assertEqual(first.count('include /etc/nginx/snippets/masspanel-access.conf;'),2)
        self.assertEqual(helper.with_panel_access(first,'example.com'),first)
        self.assertEqual(helper.panel_access_url('https://panel.example.com:8443'),'https://panel.example.com:8443/')
        for url in ['http://panel.example.com','https://evil.example/$host','https://user:pass@panel.example.com','https://panel.example.com:bad','https://panel.example.com;return 200']:
            with self.assertRaises(SystemExit):helper.panel_access_url(url)
    def test_configuration_rolls_back_if_nginx_rejects(self):
        configs=self.root/'sites';configs.mkdir();snippet=self.root/'snippets'/'access.conf'
        path=configs/'masspanel-domain-example.com.conf';path.write_text('server { server_name example.com; }')
        with patch.object(helper,'WEBSITE_CONFIG_DIR',configs),patch.object(helper,'PANEL_ACCESS_SNIPPET',snippet),patch.object(helper,'run',side_effect=RuntimeError('bad config')):
            with self.assertRaises(RuntimeError):helper.website_access_sync({'url':'https://panel.example.com','domains':['example.com']})
        self.assertEqual(path.read_text(),'server { server_name example.com; }');self.assertFalse(snippet.exists())
