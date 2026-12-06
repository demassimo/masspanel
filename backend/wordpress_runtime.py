"""Read existing WordPress metadata using the website owner's privileges."""
import json
import subprocess
from urllib.parse import urlsplit

# Fixed program, never constructed from a username, domain or client input.
METADATA = r'''$users = get_users(array('role'=>'administrator','number'=>1,'orderby'=>'ID','order'=>'ASC'));
global $wp_version;
echo "\nMASSPANEL_METADATA:" . wp_json_encode(array(
 'version'=>$wp_version, 'admin_user'=>count($users) ? $users[0]->user_login : '',
 'db_name'=>DB_NAME, 'db_user'=>DB_USER, 'home'=>home_url('/'), 'siteurl'=>site_url('/'),
 'multisite'=>is_multisite(), 'content_dir'=>WP_CONTENT_DIR,
 'maintenance'=>function_exists('wp_is_maintenance_mode') && wp_is_maintenance_mode()));'''


def inspect_wordpress(owner, root):
    config, version = root / 'wp-config.php', root / 'wp-includes' / 'version.php'
    if not config.exists() and not version.exists():
        return {'found': False, 'detail': 'No WordPress installation in this website root.'}
    result = {'found': True, 'ready': False, 'version': 'unknown', 'admin_user': '',
              'db_name': '', 'db_user': '', 'maintenance': False}
    if any(p.is_symlink() for p in (config, root / 'wp-includes', version, root / 'wp-content')) or not config.is_file() or not version.is_file():
        return dict(result, detail='WordPress files are incomplete or use unsupported symbolic links.')
    command = ['/usr/sbin/runuser', '-u', owner, '--', '/usr/bin/env',
               'WP_CLI_CONFIG_PATH=/dev/null', '/usr/local/bin/wp', f'--path={root}',
               '--skip-plugins', '--skip-themes', '--skip-packages', '--no-color', 'eval', METADATA]
    try:
        process = subprocess.run(command, cwd='/', text=True, capture_output=True, timeout=35, check=False)
        if process.returncode:
            return dict(result, detail='WordPress could not start. Check PHP, database access and WP-CLI on this server, then scan again.')
        data = json.loads(process.stdout.rsplit('MASSPANEL_METADATA:', 1)[1].strip())
        for key in ('version', 'admin_user', 'db_name', 'db_user'):
            if not isinstance(data.get(key), str) or len(data[key]) > 256 or '\x00' in data[key]:
                raise ValueError('Invalid metadata')
        result.update({key: data[key] for key in ('version', 'admin_user', 'db_name', 'db_user')})
        result['maintenance'] = bool(data.get('maintenance'))
        # SSO and snapshots currently operate on a single site at the webroot.
        if data.get('multisite') or data.get('content_dir') != str(root / 'wp-content'):
            return dict(result, detail='This multisite or custom content-directory installation requires manual integration.')
        for key in ('home', 'siteurl'):
            url = urlsplit(data[key])
            if url.scheme not in ('http', 'https') or url.path not in ('', '/') or not url.hostname:
                return dict(result, detail='WordPress is configured for a subdirectory or an unsupported website URL.')
        if not all(result[key] for key in ('admin_user', 'version', 'db_name', 'db_user')):
            return dict(result, detail='WordPress has no usable administrator or database configuration.')
        return dict(result, ready=True, home_host=urlsplit(data['home']).hostname,
                    site_host=urlsplit(data['siteurl']).hostname, detail='Existing WordPress detected. Files and passwords preserved.')
    except subprocess.TimeoutExpired:
        return dict(result, detail='WordPress inspection timed out. Check PHP and database availability, then scan again.')
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return dict(result, detail='WordPress metadata is unavailable. Check WP-CLI and the website configuration, then scan again.')
