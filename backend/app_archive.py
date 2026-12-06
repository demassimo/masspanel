#!/usr/bin/env python3
"""Extract verified application packages as the hosting user, never as root."""
import argparse
import os
import posixpath
from pathlib import Path, PurePosixPath
import shutil
import tarfile

MAX_MEMBERS = 100000
MAX_EXPANDED_BYTES = 4 * 1024**3
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def member_path(member, prefix):
    name = member.name
    if name.startswith('/') or '\\' in name or '\x00' in name:
        raise ValueError('Unsafe archive path.')
    parts = PurePosixPath(name).parts
    if '..' in parts or not parts:
        raise ValueError('Unsafe archive path.')
    if prefix:
        if parts[0] != prefix:
            raise ValueError('Unexpected application archive root.')
        parts = parts[1:]
    if not (member.isfile() or member.isdir() or member.issym()) or member.issparse():
        raise ValueError('Application archives contain an unsupported member type.')
    if not parts and not member.isdir():
        raise ValueError('Invalid application archive root.')
    return parts


def directory(root_fd, parts):
    current = os.dup(root_fd)
    try:
        for part in parts:
            try: os.mkdir(part, mode=0o755, dir_fd=current)
            except FileExistsError: pass
            next_fd = os.open(part, DIR_FLAGS, dir_fd=current)
            os.close(current)
            current = next_fd
        return current
    except BaseException:
        os.close(current)
        raise


def extract(archive, destination, prefix=''):
    # First validate the entire inventory. No archive paths or permission bits
    # are ever passed to a privileged tar/chown process.
    with tarfile.open(archive, 'r:*') as source:
        members = []; total = 0; seen = set()
        for member in source:
            parts = member_path(member, prefix)
            if parts in seen:
                raise ValueError('Duplicate archive path.')
            seen.add(parts)
            total += member.size
            if member.size < 0 or total > MAX_EXPANDED_BYTES or len(members) >= MAX_MEMBERS:
                raise ValueError('Application archive exceeds extraction limits.')
            members.append((member, parts))
        by_name = {str(PurePosixPath(member.name)): member for member, _ in members}
        def materialized(member, chain=()):
            if not member.issym(): return member
            if member.name in chain or len(chain) >= 32:
                raise ValueError('Cyclic application archive link.')
            target = member.linkname
            if target.startswith('/') or "\\" in target or "\x00" in target:
                raise ValueError('Unsafe application archive link.')
            target = posixpath.normpath(posixpath.join(posixpath.dirname(member.name), target))
            if target.startswith('../') or target == '..' or target not in by_name:
                raise ValueError('Application archive link escapes its inventory.')
            result = materialized(by_name[target], (*chain, member.name))
            if not result.isfile():
                raise ValueError('Application links must resolve to an ordinary archive file.')
            return result
        resolved = []
        for member, parts in members:
            content = materialized(member)
            if member.issym(): total += content.size
            if total > MAX_EXPANDED_BYTES:
                raise ValueError('Application archive exceeds extraction limits.')
            resolved.append((member, parts, content))
        # A compressed tar stream must be read in physical order. Seeking back
        # for each license symlink can repeatedly decompress the entire archive.
        targets = {content.name: content for member, _, content in resolved if member.issym()}
        if sum(member.size for member in targets.values()) > 32*1024**2:
            raise ValueError('Application link targets exceed the cache limit.')
        cached = {}
        resolved.sort(key=lambda item: item[0].issym())
        root_fd = os.open(destination, DIR_FLAGS)
        try:
            for member, parts, content_member in resolved:
                if not parts: continue
                parent = directory(root_fd, parts if member.isdir() else parts[:-1])
                try:
                    if not member.isdir():
                        fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                     0o644, dir_fd=parent)
                        with os.fdopen(fd, 'wb') as output:
                            if member.issym():
                                output.write(cached[content_member.name])
                            else:
                                with source.extractfile(content_member) as content:
                                    if member.name in targets:
                                        cached[member.name] = content.read()
                                        output.write(cached[member.name])
                                    else:
                                        shutil.copyfileobj(content, output, 1024*1024)
                finally:
                    os.close(parent)
        finally:
            os.close(root_fd)
    return {'files': len(members), 'expanded_bytes': total}


if __name__ == '__main__':
    if os.geteuid() == 0:
        raise SystemExit('Application extraction must run as the hosting account.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--prefix', default='')
    args = parser.parse_args()
    os.umask(0o022)
    extract(args.archive, args.destination, args.prefix)
