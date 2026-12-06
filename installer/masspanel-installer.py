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

UI = Path(__file__).with_name('ui')
PAGE = (UI/'index.html').read_text().replace('{{STYLE}}',(UI/'theme.css').read_text()).replace('{{SCRIPT}}',(UI/'wizard.js').read_text())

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
