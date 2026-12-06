"""A one-time POST handoff with a nonce-bound script and exact form destination."""
import html
import secrets
from flask import Response


def wordpress_handoff(domain, token):
    nonce = secrets.token_urlsafe(24)
    destination = 'https://' + domain
    policy = ("default-src 'none'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
              f"form-action {destination}; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'")
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="referrer" content="no-referrer"><meta name="viewport" content="width=device-width">
<title>Opening WordPress</title><style nonce="{nonce}">
body{{font:16px system-ui;background:#f4f7fb;color:#142338;display:grid;place-items:center;min-height:90vh}}
main{{background:white;padding:2rem;border-radius:1rem;max-width:28rem}}button{{padding:.7rem 1rem;cursor:pointer}}
</style></head><body><main><h1>Opening WordPress securely</h1>
<p>Continue to {html.escape(domain)} using your existing administrator account.</p>
<form id="handoff" method="post" action="{html.escape(destination, quote=True)}/?masspanel_impersonate=1">
<input type="hidden" name="token" value="{html.escape(token, quote=True)}">
<button type="submit">Continue to WordPress</button></form>
<script nonce="{nonce}">document.getElementById('handoff').requestSubmit();</script></main></body></html>'''
    return Response(page, content_type='text/html; charset=utf-8', headers={
        'Content-Security-Policy': policy, 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer'})
