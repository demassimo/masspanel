#!/usr/bin/env python3
"""Sign a verified source-inclusive release for the independent updater.

The signing key stays outside the release; output is local until explicitly
published by an operator. Use the already trusted Ed25519 key for live releases.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tarfile
import tempfile
from urllib.parse import urlsplit
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'installer'))
from release import verify_release

VERSION=re.compile(r'^[0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[0-9]+)?(?:-[a-z0-9.-]+)?$')


def build(package,private_key,base_url,channel,output):
    package=Path(package).resolve(strict=True);private_key=Path(private_key)
    info=private_key.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid!=os.geteuid():
        raise ValueError('Signing key must be a private regular file owned by the current user (mode 0600).')
    if private_key.resolve().is_relative_to(package):
        raise ValueError('Keep the signing key outside the release directory.')
    key=load_pem_private_key(private_key.read_bytes(),password=None)
    if not isinstance(key,Ed25519PrivateKey):raise ValueError('Use an Ed25519 signing key.')
    verify_release(package)
    version=(package/'VERSION').read_text().strip()
    if not VERSION.fullmatch(version):raise ValueError('Invalid release version.')
    if channel not in {'beta','stable'}:raise ValueError('Invalid release channel.')
    if channel=='stable' and '-' in version:raise ValueError('A prerelease cannot be published on the stable channel.')
    url=urlsplit(base_url)
    if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError('Use an HTTPS release directory URL without credentials, query or fragment.')
    inventory=json.loads((package/'release-manifest.json').read_text())
    output=Path(output)
    if output.resolve().is_relative_to(package):raise ValueError('Output must be outside the release directory.')
    output.mkdir(parents=True,exist_ok=True)
    filename=f'masspanel-{version}.tar.gz'
    if (output/filename).exists() or (output/'manifest.json').exists():raise ValueError('Release output already exists; choose a new directory.')
    with tempfile.TemporaryDirectory(prefix='.sign-',dir=output) as folder:
        artifact=Path(folder)/filename
        with tarfile.open(artifact,'w:gz') as archive:
            for name in sorted([*inventory['files'],'release-manifest.json']):
                path=package/name
                # The release verifier rejects links; normalize ownership and
                # retain executable bits without inheriting privileged modes.
                entry=archive.gettarinfo(str(path),arcname=name);entry.uid=entry.gid=0;entry.uname=entry.gname='root';entry.mode &= 0o755
                with path.open('rb') as source:archive.addfile(entry,source)
        with artifact.open('rb') as stream: digest=hashlib.file_digest(stream,'sha256').hexdigest()
        manifest={'schema':1,'channel':channel,'version':version,'minimum_updater_version':'1.0.0',
            'artifact':{'url':base_url.rstrip('/')+'/'+filename,'sha256':digest,'size':artifact.stat().st_size},
            'source_commit':inventory['source_commit']}
        canonical=json.dumps(manifest,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
        manifest['signature']={'algorithm':'ed25519','value':base64.b64encode(key.sign(canonical)).decode()}
        signed=Path(folder)/'manifest.json';signed.write_text(json.dumps(manifest,indent=2)+'\n')
        artifact.chmod(0o644);signed.chmod(0o644)
        artifact.replace(output/filename);signed.replace(output/'manifest.json')
    return {'artifact':str(output/filename),'manifest':str(output/'manifest.json'),'sha256':digest,'published':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package',required=True,type=Path);parser.add_argument('--private-key',required=True,type=Path)
    parser.add_argument('--base-url',required=True);parser.add_argument('--channel',choices=['beta','stable'],required=True)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    print(json.dumps(build(args.package,args.private_key,args.base_url,args.channel,args.output)))
