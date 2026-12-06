#!/usr/bin/env python3
"""Download only the reviewed, SHA-256 pinned installer artifacts."""
import argparse
import hashlib
import json
from pathlib import Path
import ssl
import urllib.request
from urllib.parse import urlsplit

CATALOG=Path(__file__).with_name('artifacts.json')

class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if urlsplit(newurl).scheme!='https':raise ValueError('Insecure artifact redirect.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def download(name,target):
    record=json.loads(CATALOG.read_text())[name]
    if urlsplit(record['url']).scheme!='https':raise ValueError('Artifact URL must use HTTPS.')
    target=Path(target)
    opener=urllib.request.build_opener(HTTPSRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    request=urllib.request.Request(record['url'],headers={'User-Agent':'MassPanel-Installer'})
    bundled = record.get('bundled')
    if bundled is not None and (not isinstance(bundled,str) or Path(bundled).name != bundled):
        raise ValueError('Invalid bundled artifact name.')
    digest=hashlib.sha256();total=0
    # Exclusive creation prevents following an existing file/symlink. Callers
    # supply a fresh private staging directory and install only after success.
    with target.open('xb') as output:
        try:
            with ((CATALOG.parent/'artifacts'/bundled).open('rb') if bundled else opener.open(request,timeout=60)) as response:
                while chunk:=response.read(1024*1024):
                    total+=len(chunk)
                    if total>record['max_bytes']:raise ValueError('Artifact exceeds the allowed size.')
                    digest.update(chunk);output.write(chunk)
            if digest.hexdigest()!=record['sha256']:raise ValueError('Artifact checksum mismatch: '+name)
        except BaseException:
            target.unlink(missing_ok=True);raise
    return record['version']


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('artifact',choices=['adminneo','filebrowser','wp-cli','nextcloud','joomla']);p.add_argument('output',type=Path)
    a=p.parse_args();print(download(a.artifact,a.output))
