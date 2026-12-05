"""Verify a release inventory before execution or publishing corresponding source."""
import hashlib
import json
from pathlib import Path, PurePosixPath


def verify_release(root):
    root=Path(root).resolve()
    manifest=root/'release-manifest.json'
    if not manifest.is_file(): raise ValueError('Use a versioned release built with tools/build-release.py; release-manifest.json is missing.')
    payload=json.loads(manifest.read_text())
    files=payload.get('files')
    if payload.get('schema')!=1 or not isinstance(files,dict) or not files:
        raise ValueError('Invalid release manifest.')
    for name,expected in files.items():
        path=PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or str(path)!=name:
            raise ValueError('Invalid release path.')
        target=root/name
        if target.is_symlink() or any(parent.is_symlink() for parent in target.parents if parent != root and root in parent.parents) or not target.is_file() or root not in target.resolve().parents:
            raise ValueError('Release file missing or unsafe: '+name)
        if hashlib.sha256(target.read_bytes()).hexdigest()!=expected:
            raise ValueError('Release checksum mismatch: '+name)
    for name in ('setup.sh','backend/app.py','backend/helper.py','frontend/dist/index.html',
                 'installer/engine.py','installer/platforms.json','deploy/install.sh','VERSION','LICENSE'):
        if name not in files: raise ValueError('Required release file absent: '+name)
    # Unlisted code/config could be imported or copied into privileged runtime.
    for folder in ('backend','deploy','installer','updater','frontend/dist'):
        for target in (root/folder).rglob('*'):
            if '__pycache__' in target.parts: continue
            if target.is_file() and str(target.relative_to(root)) not in files:
                raise ValueError('Unlisted runtime file: '+str(target.relative_to(root)))
    return payload


if __name__=='__main__':
    import sys
    root=Path(sys.argv[1])
    manifest=verify_release(root)
    if len(sys.argv)>2 and sys.argv[2]=='--files':
        sys.stdout.buffer.write(b'\0'.join(name.encode() for name in sorted(manifest['files']))+b'\0release-manifest.json\0')
    else: print('Release inventory verified. Authenticity must be checked against the release signature separately.')
