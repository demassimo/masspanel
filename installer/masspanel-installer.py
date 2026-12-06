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

PAGE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Install MassPanel</title><style>
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;font:14px Inter,system-ui,sans-serif;color:#17243a;background:#f3f6fa}.shell{max-width:1080px;margin:45px auto;padding:0 20px}.brand{display:flex;align-items:center;gap:12px;margin-bottom:26px}.logo{display:grid;place-items:center;width:42px;height:42px;border-radius:10px;background:#1677ff;color:#fff;font-size:22px;font-weight:800}.brand h1{margin:0;font-size:22px}.brand p{margin:3px 0;color:#6c788a}.card{background:#fff;border:1px solid #d9e1eb;border-radius:12px;box-shadow:0 18px 50px #1028460b;overflow:hidden}.steps{position:relative;display:grid;grid-template-columns:repeat(4,1fr);list-style:none;padding:0;margin:0;border-bottom:1px solid #e1e6ed;--step:0}.steps:after{content:"";position:absolute;bottom:0;left:0;width:25%;height:3px;background:#1677ff;transform:translateX(calc(var(--step)*100%));transition:transform .3s ease}.steps li{padding:18px 10px;text-align:center;color:#748095;font-size:12px;transition:color .3s,background .3s}.steps .active{color:#1267d6;font-weight:750;background:#f4f9ff}.steps .done{color:#177344}.steps .failed{color:#a52222;background:#fff0f0}.steps.has-failed:after{background:#a52222}.content{padding:30px}.intro{display:flex;justify-content:space-between;gap:25px;margin-bottom:25px}.intro h2{font-size:26px;margin:0 0 7px}.intro p{color:#667386;margin:0;line-height:1.55}.badge{align-self:start;background:#eaf4ff;color:#1267d6;padding:8px 11px;border-radius:7px;font-weight:700;font-size:11px;white-space:nowrap}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}label{display:grid;gap:7px;font-size:12px;font-weight:750;color:#40506a}input{min-width:0;width:100%;height:44px;border:1px solid #cbd5e2;border-radius:7px;padding:0 12px;font:14px system-ui;outline:none}input:focus{border-color:#1677ff;box-shadow:0 0 0 3px #1677ff17}.wide{grid-column:1/-1}.check{display:flex;gap:10px;align-items:flex-start;padding:13px;border:1px solid #dce4ee;border-radius:7px}.check input{height:auto;width:auto;margin-top:2px}.check span{font-size:12px;font-weight:600}.check small{display:block;color:#748095;font-weight:400;margin-top:3px;line-height:1.5}.actions{display:flex;justify-content:space-between;gap:12px;border-top:1px solid #e2e7ed;margin:26px -30px -30px;padding:20px 30px}.actions .forward{margin-left:auto}.primary,.secondary{display:inline-flex;align-items:center;justify-content:center;min-height:44px;border:0;border-radius:7px;background:#1677ff;color:white;padding:0 22px;font:750 14px system-ui;cursor:pointer;text-decoration:none}.secondary{background:#fff;color:#40506a;border:1px solid #cbd5e2}button:disabled{opacity:.5;cursor:wait}button:focus-visible,a:focus-visible{outline:3px solid #82b6ff;outline-offset:3px}.review{margin:0 0 24px;border:1px solid #dce4ee;border-radius:8px;padding:4px 18px}.review div{display:grid;grid-template-columns:180px 1fr;gap:15px;padding:12px 0;border-bottom:1px solid #e8edf3}.review div:last-child{border:0}.review dt{color:#667386}.review dd{margin:0;font-weight:600;overflow-wrap:anywhere}.note{line-height:1.6;color:#667386}.bar{height:9px;background:#e7edf5;border-radius:6px;overflow:hidden;margin:25px 0}.bar i{display:block;height:100%;width:0;background:#1677ff;transition:width .4s}.log{height:300px;overflow:auto;background:#0c1828;color:#b9c8da;border-radius:8px;padding:15px;font:12px/1.6 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}.finish{padding:18px;background:#eaf9f0;color:#177344;border-radius:8px;margin-top:18px}.finish p{margin:0 0 15px}.error{padding:12px;background:#fff0f0;color:#a52222;border-radius:7px;margin-top:14px;overflow-wrap:anywhere}@media(max-width:700px){.shell{margin:22px auto;padding:0 12px}.content{padding:20px}.grid{grid-template-columns:1fr}.steps li{font-size:11px;padding:15px 5px}.intro{display:grid;gap:12px}.intro h2{font-size:23px}.actions{margin:24px -20px -20px;padding:18px 20px}.review div{grid-template-columns:1fr;gap:4px}.brand h1{font-size:20px}}@media(prefers-reduced-motion:reduce){.steps:after,.steps li,.bar i{transition:none}}
</style></head><body><main class="shell">
<div class="brand"><div class="logo">M</div><div><h1>MassPanel</h1><p>Secure first-time server configuration</p></div></div>
<section class="card"><ol class="steps" aria-label="Setup progress"><li class="active" aria-current="step">1. Server details</li><li>2. Administrator</li><li>3. Review</li><li>4. Install</li></ol>
<div class="content"><div id="form"><form id="setup" novalidate>
<section data-page="0" aria-labelledby="server-title"><div class="intro"><div><h2 id="server-title" tabindex="-1">Server details</h2><p>Choose the addresses for your panel and mail server.</p></div><div class="badge">Step 1 of 4</div></div>
<div class="grid"><label class="wide">Server public IPv4 address<input name="public_ip" placeholder="Your public IPv4 address" required></label><label>Panel hostname<input name="panel_host" placeholder="panel.example.com" required></label><label>Mail hostname<input name="mail_host" placeholder="mail.example.com" required></label><label class="wide">Company / panel name<input name="panel_name" value="MassPanel" maxlength="80" required></label></div>
</section>
<section data-page="1" aria-labelledby="admin-title" hidden><div class="intro"><div><h2 id="admin-title" tabindex="-1">Administrator account</h2><p>Create your panel login and choose the contact email for certificates.</p></div><div class="badge">Step 2 of 4</div></div>
<div class="grid"><label>Administrator username<input name="admin_user" value="admin" required autocomplete="username"></label><label>Let's Encrypt email<input name="cert_email" type="email" placeholder="owner@example.com" required></label><label>Administrator password<input name="admin_password" type="password" minlength="16" required autocomplete="new-password"></label><label>Confirm password<input name="confirm_password" type="password" minlength="16" required autocomplete="new-password"></label></div><p class="note">Use at least 16 characters. Keep this password safe for your first login.</p>
</section>
<section data-page="2" aria-labelledby="review-title" hidden><div class="intro"><div><h2 id="review-title" tabindex="-1">Review and install</h2><p>Check your details. Nothing is installed until you press Install everything.</p></div><div class="badge">Step 3 of 4</div></div>
<dl class="review"><div><dt>Public IPv4 address</dt><dd data-review="public_ip"></dd></div><div><dt>Panel hostname</dt><dd data-review="panel_host"></dd></div><div><dt>Mail hostname</dt><dd data-review="mail_host"></dd></div><div><dt>Panel name</dt><dd data-review="panel_name"></dd></div><div><dt>Administrator</dt><dd data-review="admin_user"></dd></div><div><dt>Certificate email</dt><dd data-review="cert_email"></dd></div><div><dt>Password</dt><dd>Set — hidden for your security</dd></div></dl>
<p class="note">This installs the panel, website stack, DNS, Grommunio groupware, mail security, firewall and management tools.</p>
<label class="check"><input name="confirm_dns" type="checkbox" required><span>I have pointed both hostnames to this server's public IP.<small>The installer tests DNS before requesting certificates. Your mail hostname should also have a matching PTR record.</small></span></label>
</section>
<div class="error" id="error" role="alert" hidden></div><div class="actions"><button type="button" class="secondary" id="back" hidden>Back</button><button type="button" class="primary forward" id="next">Next</button><button type="submit" class="primary forward" id="install" hidden>Install everything</button></div>
</form></div>
<div id="status" hidden><div class="intro"><div><h2 id="title" tabindex="-1">Installing MassPanel</h2><p id="message" role="status">Preparing the server…</p></div><div class="badge" id="percent">0%</div></div><div class="bar" role="progressbar" aria-label="Installation progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><i id="bar"></i></div><div class="log" id="log" aria-label="Installation log"></div><div class="finish" id="finish" hidden><p>Installation complete. Your panel is ready.</p><a class="primary" id="open" href="#">Open MassPanel</a></div><div class="error" id="failed" role="alert" hidden></div></div>
</div></section></main><script>
const fragment=new URLSearchParams(location.hash.slice(1));
const token=fragment.get('token')||sessionStorage.getItem('masspanelSetupToken')||'';
if(token)sessionStorage.setItem('masspanelSetupToken',token);
history.replaceState(null,'',location.pathname);
const headers={'content-type':'application/json','authorization':'Bearer '+token};
const $=selector=>document.querySelector(selector);
const form=$('#setup'),err=$('#error'),pages=[...document.querySelectorAll('[data-page]')];
let pageIndex=0,submitting=false,installing=false;
function setStep(index,phase=''){
  const steps=$('.steps');steps.style.setProperty('--step',index);steps.classList.toggle('has-failed',phase==='failed');
  [...steps.children].forEach((step,i)=>{
    step.classList.toggle('active',i===index);step.classList.toggle('done',i<index||phase==='complete');step.classList.toggle('failed',i===index&&phase==='failed');
    if(i===index)step.setAttribute('aria-current','step');else step.removeAttribute('aria-current');
  });
  steps.children[3].textContent=phase==='complete'?'4. Complete':phase==='failed'?'4. Needs attention':'4. Install';
}
function showPage(index,focus=true){
  pageIndex=index;pages.forEach((page,i)=>page.hidden=i!==index);setStep(index);err.hidden=true;
  $('#back').hidden=index===0;$('#next').hidden=index===2;$('#install').hidden=index!==2;
  if(index===2)document.querySelectorAll('[data-review]').forEach(el=>el.textContent=form.elements[el.dataset.review].value);
  if(focus)pages[index].querySelector('h2').focus();
}
function validPage(index){
  const password=form.elements.admin_password,confirm=form.elements.confirm_password;
  confirm.setCustomValidity(password.value===confirm.value?'':'Passwords do not match.');
  for(const input of pages[index].querySelectorAll('input'))if(!input.checkValidity()){
    showPage(index,false);input.reportValidity();return false;
  }
  return true;
}
function next(){if(token&&!submitting&&!installing&&validPage(pageIndex))showPage(Math.min(pageIndex+1,2));}
$('#next').onclick=next;
$('#back').onclick=()=>{if(!submitting&&!installing)showPage(Math.max(pageIndex-1,0));};
function showError(message){const target=installing?$('#failed'):err;target.textContent=message;target.hidden=false;}
function showStatus(){
  if(!installing){installing=true;$('#form').hidden=true;$('#status').hidden=false;$('#title').focus();}
  setStep(3);
}
form.onsubmit=async e=>{
  e.preventDefault();if(!token||submitting||installing)return;
  if(pageIndex<2){next();return;}
  for(let i=0;i<pages.length;i++)if(!validPage(i))return;
  err.hidden=true;submitting=true;form.querySelectorAll('button').forEach(b=>b.disabled=true);$('#install').textContent='Starting…';
  const data=Object.fromEntries(new FormData(form));
  try{
    const r=await fetch('/api/start',{method:'POST',headers,body:JSON.stringify(data)}),j=await r.json();
    if(!r.ok)throw Error(j.error||'Unable to start installation.');
    form.reset();showStatus();poll();
  }catch(x){showError(x.message);}finally{
    submitting=false;if(!installing){form.querySelectorAll('button').forEach(b=>b.disabled=false);$('#install').textContent='Install everything';}
  }
};
const messages={core:'Installing the panel and core services…',web:'Installing website and database services…',dns:'Configuring DNS…',mail:'Installing Grommunio mail and groupware…',tools:'Installing hosting tools…','mail-security':'Configuring mail security…',security:'Configuring the firewall and server protection…',identity:'Applying your server details…',certificates:'Issuing panel and mail certificates…',health:'Checking the installed services…'};
async function poll(){
  try{
    const r=await fetch('/api/status',{headers,cache:'no-store'});
    if(!r.ok)throw Error('Setup token expired or service unavailable. Check installer status on the server.');
    const s=await r.json();if(s.phase==='ready')return;
    showStatus();setStep(3,s.phase);$('#message').textContent=messages[s.message]||s.message||s.phase;
    const progress=Math.max(0,Math.min(100,Number(s.progress)||0));
    $('#percent').textContent=progress+'%';$('#bar').style.width=progress+'%';$('.bar').setAttribute('aria-valuenow',progress);
    $('#log').textContent=(s.log||[]).join('\n');$('#log').scrollTop=$('#log').scrollHeight;
    if(s.phase==='complete'){$('#title').textContent='MassPanel is ready';$('#finish').hidden=false;$('#open').href=s.panel_url;sessionStorage.removeItem('masspanelSetupToken');return;}
    if(s.phase==='failed'){$('#title').textContent='Installation needs attention';showError(s.message);return;}
  }catch(e){showError(e.message);return;}
  setTimeout(poll,1500);
}
if(!token){showError('Open the SSH-tunnel setup URL printed by the server.');form.querySelectorAll('button').forEach(b=>b.disabled=true);}else{poll();}
</script></body></html>
'''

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
