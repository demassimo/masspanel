#!/usr/bin/env python3
"""Loopback-only, expiring-token first-boot wizard. Forward port 8080 over SSH."""
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from config import validate
from engine import install_server, redact
from preflight import inspect_host

TOKEN = os.environ.get('MASSPANEL_INSTALL_TOKEN', '')
EXPIRES_AT = int(os.environ.get('MASSPANEL_INSTALL_TOKEN_EXPIRES', '0'))
STAGE = Path(os.environ.get('MASSPANEL_INSTALL_STAGE', '/opt/masspanel-installer/stage'))
MARKER = Path('/etc/masspanel/installation-complete.json')
JOURNAL = Path('/var/lib/masspanel-installer/state.json')
state = {'phase':'ready','progress':0,'message':'Ready to configure this server.','log':[],'panel_url':''}
guard = threading.Lock()
ALLOWED_HOSTS = {'127.0.0.1:8080','localhost:8080'}
ALLOWED_ORIGINS = {'http://'+host for host in ALLOWED_HOSTS}

PAGE = r'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Install MassPanel</title><style>
*{box-sizing:border-box}body{margin:0;font:14px Inter,system-ui,sans-serif;color:#17243a;background:#f3f6fa}.shell{max-width:1080px;margin:45px auto;padding:0 20px}.brand{display:flex;align-items:center;gap:12px;margin-bottom:26px}.logo{display:grid;place-items:center;width:42px;height:42px;border-radius:10px;background:#1677ff;color:#fff;font-size:22px;font-weight:800}.brand h1{margin:0;font-size:22px}.brand p{margin:3px 0;color:#6c788a}.card{background:#fff;border:1px solid #d9e1eb;border-radius:12px;box-shadow:0 18px 50px #1028460b;overflow:hidden}.steps{display:grid;grid-template-columns:repeat(4,1fr);border-bottom:1px solid #e1e6ed}.steps span{padding:17px;text-align:center;color:#748095;font-size:12px}.steps span:first-child{color:#1677ff;font-weight:750;border-bottom:2px solid #1677ff}.content{padding:30px}.intro{display:flex;justify-content:space-between;gap:25px;margin-bottom:25px}.intro h2{font-size:26px;margin:0 0 7px}.intro p{color:#667386;margin:0;line-height:1.55}.badge{align-self:start;background:#eaf4ff;color:#1267d6;padding:8px 11px;border-radius:7px;font-weight:700;font-size:11px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}label{display:grid;gap:7px;font-size:11px;font-weight:750;color:#40506a}input{height:44px;border:1px solid #cbd5e2;border-radius:7px;padding:0 12px;font:14px system-ui;outline:none}input:focus{border-color:#1677ff;box-shadow:0 0 0 3px #1677ff17}.wide{grid-column:1/-1}.check{display:flex;gap:10px;align-items:flex-start;padding:13px;border:1px solid #dce4ee;border-radius:7px}.check input{height:auto;margin-top:2px}.check span{font-size:12px;font-weight:600}.check small{display:block;color:#748095;font-weight:400;margin-top:3px}.actions{display:flex;justify-content:flex-end;border-top:1px solid #e2e7ed;margin:26px -30px -30px;padding:20px 30px}.primary{height:44px;border:0;border-radius:7px;background:#1677ff;color:white;padding:0 22px;font-weight:750;cursor:pointer}.primary:disabled{opacity:.5}.status{display:none}.status.show{display:block}.form.hide{display:none}.bar{height:9px;background:#e7edf5;border-radius:6px;overflow:hidden;margin:25px 0}.bar i{display:block;height:100%;width:0;background:#1677ff;transition:.4s}.log{height:300px;overflow:auto;background:#0c1828;color:#b9c8da;border-radius:8px;padding:15px;font:12px/1.6 ui-monospace,Consolas,monospace;white-space:pre-wrap}.finish{display:none;padding:18px;background:#eaf9f0;color:#177344;border-radius:8px;margin-top:18px}.error{display:none;padding:12px;background:#fff0f0;color:#a52222;border-radius:7px;margin-top:14px}@media(max-width:700px){.grid,.steps{grid-template-columns:1fr}.steps span:not(:first-child){display:none}.intro{display:grid}}
</style></head><body><main class="shell"><div class="brand"><div class="logo">M</div><div><h1>MassPanel</h1><p>Secure first-time server configuration</p></div></div><section class="card"><div class="steps"><span>1. Server details</span><span>2. Install services</span><span>3. Issue certificates</span><span>4. Open panel</span></div><div class="content"><div class="form" id="form"><div class="intro"><div><h2>Set up your hosting server</h2><p>This installs the panel, website stack, DNS, Grommunio groupware, mail security, firewall and management tools.</p></div><div class="badge">Checked server profile</div></div><form id="setup"><div class="grid"><label class="wide">Server public IPv4 address<input name="public_ip" placeholder="Your public IPv4 address" required></label><label>Panel hostname<input name="panel_host" placeholder="panel.example.com" required></label><label>Mail hostname<input name="mail_host" placeholder="mail.example.com" required></label><label>Administrator username<input name="admin_user" value="admin" required></label><label>Administrator password<input name="admin_password" type="password" minlength="16" required autocomplete="new-password"></label><label>Confirm password<input name="confirm_password" type="password" minlength="16" required></label><label>Let's Encrypt email<input name="cert_email" type="email" placeholder="owner@example.com" required></label><label class="wide">Company / panel name<input name="panel_name" value="MassPanel" maxlength="80" required></label><label class="check wide"><input name="confirm_dns" type="checkbox" required><span>I have pointed both hostnames to this server's public IP.<small>The installer tests DNS before requesting certificates. Your mail hostname should also have a matching PTR record.</small></span></label></div><div class="error" id="error"></div><div class="actions"><button class="primary">Install everything</button></div></form></div><div class="status" id="status"><div class="intro"><div><h2 id="title">Installing MassPanel</h2><p id="message">Preparing the server…</p></div><div class="badge" id="percent">0%</div></div><div class="bar"><i id="bar"></i></div><div class="log" id="log"></div><div class="finish" id="finish">Installation complete. <a id="open" href="#">Open MassPanel</a></div><div class="error" id="failed"></div></div></div></section></main><script>
const fragment=new URLSearchParams(location.hash.slice(1));
const token=fragment.get('token')||sessionStorage.getItem('masspanelSetupToken')||'';
if(token)sessionStorage.setItem('masspanelSetupToken',token);
history.replaceState(null,'',location.pathname);
const headers={'content-type':'application/json','authorization':'Bearer '+token};
const form=document.querySelector('#setup'),err=document.querySelector('#error');
function showStatus(){document.querySelector('#form').classList.add('hide');document.querySelector('#status').classList.add('show')}
form.onsubmit=async e=>{e.preventDefault();err.style.display='none';const data=Object.fromEntries(new FormData(form));if(data.admin_password!==data.confirm_password){err.textContent='Passwords do not match.';err.style.display='block';return}try{const r=await fetch('/api/start',{method:'POST',headers,body:JSON.stringify(data)}),j=await r.json();if(!r.ok)throw Error(j.error);form.reset();showStatus();poll()}catch(x){err.textContent=x.message;err.style.display='block'}};
async function poll(){try{const r=await fetch('/api/status',{headers,cache:'no-store'});if(!r.ok)throw Error('Setup token expired or service unavailable. Check installer status on the server.');const s=await r.json();if(s.phase==='ready')return;showStatus();document.querySelector('#message').textContent=s.message||s.phase;document.querySelector('#percent').textContent=s.progress+'%';document.querySelector('#bar').style.width=s.progress+'%';document.querySelector('#log').textContent=(s.log||[]).join('\n');document.querySelector('#log').scrollTop=999999;if(s.phase==='complete'){document.querySelector('#finish').style.display='block';document.querySelector('#open').href=s.panel_url;sessionStorage.removeItem('masspanelSetupToken');return}if(s.phase==='failed'){const f=document.querySelector('#failed');f.textContent=s.message;f.style.display='block';return}}catch(e){err.textContent=e.message;err.style.display='block';return}setTimeout(poll,1500)}
if(!token){err.textContent='Open the SSH-tunnel setup URL printed by the server.';err.style.display='block';form.querySelector('button').disabled=true}else{poll()}
</script></body></html>'''

def run_install(data):
    def emit(line):
        clean = redact(line,[data['admin_password'],TOKEN])
        with guard:
            if clean.startswith('PROGRESS:'):
                _,progress,message = clean.split(':',2)
                state.update(progress=int(progress),message=message)
            elif clean: state['log']=(state['log']+[clean[-1000:]])[-250:]
    try:
        install_server(data,STAGE,emit)
        with guard: state.update(phase='complete',progress=100,message='MassPanel is ready.',panel_url='https://'+data['panel_host'])
    except Exception as exc:
        with guard: state.update(phase='failed',message=redact(str(exc),[data['admin_password'],TOKEN]))


def start_worker(data):
    threading.Thread(target=run_install,args=(data,),daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def send(self,code,body,content_type='application/json'):
        raw=body.encode(); self.send_response(code)
        for key,value in {'Content-Type':content_type,'Content-Length':str(len(raw)),
                          'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
                          'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY',
                          'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"}.items():
            self.send_header(key,value)
        self.end_headers(); self.wfile.write(raw)

    def authorized(self):
        supplied=self.headers.get('Authorization','').removeprefix('Bearer ')
        return bool(TOKEN and time.time()<EXPIRES_AT and secrets.compare_digest(supplied.encode(),TOKEN.encode()))

    def host_allowed(self):
        return self.headers.get('Host') in ALLOWED_HOSTS

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def do_GET(self):
        if not self.host_allowed(): return self.send(403,json.dumps({'error':'Use the localhost SSH tunnel URL.'}))
        path=urlparse(self.path).path
        if path=='/': return self.send(200,PAGE,'text/html; charset=utf-8')
        if path=='/api/status' and self.authorized():
            with guard: payload=json.dumps(state)
            return self.send(200,payload)
        return self.send(403,json.dumps({'error':'Invalid or expired setup token.'}))

    def do_POST(self):
        if not self.host_allowed() or self.headers.get('Origin') not in ALLOWED_ORIGINS:
            return self.send(403,json.dumps({'error':'Invalid setup origin.'}))
        if self.path!='/api/start': return self.send(404,json.dumps({'error':'Not found.'}))
        if not self.authorized(): return self.send(403,json.dumps({'error':'Invalid or expired setup token.'}))
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=8192 or self.headers.get_content_type()!='application/json': raise ValueError('Invalid request size or content type.')
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict): raise ValueError('Request must be an object.')
            if data.get('confirm_dns') not in ('on',True): raise ValueError('Confirm DNS before starting.')
            if data.get('admin_password')!=data.get('confirm_password'): raise ValueError('Passwords do not match.')
            data=validate(data)
        except (ValueError,TypeError) as exc:
            return self.send(400,json.dumps({'error':str(exc)}))
        with guard:
            if MARKER.exists() or JOURNAL.exists() or state['phase']!='ready':
                return self.send(409,json.dumps({'error':'Setup has already started. Inspect the persistent installer status; do not overwrite an existing installation.'}))
            result=inspect_host()
            if not result['ok']:
                return self.send(400,json.dumps({'error':'; '.join(c['message'] for c in result['checks'] if not c['ok'])}))
            state.update(phase='running',progress=1,message='Checking DNS and saving recovery configuration…')
            start_worker(data)
        return self.send(202,json.dumps({'ok':True}))

    def log_message(self,*_): pass


if __name__=='__main__':
    if len(TOKEN)<32 or EXPIRES_AT<=time.time(): raise SystemExit('Missing or expired setup token; restart setup on the server.')
    if JOURNAL.exists():
        previous=json.loads(JOURNAL.read_text())
        state.update(phase='complete' if previous['phase']=='complete' else 'failed',
                     progress=100 if previous['phase']=='complete' else 0,
                     panel_url=previous.get('panel_url',''),
                     message='Installation '+previous['phase']+'. Inspect the persistent status and protected log before further changes.')
    ThreadingHTTPServer(('127.0.0.1',8080),Handler).serve_forever()
