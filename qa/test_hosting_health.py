import io,json,tarfile,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
import test_backend
from backup_drill import rehearse,DrillLimit
from health_probes import website_probe,public_addresses
from mail_diagnostics import diagnose
panel=test_backend.panel

class HostingHealthTests(unittest.TestCase):
    tearDown=test_backend.BackendFeatureTests.tearDown
    login_as=test_backend.BackendFeatureTests.login_as
    def setUp(self):
        test_backend.BackendFeatureTests.setUp(self);self.login_as('admin','admin')
        with panel.db() as c:
            c.execute('INSERT INTO health_targets(domain) SELECT domain FROM domains')
            c.execute("DELETE FROM health_settings WHERE key='mail_service'")
            c.execute("UPDATE health_settings SET value='1' WHERE key='automatic_drills'")
    def post(self,path,data):return self.client.post(path,json=data,headers={'X-CSRF-Token':'token'})
    def record(self,state):panel.hosting_health.record('alice.example.com',dict(state=state,code=200 if state=='up' else 503,latency_ms=90,cert_days=10,detail='Probe result.'))
    def backup(self):
        root=panel.BASE/'health-test-site';root.mkdir(exist_ok=True);(root/'index.html').write_text('original content')
        return panel._create_backup_archive('alice.example.com',str(root),'admin')
    def test_incident_requires_three_failures_then_recovers(self):
        self.record('down');self.record('down');self.assertEqual(panel.hosting_health.status()['incidents'],[])
        self.record('down');self.record('down');self.assertEqual(len(panel.hosting_health.status()['incidents']),1)
        self.record('up');data=panel.hosting_health.status();self.assertIsNotNone(data['incidents'][0]['resolved_at']);self.assertEqual(data['sites'][0]['availability'],20)
    def test_access_controls_and_csrf(self):
        self.assertEqual(panel.app.test_client().get('/api/hosting-health').status_code,401)
        self.assertEqual(self.client.post('/api/hosting-health/control',json={'action':'pause','domain':'alice.example.com'}).status_code,403)
        self.login_as('alice','client','alice');self.assertEqual(self.client.get('/api/hosting-health').status_code,403)
        self.assertEqual(self.post('/api/hosting-health/control',{'action':'check','domain':'bob.example.com'}).status_code,403)
        self.assertEqual(self.post('/api/backups/1/verify',{}).status_code,403)
    def test_pause_suppresses_alerts_and_resume_queues_check(self):
        for _ in range(3):self.record('down')
        with panel.db() as c:self.assertIn('website:alice.example.com',panel.hosting_health.alerts(c))
        self.assertEqual(self.post('/api/hosting-health/control',{'action':'pause','domain':'alice.example.com'}).status_code,200)
        with panel.db() as c:self.assertNotIn('website:alice.example.com',panel.hosting_health.alerts(c))
        self.post('/api/hosting-health/control',{'action':'resume','domain':'alice.example.com'})
        with panel.db() as c:self.assertEqual(tuple(c.execute("SELECT enabled,next_check FROM health_targets WHERE domain='alice.example.com'").fetchone()),(1,0))
    def test_checks_run_only_when_due_and_skip_suspended_sites(self):
        with panel.db() as c:c.execute("UPDATE domains SET suspended=1 WHERE domain='bob.example.com'")
        result=dict(state='up',code=200,latency_ms=1,cert_days=None,detail='HTTP 200')
        with patch('hosting_health.probe',side_effect=lambda kind,*args:result if kind=='website' else [] ) as call:
            panel.hosting_health.tick();panel.hosting_health.tick()
            self.assertEqual(sum(args.args[0]=='website' for args in call.call_args_list),1)
    def test_real_restore_rehearsal_does_not_change_live_files(self):
        backup=self.backup();live=panel.BASE/'health-test-site/index.html';live.write_text('new live content')
        response=self.post(f'/api/backups/{backup["id"]}/verify',{});self.assertEqual(response.status_code,202)
        panel.hosting_health.drill_tick();report=panel.hosting_health.status()['drills'][0]
        self.assertEqual(report['status'],'passed');self.assertEqual(report['files'],1);self.assertEqual(len(report['sha256']),64)
        self.assertEqual(live.read_text(),'new live content');self.assertEqual(list((panel.BASE/'restore-tests').glob('restore-*')),[])
    def test_automatic_drills_can_pause_without_affecting_manual_requests(self):
        backup=self.backup();self.post('/api/hosting-health/control',{'action':'drills_off'});panel.hosting_health.drill_tick()
        self.assertIsNone(panel.hosting_health.status()['drills'][0]['status'])
        self.post(f'/api/backups/{backup["id"]}/verify',{});panel.hosting_health.drill_tick();self.assertEqual(panel.hosting_health.status()['drills'][0]['status'],'passed')
    def test_corrupt_backup_is_reported_without_raw_error(self):
        backup=self.backup();Path(backup['filename']).write_text('bad archive secret')
        panel.hosting_health.drill_tick();report=panel.hosting_health.status()['drills'][0]
        self.assertEqual(report['status'],'failed');self.assertNotIn('secret',report['detail'])
    def test_mail_selector_validation_and_tenant_boundary(self):
        with patch('operations.dns_query',return_value='') as query:
            self.assertEqual(self.post('/api/mail/diagnostics',{'domain':'alice.example.com','selector':'../../secret'}).status_code,400);query.assert_not_called()
            self.assertEqual(self.post('/api/mail/diagnostics',{'domain':'alice.example.com','selector':'x'}).status_code,200)

