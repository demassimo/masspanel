"""Native Debian-family PHP paths; no user/environment-selected executable paths."""
import platform
import shlex
import sys


def php_runtime(os_info=None):
    info = platform.freedesktop_os_release() if os_info is None else os_info
    versions = {('ubuntu', '22.04'): '8.1', ('ubuntu', '24.04'): '8.3',
                ('debian', '12'): '8.2', ('debian', '13'): '8.4'}
    version = versions.get((info.get('ID'), info.get('VERSION_ID')))
    if version is None:
        raise RuntimeError('No validated native PHP layout for this OS; installation remains blocked.')
    return {'version': version, 'service': 'php'+version+'-fpm',
            'pool_dir': '/etc/php/'+version+'/fpm/pool.d',
            'binary': '/usr/sbin/php-fpm'+version,
            'socket': '/run/php/php'+version+'-fpm.sock'}


if __name__ == '__main__':
    for key, value in php_runtime().items():
        print('MASSPANEL_PHP_'+key.upper()+'='+shlex.quote(value))
