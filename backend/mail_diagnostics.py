"""DNS configuration diagnostics, not an inbox-delivery or sender-authentication verdict."""
import base64
import ipaddress
import re
import shlex
from cryptography.hazmat.primitives.serialization import load_der_public_key
from cryptography.hazmat.primitives.asymmetric import rsa


def txt_records(value):
    if value is None:return None
    records=[]
    for line in value.splitlines():
        try:records.append(''.join(shlex.split(line)) if line.startswith('"') else line)
        except ValueError:records.append(line)
    return records

def tags(value):return dict((k.strip().lower(),v.strip()) for part in value.split(';') if '=' in part for k,v in [part.split('=',1)])

def diagnose(domain,hostname,query,selector=None):
    checks=[]
    def add(name,status,detail,action):checks.append(dict(name=name,status=status,detail=detail,action=action))
    mx=query(domain,'MX');records=(mx or '').splitlines()
    valid=[r for r in records if re.fullmatch(r'\d+\s+[A-Za-z0-9.-]+\.?',r)]
    null=any(r.split()[-1]=='.' for r in valid)
    add('MX','unknown' if mx is None else 'warning' if not valid or null else 'pass',
        'DNS lookup unavailable.' if mx is None else 'Null MX: this domain declares it does not receive email.' if null else 'Mail exchangers published; their delivery paths are not tested.' if valid else 'No valid MX record found.',
        'Publish MX records for the intended receiving service; remove null MX if this domain should receive mail.')
    txt=txt_records(query(domain,'TXT'));spf=[r for r in (txt or []) if re.match(r'^v=spf1(?:\s|$)',r,re.I)]
    safe=len(spf)==1 and not re.search(r'(?:^|\s)\+?all(?:\s|$)',spf[0])
    add('SPF','unknown' if txt is None else 'pass' if safe else 'warning',
        'DNS lookup unavailable.' if txt is None else 'Exactly one SPF record found; include chains and sender authorization are not evaluated.' if safe else 'SPF is missing, duplicated, or permits all senders.',
        'Publish one SPF record covering every legitimate sender; avoid +all. This check does not evaluate SPF mechanisms.')
    dmarc=txt_records(query('_dmarc.'+domain,'TXT'));policies=[r for r in (dmarc or []) if r.upper().startswith('V=DMARC1')]
    policy=tags(policies[0]).get('p') if len(policies)==1 else None
    valid_policy=policy in ('none','quarantine','reject')
    add('DMARC','unknown' if dmarc is None else 'pass' if valid_policy else 'warning',
        'DNS lookup unavailable.' if dmarc is None else f'One DMARC record found: p={policy}. Message alignment has not been tested.' if valid_policy else 'DMARC is missing, duplicated, or lacks a valid policy.',
        'Publish a valid DMARC policy; verify legitimate SPF/DKIM alignment before enforcing quarantine or reject.')
    selectors=[selector] if selector else ['mail','x','default']
    found=False;unknown=False
    for name in selectors:
        records=txt_records(query(name+'._domainkey.'+domain,'TXT'));unknown |= records is None
        keys=[r for r in (records or []) if 'p' in tags(r)]
        if not keys:continue
        found=True;status='warning';detail='Duplicated, revoked or unsupported DKIM public key.'
        if len(keys)==1:
            data=tags(keys[0]);key=data.get('p','');kind=data.get('k','rsa').lower()
            try:
                if data.get('v','DKIM1')!='DKIM1':raise ValueError('key version')
                raw=base64.b64decode(re.sub(r'\s','',key),validate=True)
                if kind=='rsa':
                    parsed=load_der_public_key(raw)
                    if not isinstance(parsed,rsa.RSAPublicKey):raise ValueError('key type')
                    status='pass' if parsed.key_size>=2048 else 'warning';detail=f'RSA public key: {parsed.key_size} bits. Signing and message alignment are not verified.'
                elif kind=='ed25519' and len(raw)==32:status='pass';detail='Ed25519 public key published. Signing and message alignment are not verified.'
            except (ValueError,TypeError):pass
        add('DKIM · '+name,status,detail,'Confirm this selector is actually used by your mail signer. Replace invalid or undersized keys without interrupting existing signatures.')
    if not found:add('DKIM','unknown' if unknown else 'warning','No usable key record found at selectors '+', '.join(selectors)+'.','Enter the selector used by your mail signer; a different selector may be configured.')
    if hostname:
        addresses=query(hostname,'A');ips=[]
        for value in (addresses or '').splitlines()[:2]:
            try:ips.append(ipaddress.ip_address(value))
            except ValueError:pass
        add('Mail hostname','unknown' if addresses is None else 'pass' if ips else 'warning','IPv4 address published.' if ips else 'Mail hostname IPv4 lookup unavailable or empty.','Publish an unproxied A record pointing to the mail server.')
        for address in ips:
            reverse=query(address.reverse_pointer,'PTR')
            match=hostname.rstrip('.').lower() in [r.rstrip('.').lower() for r in (reverse or '').splitlines()]
            add('Reverse DNS','unknown' if reverse is None else 'pass' if match else 'warning','Forward and reverse DNS match the configured mail hostname.' if match else 'PTR does not match the configured mail hostname.','Set PTR at the IP provider and align the SMTP identity; DNS propagation may take time.')
    return checks
