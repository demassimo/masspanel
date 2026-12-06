"""Bounded, pinned-address probes. No credentials, message sending or response bodies stored."""
import http.client
import ipaddress
import socket
import ssl
import smtplib
import time
from urllib.parse import urljoin, urlsplit
import dns.resolver
import dns.exception


def public_addresses(host):
    resolver=dns.resolver.Resolver();resolver.lifetime=3;resolver.timeout=2
    addresses=[]
    for kind in ('A','AAAA'):
        try: addresses.extend(str(r) for r in resolver.resolve(host,kind))
        except (dns.resolver.NoAnswer,dns.resolver.NXDOMAIN): pass
        except dns.exception.DNSException:
            if not addresses: raise ValueError('dns')
        if addresses: break # One address family per sample; not an exhaustive endpoint test.
    if not addresses: raise ValueError('dns')
    if any(not ipaddress.ip_address(address).is_global for address in addresses): raise ValueError('private')
    return addresses


def fetch_headers(host, address, scheme, path):
    connection=http.client.HTTPConnection(host,443 if scheme=='https' else 80,timeout=5)
    try:
        connection.sock=socket.create_connection((address,connection.port),timeout=5)
        days=None
        if scheme=='https':
            connection.sock=ssl.create_default_context().wrap_socket(connection.sock,server_hostname=host)
            days=int((ssl.cert_time_to_seconds(connection.sock.getpeercert()['notAfter'])-time.time())//86400)
        connection.request('GET',path,headers={'Host':host,'User-Agent':'MassPanel-Health/1.0','Connection':'close','Accept':'text/html'})
        response=connection.getresponse()
        return response.status,response.getheader('Location'),days
    finally: connection.close()


def website_probe(domain, https=False):
    started=time.monotonic(); url=('https://' if https else 'http://')+domain+'/'
    days=None
    try:
        for attempt in range(4):
            parsed=urlsplit(url)
            if parsed.hostname not in (domain,'www.'+domain) or parsed.username or parsed.password or parsed.port not in (None,80 if parsed.scheme=='http' else 443): raise ValueError('redirect')
            addresses=public_addresses(parsed.hostname)
            path=parsed.path or '/'
            if parsed.query:path+='?'+parsed.query
            if len(path)>2048 or any(ord(ch)<32 for ch in path): raise ValueError('redirect')
            status,location,certificate=fetch_headers(parsed.hostname,addresses[0],parsed.scheme,path)
            if certificate is not None: days=certificate
            detail=f'HTTP {status} from the website.'
            if status in (301,302,303,307,308) and location:
                target=urljoin(url,location);next_url=urlsplit(target)
                if next_url.scheme not in ('http','https') or (parsed.scheme=='https' and next_url.scheme=='http'): raise ValueError('redirect')
                if next_url.hostname not in (domain,'www.'+domain):
                    detail=f'HTTP {status}; external redirect destination was not checked.';break
                if attempt==3: raise ValueError('redirect')
                url=target;continue
            break
        return dict(state='up' if 200<=status<400 else 'down',code=status,latency_ms=round((time.monotonic()-started)*1000),cert_days=days,detail=detail)
    except ssl.SSLCertVerificationError:
        detail='HTTPS certificate validation failed. Check hostname, chain and expiry.'
    except ValueError as exc:
        detail={'dns':'Public DNS could not be resolved.','private':'Private or reserved addresses are not probed.','redirect':'Redirect loop, downgrade or unsupported redirect.'}.get(str(exc),'Invalid response or address.')
    except (OSError,ssl.SSLError,http.client.HTTPException): detail='Connection failed, timed out or returned an invalid HTTP response.'
    return dict(state='down',code=None,latency_ms=round((time.monotonic()-started)*1000),cert_days=days,detail=detail)


def mail_service_probe(host):
    results=[]
    if not host:return [dict(name='Mail identity',status='warning',detail='Set the mail hostname in Settings.')]
    for port in (25,587):
        try:
            with smtplib.SMTP(timeout=5) as smtp:
                code,banner=smtp.connect('127.0.0.1',port)
                if code!=220: raise ValueError('greeting')
                matches=banner.decode('ascii','replace').split()[0].rstrip('.').lower()==host.lower()
                smtp.ehlo();smtp._host=host;smtp.starttls(context=ssl.create_default_context());smtp.ehlo()
                days=int((ssl.cert_time_to_seconds(smtp.sock.getpeercert()['notAfter'])-time.time())//86400)
                results.append(dict(name=f'SMTP {port}',status='pass' if matches and days>14 else 'warning',detail=f'Certificate verified; expires in {days} days. '+('Greeting matches the mail hostname.' if matches else 'Greeting differs from the configured mail hostname.')))
        except Exception: results.append(dict(name=f'SMTP {port}',status='warning',detail='Local SMTP greeting or certificate-verified STARTTLS check failed.'))
    try:
        with socket.create_connection(('127.0.0.1',993),timeout=5) as raw:
            with ssl.create_default_context().wrap_socket(raw,server_hostname=host) as secure:
                if b'OK' not in secure.recv(1024):raise ValueError('greeting')
        results.append(dict(name='IMAP 993',status='pass',detail='IMAP greeting and hostname-verified TLS passed.'))
    except Exception:results.append(dict(name='IMAP 993',status='warning',detail='Local IMAP greeting or certificate validation failed.'))
    return results

if __name__=='__main__':
    import json,sys
    try:
        result=website_probe(sys.argv[2],sys.argv[3]=='https') if sys.argv[1]=='website' else mail_service_probe(sys.argv[2])
        print(json.dumps(result))
    except Exception:
        print(json.dumps({'state':'down','code':None,'latency_ms':None,'cert_days':None,'detail':'Probe failed safely.'}))
