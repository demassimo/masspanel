import importlib.util
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'installer'))
import config
import engine
import platforms
import preflight
import release
import resolver
import finalize

spec=importlib.util.spec_from_file_location('wizard',ROOT/'installer/masspanel-installer.py')
wizard=importlib.util.module_from_spec(spec);spec.loader.exec_module(wizard)

VALID={'panel_host':'panel.example.com','mail_host':'mail.example.com','admin_user':'admin',
       'admin_password':'Example-password-123!', 'cert_email':'owner@example.com',
       'panel_name':'Example Hosting','public_ip':'8.8.8.8'}


@patch('host_runtime.platform.freedesktop_os_release', new=lambda: {'ID':'ubuntu','VERSION_ID':'24.04'})
class FinalHealthTests(unittest.TestCase):
    def test_one_failed_mail_service_blocks_completion_even_when_panel_is_active(self):
        import subprocess
        def run(args, **kwargs):
            if args == ['systemctl','is-active','--quiet','gromox-istore']:
                raise subprocess.CalledProcessError(3,args)
        with patch.object(finalize,'run',side_effect=run) as commands, \
             patch.object(finalize,'check_mail') as mail:
            with self.assertRaises(subprocess.CalledProcessError):
                finalize.health()
        mail.assert_not_called()
        active_checks=[call.args[0] for call in commands.call_args_list if 'is-active' in call.args[0]]
        self.assertTrue(active_checks)
        self.assertTrue(all(len(args)==4 for args in active_checks))


class PlatformTests(unittest.TestCase):
    def test_all_explicit_targets_and_minor_el_versions(self):
        for distro,version,php in [('ubuntu','22.04','8.1'),('ubuntu','24.04','8.3'),
                                  ('debian','12','8.2'),('debian','13','8.4'),
                                  ('almalinux','9.7','distribution'),('rocky','9.7','distribution')]:
            with self.subTest(distro=distro,version=version):
                p=platforms.platform_for({'ID':distro,'VERSION_ID':version},'x86_64')
                self.assertEqual(p['php'],php)
                plan=platforms.installation_plan(p)
                self.assertEqual(plan['install_enabled'],(distro,version) in {('ubuntu','24.04'),('debian','13')})
                self.assertIn('mariadb-server',p['packages'])
                self.assertEqual(p['runtime']['web_user'],'nginx' if p['family']=='rpm' else 'www-data')

    def test_unknown_distro_version_architecture_fail_closed(self):
        for distro,version,arch in [('linuxmint','22','x86_64'),('ubuntu','20.04','x86_64'),
                                    ('debian','14','x86_64'),('ubuntu','24.04','aarch64'),('rocky','10','x86_64')]:
            with self.subTest(distro=distro,version=version,arch=arch), self.assertRaises(ValueError):
                platforms.platform_for({'ID':distro,'VERSION_ID':version},arch)

    def test_os_release_is_parsed_not_executed(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'os-release';victim=Path(folder)/'executed'
            path.write_text('ID=ubuntu\nVERSION_ID="24.04"\nPRETTY_NAME="$(touch '+str(victim)+')"\n')
            result=platforms.read_os_release(path)
            self.assertEqual(result['VERSION_ID'],'24.04');self.assertFalse(victim.exists())

    def test_fixture_check_never_probes_live_sockets(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'etc').mkdir();(root/'etc/os-release').write_text('ID=ubuntu\nVERSION_ID=24.04\n')
            (root/'proc').mkdir();(root/'proc/meminfo').write_text('MemTotal: 8388608 kB\n')
            (root/'run/systemd/system').mkdir(parents=True)
            (root/'usr/local/directadmin').mkdir(parents=True)
            with patch('preflight.socket.socket',side_effect=AssertionError('Must not bind host sockets')):
                result=preflight.inspect_host(root,'x86_64')
            check=next(c for c in result['checks'] if c['name']=='clean-server')
            self.assertFalse(check['ok']);self.assertIn('DirectAdmin',check['message'])


class ResolverTests(unittest.TestCase):
    def fixture(self, root, address='3500007F', inode='123', table='udp'):
        (root/'proc/net').mkdir(parents=True)
        (root/'proc/514/fd').mkdir(parents=True)
        (root/'proc/514/fd/1').symlink_to('socket:[123]')
        for name in ('tcp','udp','tcp6','udp6'):
            (root/'proc/net'/name).write_text('header\n')
        (root/'proc/net'/table).write_text('header\n0: '+address+':0035 00000000:0000 0A 0:0 0:0 0 0 0 '+inode+'\n')

    def test_default_stub_requires_the_resolved_process_socket(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); self.fixture(root)
            self.assertTrue(resolver.only_systemd_stub(root,514))
            self.assertFalse(resolver.only_systemd_stub(root,999))

    def test_another_dns_listener_is_never_accepted(self):
        for address,inode,table in [('00000000','123','udp'),('3500007F','999','tcp'),
                                     ('0100007F','123','tcp'),('0'*32,'123','udp6')]:
            with self.subTest(address=address,inode=inode,table=table),tempfile.TemporaryDirectory() as folder:
                root=Path(folder);self.fixture(root,address,inode,table)
                self.assertFalse(resolver.only_systemd_stub(root,514))

    def test_unknown_or_disappearing_socket_state_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);self.fixture(root)
            (root/'proc/net/tcp').write_text('header\nmalformed\n')
            self.assertFalse(resolver.only_systemd_stub(root,514))
        with patch.object(resolver.subprocess,'run',side_effect=OSError('no systemd')):
            self.assertFalse(resolver.only_systemd_stub())


