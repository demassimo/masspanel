"""Isolated website-file restore rehearsal. Never writes to a live document root."""
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import resource
import shutil
import stat
import sys
import tarfile
import tempfile
import time

MAX_BYTES = 2 * 1024**3
MAX_FILES = 50000

class DrillLimit(ValueError): pass

class LimitedReader:
    def __init__(self, source): self.source, self.total = source, 0
    def read(self, size=-1):
        data = self.source.read(min(size if size >= 0 else 65536, 65536))
        self.total += len(data)
        if self.total > MAX_BYTES: raise DrillLimit('Expanded archive exceeds the 2 GiB rehearsal limit.')
        return data

def rehearse(filename, backup_dir, scratch):
    path, root = Path(filename), Path(backup_dir).resolve()
    if path.parent.resolve() != root or path.is_symlink(): raise ValueError('Invalid backup location.')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    started = time.monotonic()
    with os.fdopen(fd, 'rb') as source:
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode): raise ValueError('Backup must be a regular file.')
        if before.st_size > MAX_BYTES: raise DrillLimit('Compressed backup exceeds the 2 GiB rehearsal limit.')
        digest = hashlib.sha256()
        while chunk := source.read(1024*1024): digest.update(chunk)
        source.seek(0)
        scratch = Path(scratch); scratch.mkdir(mode=0o700, parents=True, exist_ok=True)
        count, total, seen, files = 0, 0, set(), []
        with tempfile.TemporaryDirectory(prefix='restore-', dir=scratch) as folder:
            with gzip.GzipFile(fileobj=source) as compressed:
                reader = LimitedReader(compressed)
                with tarfile.open(fileobj=reader, mode='r|') as archive:
                    for item in archive:
                        if time.monotonic()-started > 80: raise DrillLimit('Rehearsal exceeded its time limit.')
                        count += 1
                        if count > MAX_FILES: raise DrillLimit('Archive exceeds the 50,000-entry rehearsal limit.')
                        name = PurePosixPath(item.name)
                        if name.is_absolute() or '..' in name.parts or '\\' in item.name: raise ValueError('Unsafe archive path.')
                        if not (item.isdir() or item.isfile()): raise DrillLimit('Links or special files need a separate recovery rehearsal; this test supports regular files and directories.')
                        if item.size < 0: raise ValueError('Invalid file size.')
                        target = Path(folder).joinpath(*name.parts)
                        if item.isdir(): target.mkdir(mode=0o700, parents=True, exist_ok=True); continue
                        if str(name) in seen or not name.parts: raise ValueError('Duplicate or invalid file path.')
                        seen.add(str(name)); total += item.size
                        if total > MAX_BYTES: raise DrillLimit('Files exceed the 2 GiB rehearsal limit.')
                        if shutil.disk_usage(folder).free < item.size + 256*1024**2: raise DrillLimit('Not enough spare disk space for a safe rehearsal.')
                        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                        expected = hashlib.sha256(); copied = 0
                        with archive.extractfile(item) as content, target.open('xb') as output:
                            target.chmod(0o600)
                            while chunk := content.read(65536):
                                copied += len(chunk); expected.update(chunk); output.write(chunk)
                        if copied != item.size: raise ValueError('Truncated archive member.')
                        files.append((target,expected.hexdigest()))
                # Consume gzip trailer too: a readable tar header alone is not a verified backup.
                while reader.read(65536): pass
            for target,expected in files:
                actual=hashlib.sha256()
                with target.open('rb') as restored:
                    while chunk := restored.read(65536): actual.update(chunk)
                if actual.hexdigest()!=expected: raise ValueError('Restored file checksum mismatch.')
        after=os.fstat(source.fileno())
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns): raise ValueError('Backup changed during the test.')
    return dict(status='passed',files=len(files),bytes=total,sha256=digest.hexdigest(),detail='Files restored to an isolated temporary directory and read back with matching checksums. Temporary files removed.')

def main():
    resource.setrlimit(resource.RLIMIT_CPU,(90,90))
    resource.setrlimit(resource.RLIMIT_FSIZE,(MAX_BYTES,MAX_BYTES))
    try: result=rehearse(*sys.argv[1:4])
    except DrillLimit as exc: result=dict(status='limited',detail=str(exc))
    except Exception: result=dict(status='failed',detail='Archive could not be safely restored and verified. Check its integrity and permissions; keep another backup.')
    print(json.dumps(result))

if __name__=='__main__': main()
