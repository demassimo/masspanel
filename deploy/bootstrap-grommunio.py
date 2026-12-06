#!/usr/bin/env python3
"""Configure a new, local Debian-family Grommunio installation without replacing existing mail data.

Uses the upstream native installation model. Packages alone are not a working
mail system. The outer installer still requires public certificates and health
checks before declaring installation complete.
"""
import fcntl
import grp
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'backend'))
from host_runtime import php_runtime

STATE = Path('/var/lib/masspanel-installer/grommunio-bootstrap.json')
SECRET = Path('/etc/masspanel/grommunio-database.json')
PANEL_MAIL = Path('/etc/masspanel/grommunio.json')
CERT = '/etc/grommunio-common/ssl/server-bundle.pem'
KEY = '/etc/grommunio-common/ssl/server.key'
SERVICES = ('gromox-event', 'gromox-istore', 'gromox-midb', 'gromox-zcore',
            'gromox-http', 'gromox-imap', 'gromox-pop3', 'gromox-delivery-queue',
            'gromox-delivery', 'grommunio-admin-api', 'redis-server')

def runtime_services():
    return (*SERVICES, php_runtime()['service'])


def hostname(value):
    if len(value) > 253 or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', value):
        raise ValueError('Invalid mail hostname.')
    if '.' not in value or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label) for label in value.split('.')):
        raise ValueError('Invalid mail hostname.')
    return value


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def require_services(services):
    # With multiple arguments `systemctl is-active` succeeds if ANY is active.
    # Checking each separately is essential; otherwise broken mail is hidden.
    for service in services:
        run(['systemctl', 'is-active', '--quiet', service])


def wait_ready(host):
    context = ssl.create_default_context(cafile=CERT)
    deadline = time.monotonic()+40
    while True:
        try:
            require_services((*runtime_services(), 'postfix', 'saslauthd', 'rspamd'))
            for port in (10443, 993, 995, 465):
                with socket.create_connection(('127.0.0.1', port), timeout=3) as plain:
                    with context.wrap_socket(plain, server_hostname=host):
                        pass
            return
        except (OSError, subprocess.CalledProcessError):
            if time.monotonic() >= deadline:
                raise RuntimeError('Mail services or verified TLS listeners did not become ready.') from None
            time.sleep(2)