class ConfigTests(unittest.TestCase):
    def test_validate_and_preserve_password_characters(self):
        data=dict(VALID,admin_password='Spaces $ and ` literal ! !')
        self.assertEqual(config.validate(data)['admin_password'],data['admin_password'])

    def test_bad_inputs(self):
        cases=[[],{},dict(VALID,admin_password='too-short'),dict(VALID,admin_password='x'*16+'\n'),
               dict(VALID,admin_user='root'),dict(VALID,admin_user='masspanel'),
               dict(VALID,public_ip='127.0.0.1'),dict(VALID,public_ip='192.168.1.1'),
               dict(VALID,panel_host='$(id)'),dict(VALID,mail_host=VALID['panel_host']),
               dict(VALID,cert_email='a@b\ncommand'),dict(VALID,panel_name='a'*81)]
        for data in cases:
            with self.subTest(data=str(data)[:50]),self.assertRaises(ValueError): config.validate(data)

    def test_password_file_permissions_symlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'password';path.write_text(VALID['admin_password']+'\n');path.chmod(0o600)
            self.assertEqual(config.read_password(path),VALID['admin_password'])
            path.chmod(0o644)
            with self.assertRaises(ValueError):config.read_password(path)
            link=Path(folder)/'link';link.symlink_to(path)
            with self.assertRaises(OSError):config.read_password(link)


