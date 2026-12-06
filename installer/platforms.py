"""Declarative OS planning. Detection never sources os-release as shell code."""
import json
import shlex
from pathlib import Path

CATALOG = Path(__file__).with_name('platforms.json')


def read_os_release(path=Path('/etc/os-release')):
    values = {}
    for line in Path(path).read_text().splitlines():
        if '=' not in line or line.lstrip().startswith('#'):
            continue
        key, value = line.split('=', 1)
        if key not in {'ID', 'VERSION_ID', 'PRETTY_NAME'}:
            continue
        parts = shlex.split(value, comments=True)
        if len(parts) != 1:
            raise ValueError('Invalid os-release value for ' + key)
        values[key] = parts[0]
    if not values.get('ID') or not values.get('VERSION_ID'):
        raise ValueError('os-release must include ID and VERSION_ID')
    return values


def platform_for(os_info, architecture):
    catalog = json.loads(CATALOG.read_text())
    if architecture not in catalog['architectures']:
        raise ValueError('Architecture %s is not validated; supported installer architecture: x86_64' % architecture)
    distro = os_info['ID']
    version = os_info['VERSION_ID']
    if distro in {'almalinux', 'rocky'}:
        version = version.split('.')[0]
    for item in catalog['platforms']:
        if item['id'] == distro and item['version'] == version:
            result = dict(item)
            result['architecture'] = architecture
            result['reported_version'] = os_info['VERSION_ID']
            result['packages'], result['runtime'] = runtime_for(result)
            return result
    raise ValueError('Unrecognized OS %s %s. Supported targets are listed in installer/platforms.json; derivatives are not assumed compatible.' % (distro, version))


def runtime_for(profile):
    php = profile['php']
    common = ['nginx', 'openssl', 'sudo', 'ca-certificates', 'curl', 'acl', 'bzip2', 'unzip']
    if profile['family'] == 'deb':
        packages = common + ['python3', 'python3-venv', 'python3-pip', 'cron', 'rclone', 'restic',
                             'mariadb-server', 'bind9', 'bind9-utils', 'certbot']
        packages += ['php'+php+'-'+x for x in ('fpm', 'mysql', 'curl', 'gd', 'intl', 'mbstring', 'xml', 'zip')]
        runtime = {'package_manager': 'apt-get', 'php_service': 'php'+php+'-fpm',
                   'php_pool_dir': '/etc/php/'+php+'/fpm/pool.d', 'web_user': 'www-data',
                   'dns_user': 'bind', 'dns_service': 'named', 'dns_include': '/etc/bind/masspanel-zones.conf',
                   'dns_zones': '/var/lib/bind/masspanel', 'cron_service': 'cron'}
    else:
        packages = common + ['python3.11', 'python3.11-pip', 'cronie', 'rclone', 'restic',
                             'mariadb-server', 'bind', 'bind-utils', 'certbot',
                             'php-fpm', 'php-mysqlnd', 'php-gd', 'php-intl', 'php-mbstring',
                             'php-xml', 'php-pecl-zip', 'policycoreutils-python-utils']
        runtime = {'package_manager': 'dnf', 'php_service': 'php-fpm', 'php_pool_dir': '/etc/php-fpm.d',
                   'web_user': 'nginx', 'dns_user': 'named', 'dns_service': 'named',
                   'dns_include': '/etc/named/masspanel-zones.conf',
                   'dns_zones': '/var/named/masspanel', 'cron_service': 'crond'}
    return packages, runtime


def installation_plan(profile):
    return {
        'schema': 1, 'platform': profile,
        'install_enabled': profile['installation'] == 'beta',
        'profile': 'full',
        'repositories': ['distribution repositories'] + (
            ['grommunio community/'+profile['grommunio_repository']] if profile['grommunio_repository'] else []
        ) + (['EPEL and CRB (candidate; not automatically enabled)'] if profile['family'] == 'rpm' else []),
        'steps': [
            {'id': 'core', 'script': 'deploy/install.sh', 'progress': 12},
            {'id': 'web', 'script': 'deploy/install-app-runtime.sh', 'progress': 30},
            {'id': 'dns', 'script': 'deploy/install-dns-runtime.sh', 'progress': 42},
            {'id': 'mail', 'script': 'deploy/install-grommunio-runtime.sh', 'progress': 50},
            {'id': 'tools', 'script': 'deploy/install-integrated-tools-root.sh', 'progress': 65},
            {'id': 'mail-security', 'script': 'deploy/install-mail-security.sh', 'progress': 70},
            {'id': 'security', 'script': 'deploy/install-host-security.sh', 'progress': 73},
            {'id': 'identity', 'script': 'installer/finalize.py', 'progress': 75},
            {'id': 'certificates', 'script': 'installer/finalize.py', 'progress': 82},
            {'id': 'health', 'script': 'installer/finalize.py', 'progress': 96},
        ],
        'gates': [] if profile['installation'] == 'beta' else [
            'Candidate platform: package, runtime, SELinux where applicable, and complete clean-VM mail/hosting/restore validation are required before installation is enabled.'
        ],
    }