def write(path, text, mode=0o640, group='root'):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.'+path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), mode)
            os.fchown(stream.fileno(), 0, grp.getgrnam(group).gr_gid)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def sql(statement):
    # SQL with generated credentials is sent through stdin, never argv or logs.
    result = subprocess.run(['mariadb', '--protocol=socket', '--batch', '--skip-column-names'],
                            input=statement, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError('Local mail database operation failed; credentials were not logged.')
    return result.stdout.strip()


def database_config(password):
    if not re.fullmatch(r'[a-f0-9]{64}', password):
        raise ValueError('Invalid managed database credential.')
    return {'host': 'localhost', 'user': 'grommunio', 'pass': password, 'database': 'grommunio'}


def preflight(host):
    """Read-only guard, also run before apt can change any installed packages."""
    hostname(host)
    if STATE.exists():
        managed_state(host)
        return
    paths = (SECRET, PANEL_MAIL, Path('/var/lib/mysql/grommunio'), Path('/etc/gromox/mysql_adaptor.cfg'),
             Path('/etc/grommunio-admin-api/conf.d/database.yaml'))
    if any(path.exists() for path in paths):
        raise RuntimeError('Unmanaged mail data or configuration exists; use an explicit migration.')
    if shutil.which('mariadb') and subprocess.run(['systemctl','is-active','--quiet','mariadb']).returncode == 0:
        if sql("SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='grommunio';") != '0' or sql("SELECT COUNT(*) FROM mysql.user WHERE User='grommunio';") != '0':
            raise RuntimeError('Unmanaged mail database or account exists; use an explicit migration.')


def mail_site(host, cert=CERT, key=KEY):
    hostname(host)
    return f'''# Managed by MassPanel's native mail bootstrap.
server {{
  listen 80; listen [::]:80;
  server_name {host};
  location ^~ /.well-known/acme-challenge/ {{ root /var/www/snappymail; try_files $uri =404; }}
  location / {{ return 301 https://$host$request_uri; }}
}}
server {{
  listen 443 ssl; listen [::]:443 ssl;
  server_name {host};
  ssl_certificate {cert};
  ssl_certificate_key {key};
  ssl_protocols TLSv1.2 TLSv1.3;
  include /usr/share/grommunio-common/nginx/proxy_params.conf;
  include /usr/share/grommunio-common/nginx/proxy_headers.conf;
  include /etc/grommunio-common/nginx/locations.d/*.conf;
  include /usr/share/grommunio-common/nginx/locations.d/*.conf;
}}
'''


def managed_state(host):
    if STATE.exists():
        state = json.loads(STATE.read_text())
        if state.get('hostname') != host or state.get('schema') != 1:
            raise RuntimeError('Existing mail bootstrap journal does not match this installation.')
        if not SECRET.is_file():
            raise RuntimeError('Managed database credential is missing; restore it from backup.')
        database_config(json.loads(SECRET.read_text())['password'])
        return state
    # Never adopt, rekey or reset a pre-existing mail system implicitly.
    if SECRET.exists() or sql("SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='grommunio';") != '0' or sql("SELECT COUNT(*) FROM mysql.user WHERE User='grommunio';") != '0':
        raise RuntimeError('An unmanaged Grommunio database or credential already exists; no changes made.')
    for path in ('/etc/gromox/mysql_adaptor.cfg', '/etc/grommunio-admin-api/conf.d/database.yaml'):
        if Path(path).exists():
            raise RuntimeError('Existing mail database configuration requires an explicit migration.')
    backup = Path(tempfile.mkdtemp(prefix='grommunio-', dir='/var/backups/masspanel'))
    backup.chmod(0o700)
    for path in ('/etc/gromox', '/etc/grommunio-admin-api', '/etc/nginx', '/etc/postfix', php_runtime()['pool_dir']):
        if Path(path).exists():
            shutil.copytree(path, backup/path.lstrip('/'), symlinks=True)
    state = {'schema': 1, 'hostname': host, 'phase': 'prepared', 'backup': str(backup)}
    write(SECRET, json.dumps({'password': secrets.token_hex(32)})+'\n', 0o600)
    write(STATE, json.dumps(state)+'\n', 0o600)
    return state


def configure_database(password):
    config = database_config(password)
    sql("CREATE DATABASE IF NOT EXISTS grommunio CHARACTER SET utf8mb4;\n"
        "CREATE USER IF NOT EXISTS 'grommunio'@'localhost' IDENTIFIED BY '"+password+"';\n"
        "GRANT ALL ON grommunio.* TO 'grommunio'@'localhost';")
    write('/etc/gromox/mysql_adaptor.cfg',
          'mysql_username=grommunio\nmysql_password='+password+'\nmysql_dbname=grommunio\nmysql_host=localhost\n', group='gromoxcf')
    # JSON is valid YAML; avoids quoting mistakes and requires no YAML serializer.
    write('/etc/grommunio-admin-api/conf.d/database.yaml', json.dumps({'DB': config})+'\n', group='grommunio')
    tables = int(sql("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA='grommunio';"))
    if tables == 0:
        run(['gromox-dbop', '-C'])
    run(['gromox-dbop', '-U'])
    # `domain list` exits 1 on a healthy empty database; `query` distinguishes
    # that case from an actual database/configuration error.
    run(['grommunio-admin', 'domain', 'query'], stdout=subprocess.DEVNULL)
    admin_secret = SECRET.with_name('grommunio-admin-password')
    if not admin_secret.exists():
        write(admin_secret, secrets.token_urlsafe(36)+'\n', 0o600)
    run(['grommunio-admin', 'passwd', '--password-stdin'],
        input=admin_secret.read_text(), text=True, stdout=subprocess.DEVNULL)


def configure_runtime(host):
    # A fresh single-server database uses the local server (0). Legacy panel
    # installations may use server 2; do not change their fallback implicitly.
    if not PANEL_MAIL.exists():
        write(PANEL_MAIL, json.dumps({'homeserver': 0})+'\n', 0o600)
    gromox = Path('/etc/gromox')
    gromox.chmod(0o750)
    os.chown(gromox, 0, grp.getgrnam('gromoxcf').gr_gid)
    write(gromox/'gromox.cfg', f'''host_id = {host}
http_listen = 127.0.0.1:10080 [::1]:10080
http_listen_tls = 127.0.0.1:10443 [::1]:10443
exmdb_listen = 127.0.0.1:5000 [::1]:5000
exmdb_hosts_allow = ::ffff:127.0.0.1 ::1
istore_standalone = 3
lda_listen = 127.0.0.1:24 [::1]:24
outgoing_smtp_url = smtp://localhost:25
''', group='gromoxcf')
    write(gromox/'exmdb_provider.cfg', 'exmdb_hosts_allow = ::ffff:127.0.0.1 ::1\n', group='gromoxcf')
    for protocol in ('http', 'imap', 'pop3'):
        content = f'{protocol}_support_tls=true\n{protocol}_certificate_path={CERT}\n{protocol}_private_key_path={KEY}\n'
        if protocol != 'http':
            content += f'{protocol}_force_tls=true\n'
        write(gromox/(protocol+'.cfg'), content, group='gromoxcf')
    # Gromox upstream defaults use /run/php-fpm, whereas Debian-family packages use /run/php.
    write(gromox/'fastcgi.txt', '\n'.join(
        f'* /{uri} /usr/share/grommunio-{component} php {index} | /run/php/php-grommunio-{component}-fpm.sock'
        for uri, component, index in (('web','web','index.php'), ('sync','sync','index.php'), ('dav','dav','server.php')))+'\n', group='gromoxcf')
    for pool in Path(php_runtime()['pool_dir']).glob('*grom*.conf'):
        content = pool.read_text()
        content = re.sub(r'(?m)^listen.mode\s*=.*$', 'listen.mode = 0660', content)
        content = re.sub(r'(?m)^listen.group\s*=.*$', 'listen.group = www-data', content)
        write(pool, content, 0o644)


def configure_tls(host):
    directory = Path(CERT).parent
    directory.mkdir(parents=True, exist_ok=True)
    directory.chmod(0o750)
    os.chown(directory, 0, grp.getgrnam('gromox').gr_gid)
    if Path(CERT).exists() != Path(KEY).exists():
        raise RuntimeError('Incomplete mail certificate pair; restore both files before retrying.')
    if not Path(CERT).exists():
        run(['openssl', 'req', '-x509', '-newkey', 'rsa:3072', '-nodes', '-days', '30',
             '-subj', '/CN='+host, '-addext', 'subjectAltName=DNS:'+host,
             '-keyout', KEY, '-out', CERT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for path in (CERT, KEY):
        os.chown(path, 0, grp.getgrnam('gromox').gr_gid)
        os.chmod(path, 0o640)
    write('/etc/grommunio-common/nginx/ssl_certificate.conf',
          f'ssl_certificate {CERT};\nssl_certificate_key {KEY};\n', 0o644)
    write('/etc/grommunio-admin-common/nginx-ssl.conf',
          f'ssl_certificate {CERT};\nssl_certificate_key {KEY};\n', 0o644)


def configure_nginx(host):
    # Keep upstream location/upstream definitions, but replace the appliance's
    # wildcard/default servers; MassPanel already owns ports 80/443/8443.
    write('/etc/nginx/conf.d/grommunio.conf', '''# MassPanel supplies the virtual hosts.
include /etc/grommunio-common/nginx/upstreams.d/*.conf;
include /usr/share/grommunio-common/nginx/upstreams.d/*.conf;
log_format gwebaccess '$remote_addr - $upstream_http_x_grommunio_authuser [$time_local] "$request" $status $body_bytes_sent';
map $arg_v $asset_immutable { "" ""; default ", immutable"; }
''', 0o644)
    # MassPanel administers mail with the local CLI. The separate admin API is
    # available only via SSH forwarding, never public cleartext or port 8443.
    write('/etc/nginx/conf.d/grommunio-admin.conf', '''server {
  listen 127.0.0.1:8090; listen [::1]:8090;
  server_name localhost;
  include /etc/grommunio-admin-common/nginx.d/*.conf;
  include /usr/share/grommunio-admin-common/nginx.d/*.conf;
}
''', 0o644)
    Path('/var/www/snappymail').mkdir(parents=True, exist_ok=True)
    Path('/var/www/snappymail').chmod(0o755)
    write('/etc/nginx/sites-available/masspanel-mail', mail_site(host), 0o644)
    enabled = Path('/etc/nginx/sites-enabled/masspanel-mail')
    if not enabled.is_symlink():
        if enabled.exists():
            raise RuntimeError('Mail enabled-site path is not a symlink.')
        enabled.symlink_to('/etc/nginx/sites-available/masspanel-mail')


def configure_postfix(host, password):
    database_config(password)
    queries = {'domains': "SELECT 1 FROM domains WHERE domain_status=0 AND domainname='%s'",
               'mailboxes': "SELECT username FROM users WHERE username='%s' AND address_status=0",
               'aliases': "SELECT mainname FROM aliases WHERE aliasname='%s'"}
    for name, query in queries.items():
        write('/etc/postfix/masspanel-'+name+'.cf',
              f'user = grommunio\npassword = {password}\nhosts = 127.0.0.1\ndbname = grommunio\nquery = {query}\n', group='postfix')
    settings = {'myhostname': host, 'smtp_helo_name': host, 'mydestination': 'localhost',
                'mynetworks': '127.0.0.0/8 [::1]/128', 'inet_interfaces': 'all',
                'virtual_mailbox_domains': 'mysql:/etc/postfix/masspanel-domains.cf',
                'virtual_mailbox_maps': 'mysql:/etc/postfix/masspanel-mailboxes.cf',
                'virtual_alias_maps': 'mysql:/etc/postfix/masspanel-aliases.cf',
                'virtual_transport': 'smtp:[127.0.0.1]:24',
                'smtpd_relay_restrictions': 'permit_mynetworks, permit_sasl_authenticated, reject_unauth_destination',
                'smtpd_tls_cert_file': CERT, 'smtpd_tls_key_file': KEY,
                'smtpd_tls_security_level': 'may', 'smtp_tls_security_level': 'may',
                'smtpd_tls_auth_only': 'yes',
                'smtpd_milters': 'inet:127.0.0.1:11332', 'non_smtpd_milters': 'inet:127.0.0.1:11332',
                'milter_protocol': '6', 'milter_default_action': 'tempfail'}
    for name, value in settings.items():
        run(['postconf', '-e', name+' = '+value])
    write('/etc/mailname', host+'\n', 0o644)


def main():
    if os.geteuid() != 0:
        raise SystemExit('Run only as root on the target installation.')
    host = hostname(os.environ.get('MASSPANEL_MAIL_HOST', ''))
    os.umask(0o077)
    STATE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    Path('/var/backups/masspanel').mkdir(parents=True, exist_ok=True, mode=0o700)
    with (STATE.parent/'grommunio.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(['systemctl', 'enable', '--now', 'mariadb'])
        state = managed_state(host)
        if state['phase'] == 'complete':
            # A rerun must never replace mailbox credentials, public certificates,
            # live virtual hosts or administrator configuration.
            run(['nginx', '-t'])
            require_services((*runtime_services(), 'postfix', 'saslauthd', 'rspamd'))
            run(['grommunio-admin', 'domain', 'query'], stdout=subprocess.DEVNULL)
            print('Existing managed mail bootstrap verified; configuration preserved.')
            return
        try:
            password = json.loads(SECRET.read_text())['password']
            configure_database(password)
            configure_runtime(host)
            configure_tls(host)
            configure_nginx(host)
            configure_postfix(host, password)
            run([php_runtime()['binary'], '-t'])
            run(['nginx', '-t'])
            run(['systemctl', 'enable', *runtime_services(), 'rspamd'])
            run(['systemctl', 'restart', *runtime_services(), 'rspamd'])
            run(['bash', str(Path(__file__).with_name('configure-gromox-smtp-auth.sh'))])
            run(['systemctl', 'reload-or-restart', 'nginx'])
            time.sleep(2)
            wait_ready(host)
            state['phase'] = 'complete'
            write(STATE, json.dumps(state)+'\n', 0o600)
            print('Native mail bootstrap complete. Public certificate and end-to-end acceptance still required.')
        except BaseException:
            state['phase'] = 'failed'
            write(STATE, json.dumps(state)+'\n', 0o600)
            raise


if __name__ == '__main__':
    if sys.argv[1:] == ['--preflight']:
        preflight(os.environ.get('MASSPANEL_MAIL_HOST', ''))
    elif sys.argv[1:]:
        raise SystemExit('Usage: bootstrap-grommunio.py [--preflight]')
    else:
        main()
