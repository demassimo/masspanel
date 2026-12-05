#!/usr/bin/env python3
"""Build a source-inclusive archive from tracked files; never package local secrets."""
import argparse
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def build(destination,require_clean=False):
    if require_clean and subprocess.check_output(['git','status','--porcelain'],cwd=ROOT).strip():
        raise ValueError('Release builds require a clean working tree.')
    files=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    entries=[]; hashes={}
    for name in sorted(filter(None,files)):
        path=ROOT/name
        if name.startswith('.github/') or name=='.gitignore': continue
        if path.is_symlink() or not path.is_file(): raise ValueError('Tracked release file missing or symlink: '+name)
        if any(part in {'.git','.venv','node_modules','__pycache__'} for part in path.relative_to(ROOT).parts):
            raise ValueError('Development content tracked: '+name)
        if path.name.startswith('.env') and path.name!='.env.example': raise ValueError('Secret environment file tracked: '+name)
        if path.suffix in {'.key','.p12','.pfx','.db','.sqlite','.sqlite3'}: raise ValueError('Private runtime data tracked: '+name)
        hashes[name]=hashlib.sha256(path.read_bytes()).hexdigest(); entries.append((name,path))
    manifest={'schema':1,'version':(ROOT/'VERSION').read_text().strip(),
              'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              'files':hashes}
    destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    with tarfile.open(destination,'w:gz') as archive:
        for name,path in entries:
            info=archive.gettarinfo(str(path),arcname=name)
            if path.suffix=='.sh':info.mode=0o755
            with path.open('rb') as source: archive.addfile(info,source)
        raw=(json.dumps(manifest,indent=2)+'\n').encode()
        member=tarfile.TarInfo('release-manifest.json');member.size=len(raw);member.mode=0o644
        archive.addfile(member,io.BytesIO(raw))
    digest=hashlib.sha256(destination.read_bytes()).hexdigest()
    destination.with_name(destination.name+'.sha256').write_text(digest+'  '+destination.name+'\n')
    print(json.dumps({'archive':str(destination),'sha256':digest,'files':len(hashes)}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path);parser.add_argument('--require-clean',action='store_true')
    args=parser.parse_args();build(args.output,args.require_clean)
