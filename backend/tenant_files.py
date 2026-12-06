"""Hosting-home mutations. The CLI must run as the client, never as root.

Directory descriptors reject symlink components and retain the opened directory
across renames. Dropped OS credentials remain the cross-account boundary even if
an attacker moves a directory while an operation is in progress.
"""
import contextlib
import json
import os
import pwd
import secrets
import shutil
import stat
import subprocess
import sys

MAX_INPUT = 1024 * 1024


def components(path):
    if not isinstance(path, str) or not path or path.startswith('/'):
        raise ValueError('A relative hosting path is required.')
    parts = path.split('/')
    if any(part in {'', '.', '..'} or '\x00' in part for part in parts):
        raise ValueError('Unsafe hosting path.')
    return parts


@contextlib.contextmanager
def directory(base, path='', create=False, mode=0o755):
    fd = os.dup(base)
    try:
        for part in components(path) if path else []:
            if create:
                try: os.mkdir(part, mode, dir_fd=fd)
                except FileExistsError: pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def atomic_write(base, path, content, mode=0o644):
    parts = components(path)
    with directory(base, '/'.join(parts[:-1])) as parent:
        try:
            previous = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
            if not stat.S_ISREG(previous.st_mode):
                raise ValueError('Refusing to replace a non-regular hosting file.')
        except FileNotFoundError: pass
        temporary = '.masspanel-' + secrets.token_hex(16)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                stream.write(content)
                stream.flush()
                os.fchmod(stream.fileno(), mode)
            os.replace(temporary, parts[-1], src_dir_fd=parent, dst_dir_fd=parent)
        finally:
            try: os.unlink(temporary, dir_fd=parent)
            except FileNotFoundError: pass


def remove(base, path):
    parts = components(path)
    with directory(base, '/'.join(parts[:-1])) as parent:
        try: metadata = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError: return
        if stat.S_ISDIR(metadata.st_mode):
            # Python's fd-based rmtree does not follow substituted symlinks.
            if not shutil.rmtree.avoids_symlink_attacks:
                raise RuntimeError('Safe recursive deletion is unavailable.')
            shutil.rmtree(parts[-1], dir_fd=parent)
        else: os.unlink(parts[-1], dir_fd=parent)


def perform(home, request):
    operation = request['operation']
    path = request.get('path', '')
    if operation == 'mkdir':
        if request.get('exclusive'):
            parts = components(path)
            with directory(home, '/'.join(parts[:-1]), create=True, mode=request.get('mode', 0o750)) as parent:
                os.mkdir(parts[-1], request.get('mode', 0o750), dir_fd=parent)
        else:
            with directory(home, path, create=True, mode=request.get('mode', 0o750)): pass
    elif operation == 'write':
        atomic_write(home, path, request['content'], request.get('mode', 0o644))
    elif operation == 'remove':
        remove(home, path)
    elif operation == 'create_website':
        # A pre-existing domain is never adopted or cleared during provisioning.
        domain = components(path)
        if len(domain) != 1: raise ValueError('Invalid domain directory.')
        with directory(home, 'domains', create=True) as domains:
            os.mkdir(path, 0o755, dir_fd=domains)
            try:
                with directory(domains, path) as target:
                    with directory(target, 'public_html', create=True): pass
                    atomic_write(target, 'public_html/index.html', request['content'])
            except BaseException:
                remove(domains, path)
                raise
        os.fchmod(home, 0o711)
    elif operation == 'reset_website':
        with directory(home, path) as target:
            for name in os.listdir(target): remove(target, name)
            atomic_write(target, 'index.html', 'MassPanel website ready.\n')
    elif operation == 'cron_log':
        with directory(home, 'logs', create=True, mode=0o750) as logs:
            fd = os.open('cron.log', os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK, 0o640, dir_fd=logs)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode): raise ValueError('Unsafe cron log.')
            finally: os.close(fd)
    elif operation == 'grant_access':
        # Existing file-manager-owned files inherit the client ACL and do not
        # need a recursive privileged chmod/chown pass. Only owned directories
        # receive new default ACLs. Foreign-owned directories are not adopted.
        subprocess.run(['/usr/bin/setfacl', '-m', 'u:masspanel:r-x', '/proc/self/fd/'+str(home)], pass_fds=(home,), check=True, capture_output=True)
        parts = components(path)
        if len(parts) < 3 or parts[0] != 'domains': raise ValueError('Invalid website ACL path.')
        pending = []
        try:
            for index in range(1, len(parts)):
                with directory(home, '/'.join(parts[:index])) as parent:
                    _queue_acl(parent, True, pending)
            with directory(home, path) as target:
                _grant_tree(target, pending)
            _flush_acl(pending)
        finally:
            for fd, _ in pending: os.close(fd)
    else:
        raise ValueError('Unknown hosting file operation.')


def _queue_acl(fd, is_dir, pending):
    metadata = os.fstat(fd)
    if metadata.st_uid == os.geteuid() and (stat.S_ISDIR(metadata.st_mode) or stat.S_ISREG(metadata.st_mode)):
        pending.append((os.dup(fd), is_dir))
    if len(pending) >= 64: _flush_acl(pending)


def _flush_acl(pending):
    if not pending: return
    fds = tuple(fd for fd, _ in pending)
    # X preserves executable files/directories without marking data executable.
    subprocess.run(['/usr/bin/setfacl', '-m', 'u:masspanel:rwX,u:www-data:r-X', *('/proc/self/fd/'+str(fd) for fd in fds)], pass_fds=fds, check=True, capture_output=True)
    dirs = tuple(fd for fd, is_dir in pending if is_dir)
    if dirs:
        subprocess.run(['/usr/bin/setfacl', '-d', '-m', 'u:masspanel:rwx,u:www-data:r-x,u:'+str(os.geteuid())+':rwx,m:rwx', *('/proc/self/fd/'+str(fd) for fd in dirs)], pass_fds=dirs, check=True, capture_output=True)
    for fd in fds: os.close(fd)
    pending.clear()


def _grant_tree(fd, pending):
    _queue_acl(fd, True, pending)
    for name in os.listdir(fd):
        metadata = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if stat.S_ISDIR(metadata.st_mode):
            with directory(fd, name) as child: _grant_tree(child, pending)
        elif stat.S_ISREG(metadata.st_mode) and metadata.st_uid == os.geteuid():
            leaf = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            try: _queue_acl(leaf, False, pending)
            finally: os.close(leaf)


@contextlib.contextmanager
def hosting_home(account):
    # /home commonly permits traversal but not listing (0711). O_PATH pins that
    # ancestor without requiring read permission or exposing other client names.
    root = os.open('/home', os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        with directory(root, account.pw_name) as home:
            if os.fstat(home).st_uid != account.pw_uid:
                raise RuntimeError('Hosting home ownership is invalid.')
            yield home
    finally:
        os.close(root)


def main():
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError('Hosting file operations must run as the client, never root.')
    os.umask(0o022)
    account = pwd.getpwuid(os.geteuid())
    if account.pw_uid < 1000 or account.pw_dir != '/home/'+account.pw_name:
        raise RuntimeError('A regular hosting account with a standard home is required.')
    raw = sys.stdin.buffer.read(MAX_INPUT+1)
    if len(raw) > MAX_INPUT: raise ValueError('Hosting request too large.')
    request = json.loads(raw)
    with hosting_home(account) as home:
        perform(home, request)
    print(json.dumps({'ok': True}))


if __name__ == '__main__':
    try: main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print('Hosting file operation failed: '+type(exc).__name__, file=sys.stderr)
        sys.exit(1)