class EngineTests(unittest.TestCase):
    def test_atomic_state_and_redaction(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json';engine.atomic_json(path,{'phase':'running'})
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            engine.atomic_json(path,{'phase':'failed'})
            self.assertEqual(json.loads(path.read_text())['phase'],'failed')
            self.assertEqual(len(list(Path(folder).iterdir())),1)
        self.assertEqual(engine.redact('one SECRET and TOKEN',['SECRET','TOKEN']), 'one [REDACTED] and [REDACTED]')

    def test_dns_multiple_addresses_fail(self):
        entries=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',0)),
                 (socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.4.4',0))]
        with patch('engine.socket.getaddrinfo',return_value=entries), self.assertRaises(RuntimeError):engine.check_dns(VALID)
        with patch('engine.socket.getaddrinfo',return_value=entries[:1]):engine.check_dns(VALID)

    def test_subprocess_output_redacted_and_exit_status_checked(self):
        output=[];log=io.StringIO()
        engine.execute([sys.executable,'-c','print("private-secret")'],os.environ.copy(),log,output.append,['private-secret'])
        self.assertEqual(output,['[REDACTED]']);self.assertNotIn('private-secret',log.getvalue())
        with self.assertRaises(RuntimeError):
            engine.execute([sys.executable,'-c','raise SystemExit(2)'],os.environ.copy(),log,output.append,[])

    def test_preflight_failure_never_executes_deploy_script(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('backend/app.py','frontend/dist/index.html','deploy/install.sh','VERSION'):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('test')
            with patch('engine.os.geteuid',return_value=0),patch('engine.verify_release'), \
                 patch('engine.STATE_DIR',root/'state'),patch('engine.inspect_host',return_value={
                     'ok':False,'checks':[{'name':'clean-server','ok':False,'message':'existing data'}]}), \
                 patch('engine.execute') as execute:
                with self.assertRaisesRegex(RuntimeError,'existing data'): engine.install_server(VALID,root)
                execute.assert_not_called()
                self.assertFalse((root/'state/state.json').exists())

    def test_release_tampering_and_unlisted_code(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);files={}
            for name in ('setup.sh','backend/app.py','backend/helper.py','frontend/dist/index.html',
                         'installer/engine.py','installer/platforms.json','deploy/install.sh','VERSION','LICENSE'):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('test')
                files[name]=hashlib.sha256(b'test').hexdigest()
            (root/'release-manifest.json').write_text(json.dumps({'schema':1,'files':files}))
            release.verify_release(root)
            extra=root/'backend/sitecustomize.py';extra.write_text('bad')
            with self.assertRaisesRegex(ValueError,'Unlisted'):release.verify_release(root)
            extra.unlink();(root/'backend/app.py').write_text('tampered')
            with self.assertRaisesRegex(ValueError,'checksum'):release.verify_release(root)


class WizardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=wizard.ThreadingHTTPServer(('127.0.0.1',0),wizard.Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()

    def request(self,method,path,body=None,headers=None):
        connection=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        complete={'Host':'127.0.0.1:8080','Authorization':'Bearer '+'a'*48,'Origin':'http://127.0.0.1:8080','Content-Type':'application/json'}
        complete.update(headers or {})
        connection.request(method,path,body=body,headers=complete)
        response=connection.getresponse();result=(response.status,response.read(),dict(response.getheaders()))
        connection.close();return result

    def setUp(self):
        self.token=patch.object(wizard,'TOKEN','a'*48);self.token.start()
        self.expiry=patch.object(wizard,'EXPIRES_AT',time.time()+60);self.expiry.start()
        self.addCleanup(self.token.stop);self.addCleanup(self.expiry.stop)

    def test_token_in_query_not_accepted(self):
        status,_,_=self.request('GET','/api/status?token='+'a'*48,headers={'Authorization':''})
        self.assertEqual(status,403)

    def test_status_and_security_headers(self):
        status,_,headers=self.request('GET','/api/status')
        self.assertEqual(status,200);self.assertEqual(headers['Referrer-Policy'],'no-referrer')
        self.assertEqual(headers['Cache-Control'],'no-store')

    def test_expired_and_rebinding_and_cross_origin_rejected(self):
        with patch.object(wizard,'EXPIRES_AT',time.time()-1):self.assertEqual(self.request('GET','/api/status')[0],403)
        self.assertEqual(self.request('GET','/',headers={'Host':'evil.example:8080'})[0],403)
        self.assertEqual(self.request('POST','/api/start','{}',{'Origin':'https://evil.example'})[0],403)

    def test_invalid_json_shape_and_mismatched_password_rejected(self):
        for body in ('[]','null','"text"','{',json.dumps(dict(VALID,confirm_dns='on',confirm_password='different'))):
            with self.subTest(body=body[:20]):self.assertEqual(self.request('POST','/api/start',body)[0],400)

    def test_oversized_request_rejected(self):
        self.assertEqual(self.request('POST','/api/start','x'*8200)[0],400)

    def test_start_only_once(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(wizard,'MARKER',Path(folder)/'done'), \
             patch.object(wizard,'JOURNAL',Path(folder)/'state'),patch.object(wizard,'inspect_host',return_value={'ok':True}), \
             patch.object(wizard,'start_worker') as thread:
            wizard.state['phase']='ready'
            body=json.dumps(dict(VALID,confirm_dns='on',confirm_password=VALID['admin_password']))
            self.assertEqual(self.request('POST','/api/start',body)[0],202)
            self.assertEqual(self.request('POST','/api/start',body)[0],409)
            thread.assert_called_once()
            wizard.state['phase']='ready'



class ShadowCompatibilityTests(unittest.TestCase):
    def test_python313_compatible_nss_query_fails_closed(self):
        spec=importlib.util.spec_from_file_location('helper_compat',ROOT/'backend/helper.py')
        helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
        from subprocess import CompletedProcess,TimeoutExpired
        for result,expected in [(CompletedProcess([],0,'alice:$6$hash:0:0:0:0:0:0:0', ''),False),
                                (CompletedProcess([],0,'alice:!$6$hash:0:0:0:0:0:0:0',''),True),
                                (CompletedProcess([],2,'',''),True)]:
            with patch.object(helper.subprocess,'run',return_value=result) as run:
                self.assertEqual(helper.account_locked('alice'),expected)
                self.assertEqual(run.call_args.args[0],['/usr/bin/getent','shadow','alice'])
        with patch.object(helper.subprocess,'run',side_effect=TimeoutExpired('getent',10)):
            self.assertTrue(helper.account_locked('alice'))

class JournalTests(unittest.TestCase):
    def test_failed_install_preserves_journal_and_refuses_blind_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state'
            for name in ('backend/app.py','frontend/dist/index.html','deploy/install.sh','VERSION'):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('test')
            profile=platforms.platform_for({'ID':'ubuntu','VERSION_ID':'24.04'},'x86_64')
            with patch('engine.os.geteuid',return_value=0),patch('engine.verify_release'), \
                 patch('engine.STATE_DIR',state),patch('engine.COMPLETE',root/'complete.json'), \
                 patch('engine.inspect_host',return_value={'ok':True,'platform':profile}), \
                 patch('engine.check_dns'),patch('engine.backup_configuration',return_value='protected-backup'), \
                 patch('engine.execute',side_effect=[None,RuntimeError('Simulated failure')]):
                with self.assertRaisesRegex(RuntimeError,'Simulated failure'):engine.install_server(VALID,root,lambda x:None)
                journal=json.loads((state/'state.json').read_text())
                self.assertEqual(journal['phase'],'failed');self.assertEqual(journal['current_step'],'web')
                self.assertEqual(journal['completed_steps'],['core'])
                self.assertFalse((root/'complete.json').exists())
                self.assertNotIn(VALID['admin_password'],(state/'state.json').read_text())
                with self.assertRaisesRegex(RuntimeError,'journal already exists'):engine.install_server(VALID,root,lambda x:None)

    def test_success_marker_only_after_all_steps(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state';marker=root/'complete.json'
            for name in ('backend/app.py','frontend/dist/index.html','deploy/install.sh','VERSION'):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('test')
            profile=platforms.platform_for({'ID':'ubuntu','VERSION_ID':'24.04'},'x86_64')
            def execute(command,*_):
                self.assertFalse(marker.exists())
                self.assertIn(command[0],('/bin/bash','/usr/bin/python3'))
            with patch('engine.os.geteuid',return_value=0),patch('engine.verify_release'), \
                 patch('engine.STATE_DIR',state),patch('engine.COMPLETE',marker), \
                 patch('engine.inspect_host',return_value={'ok':True,'platform':profile}), \
                 patch('engine.check_dns'),patch('engine.backup_configuration',return_value='protected-backup'), \
                 patch('engine.execute',side_effect=execute) as runner:
                engine.install_server(VALID,root,lambda x:None)
                self.assertEqual(runner.call_count,len(platforms.installation_plan(profile)['steps']))
                self.assertEqual(json.loads(marker.read_text())['phase'],'complete')


if __name__=='__main__':unittest.main()

@patch('host_runtime.platform.freedesktop_os_release', new=lambda: {'ID':'ubuntu','VERSION_ID':'24.04'})
class AutomaticSetupTests(unittest.TestCase):
    def test_all_stages_run_and_success_marker_requires_final_health(self):
        for fail_step in (None, 'security', 'certificates', 'health'):
            with self.subTest(fail_step=fail_step), tempfile.TemporaryDirectory() as folder:
                root=Path(folder)
                for name in ('backend/app.py','frontend/dist/index.html','deploy/install.sh','VERSION'):
                    path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('test')
                profile=platforms.platform_for({'ID':'ubuntu','VERSION_ID':'24.04'},'x86_64')
                expected=[step['id'] for step in platforms.installation_plan(profile)['steps']]
                observed=[]
                def execute(command,env,log,emit,secrets):
                    step=json.loads((root/'state/state.json').read_text())['current_step']
                    observed.append(step)
                    self.assertEqual(env['MASSPANEL_PUBLIC_IP'],VALID['public_ip'])
                    self.assertEqual(env['MASSPANEL_INITIAL_PASSWORD'],VALID['admin_password'])
                    if step==fail_step: raise RuntimeError('fixture failure')
                with patch.object(engine.os,'geteuid',return_value=0), patch.object(engine,'verify_release'), \
                     patch.object(engine,'source_digest',return_value='fixture'), patch.object(engine,'check_dns'), \
                     patch.object(engine,'STATE_DIR',root/'state'),patch.object(engine,'COMPLETE',root/'complete'), \
                     patch.object(engine,'inspect_host',return_value={'ok':True,'platform':profile}), \
                     patch.object(engine,'backup_configuration',return_value='protected-backup'), \
                     patch.object(engine,'execute',side_effect=execute):
                    if fail_step:
                        with self.assertRaisesRegex(RuntimeError,'fixture failure'): engine.install_server(VALID,root,lambda line:None)
                    else: engine.install_server(VALID,root,lambda line:None)
                self.assertEqual(observed,expected[:expected.index(fail_step)+1] if fail_step else expected)
                self.assertEqual((root/'complete').exists(),fail_step is None)
                state=json.loads((root/'state/state.json').read_text())
                self.assertEqual(state['phase'],'failed' if fail_step else 'complete')
                self.assertNotIn(VALID['admin_password'],json.dumps(state))

    def test_missing_antivirus_or_file_manager_blocks_completion(self):
        import subprocess
        for service in ('clamav-daemon','masspanel-filebrowser','fail2ban','masspanel-firewall'):
            def run(args,**kwargs):
                if args==['systemctl','is-active','--quiet',service]: raise subprocess.CalledProcessError(3,args)
            with self.subTest(service=service),patch.object(finalize,'run',side_effect=run),patch.object(finalize,'check_mail') as mail:
                with self.assertRaises(subprocess.CalledProcessError): finalize.health()
                mail.assert_not_called()

class AutomaticIdentityTests(unittest.TestCase):
    def test_identity_persists_public_ip_and_form_settings_without_password(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            environment=root/'masspanel.env';environment.write_text('MASSPANEL_SECRET_KEY=existing-secret\nMASSPANEL_PUBLIC_IP=1.1.1.1\n');environment.chmod(0o640)
            database=root/'panel.db'
            with sqlite3.connect(database) as connection:
                connection.execute('CREATE TABLE panel_settings(setting_key TEXT PRIMARY KEY,setting_value TEXT,updated_at TEXT)')
            connect=sqlite3.connect
            with patch.dict(os.environ,{'MASSPANEL_'+key.upper():value for key,value in VALID.items()}), \
                 patch.object(finalize,'Path',side_effect=lambda value:root/Path(value).name), \
                 patch.object(finalize.sqlite3,'connect',side_effect=lambda _:connect(database)):
                finalize.identity();finalize.identity()
            self.assertEqual(environment.read_text().count('MASSPANEL_PUBLIC_IP='),1)
            self.assertIn('MASSPANEL_PUBLIC_IP=8.8.8.8',environment.read_text())
            self.assertIn('existing-secret',environment.read_text())
            self.assertEqual(environment.stat().st_mode&0o777,0o640)
            self.assertNotIn(VALID['admin_password'],environment.read_text())
            self.assertEqual(json.loads((root/'network.json').read_text()),{'public_ip':'8.8.8.8'})
            with sqlite3.connect(database) as connection:
                settings=dict(connection.execute('SELECT setting_key,setting_value FROM panel_settings'))
            self.assertEqual(settings['public_url'],'https://'+VALID['panel_host'])
            self.assertEqual(settings['mail_hostname'],VALID['mail_host'])
            self.assertEqual(settings['company_name'],VALID['panel_name'])