class SafeProbeTests(unittest.TestCase):
    def test_private_dns_targets_rejected(self):
        resolver=MagicMock();resolver.resolve.return_value=['127.0.0.1']
        with patch('health_probes.dns.resolver.Resolver',return_value=resolver):
            with self.assertRaises(ValueError):public_addresses('example.com')
    def test_external_redirect_is_not_followed(self):
        with patch('health_probes.public_addresses',return_value=['8.8.8.8']),patch('health_probes.fetch_headers',return_value=(302,'http://169.254.169.254/latest',None)) as fetch:
            result=website_probe('example.com');self.assertEqual(result['state'],'up');self.assertIn('not checked',result['detail']);self.assertEqual(fetch.call_count,1)
    def test_same_site_https_redirect_is_followed_and_cert_reported(self):
        with patch('health_probes.public_addresses',return_value=['8.8.8.8']),patch('health_probes.fetch_headers',side_effect=[(301,'https://example.com/',None),(200,None,40)]) as fetch:
            result=website_probe('example.com');self.assertEqual(result['state'],'up');self.assertEqual(result['cert_days'],40);self.assertEqual(fetch.call_args.args[2],'https')
    def test_redirect_loop_and_https_downgrade_fail(self):
        with patch('health_probes.public_addresses',return_value=['8.8.8.8']),patch('health_probes.fetch_headers',return_value=(301,'https://example.com/',None)) as fetch:
            self.assertEqual(website_probe('example.com')['state'],'down');self.assertEqual(fetch.call_count,4)
        with patch('health_probes.public_addresses',return_value=['8.8.8.8']),patch('health_probes.fetch_headers',return_value=(301,'http://example.com/',None)):
            self.assertEqual(website_probe('example.com',True)['state'],'down')

class RestoreSafetyTests(unittest.TestCase):
    def run_archive(self,name='index.html',kind=None):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);path=root/'backup.tar.gz';info=tarfile.TarInfo(name);info.size=3
            if kind:info.type=kind;info.linkname='../../outside';info.size=0
            with tarfile.open(path,'w:gz') as archive:archive.addfile(info,io.BytesIO(b'abc') if not kind else None)
            try:return rehearse(path,root,root/'scratch')
            finally:self.assertEqual(list((root/'scratch').glob('restore-*')),[])
    def test_path_traversal_rejected(self):
        with self.assertRaises(ValueError):self.run_archive('../../outside')
        with self.assertRaises(ValueError):self.run_archive('/absolute')
    def test_links_are_explicitly_limited_not_reported_as_pass(self):
        with self.assertRaises(DrillLimit):self.run_archive('link',tarfile.SYMTYPE)
    def test_checksum_and_size_verified(self):
        result=self.run_archive();self.assertEqual(result['status'],'passed');self.assertEqual(result['bytes'],3)
    def test_expansion_limit(self):
        with patch('backup_drill.MAX_BYTES',1):
            with self.assertRaises(DrillLimit):self.run_archive()

class MailDNSChecks(unittest.TestCase):
    def query(self,name,kind):
        if kind=='MX':return '10 mail.example.com.'
        if name=='example.com':return '"v=spf1 ip4:8.8.8.8 -all"\n"v=spf1 +all"'
        if name.startswith('_dmarc'):return '"v=DMARC1; p=reject"'
        if '_domainkey' in name:return '"v=DKIM1; p=not-a-key"' if name.startswith('x.') else ''
        if kind=='A':return '8.8.8.8'
        if kind=='PTR':return 'mail.example.com.'
        return ''
    def test_duplicate_spf_and_invalid_dkim_do_not_pass(self):
        checks={r['name']:r for r in diagnose('example.com','mail.example.com',self.query)}
        self.assertEqual(checks['SPF']['status'],'warning');self.assertEqual(checks['DKIM · x']['status'],'warning');self.assertEqual(checks['DMARC']['status'],'pass');self.assertEqual(checks['Reverse DNS']['status'],'pass')
    def test_null_mx_and_unavailable_dns(self):
        checks=diagnose('example.com','',lambda name,kind:'0 .' if kind=='MX' else None)
        self.assertEqual(checks[0]['status'],'warning');self.assertIn('Null MX',checks[0]['detail']);self.assertEqual(checks[1]['status'],'unknown')
