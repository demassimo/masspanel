"""Validated installer input shared by CLI and browser; never interpreted as shell."""
import ipaddress
import os
import re
import stat
from pathlib import Path

HOST = re.compile(r'^(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$')
USER = re.compile(r'^[a-z][a-z0-9_-]{2,31}$')
EMAIL = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
FIELDS = ('panel_host', 'mail_host', 'admin_user', 'admin_password', 'cert_email', 'panel_name', 'public_ip')


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('Configuration must be an object.')
    result = {}
    for key in FIELDS:
        value = data.get(key, '')
        if not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError('Invalid value for '+key)
        result[key] = value if key == 'admin_password' else value.strip()
    for key in ('panel_host', 'mail_host'):
        result[key] = result[key].lower().rstrip('.')
        if not HOST.fullmatch(result[key]): raise ValueError('Enter a valid '+key)
    if result['panel_host'] == result['mail_host']: raise ValueError('Panel and mail hostnames must differ.')
    if not USER.fullmatch(result['admin_user']) or result['admin_user'] in {'root', 'masspanel'}:
        raise ValueError('Choose a nonreserved administrator username.')
    if not 16 <= len(result['admin_password']) <= 256: raise ValueError('Administrator password must contain 16–256 characters.')
    if not EMAIL.fullmatch(result['cert_email']) or len(result['cert_email']) > 254: raise ValueError('Invalid certificate email.')
    if not 1 <= len(result['panel_name']) <= 80: raise ValueError('Panel name must contain 1–80 characters.')
    if not result['public_ip'] or not ipaddress.IPv4Address(result['public_ip']).is_global:
        raise ValueError('Enter the server public IPv4 address; NAT servers must use their public address.')
    return result


def read_password(path):
    path = Path(path)
    fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError('Password file must be owned by the invoking user and mode 0600 or stricter.')
        return stream.read(1025).rstrip('\r\n')
