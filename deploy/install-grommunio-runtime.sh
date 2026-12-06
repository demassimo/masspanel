#!/usr/bin/env bash
set -Eeuo pipefail
test "${EUID}" -eq 0
python3 - <<'PY'
import platform
from pathlib import Path
import shlex
values = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
if shlex.split(values.get('ID', '')) != ['ubuntu'] or shlex.split(values.get('VERSION_ID', '')) != ['24.04'] or platform.machine() != 'x86_64':
    raise SystemExit('This native mail bootstrap is validated only for Ubuntu 24.04 x86_64.')
PY
export DEBIAN_FRONTEND=noninteractive
stage=${MASSPANEL_STAGE_DIR:-/tmp/masspanel-stage}
python3 "$stage/deploy/bootstrap-grommunio.py" --preflight
apt-get install -y --no-install-recommends curl ca-certificates gnupg software-properties-common
add-apt-repository -y universe
curl --fail --show-error --location --proto '=https' --tlsv1.2 https://download.grommunio.com/RPM-GPG-KEY-grommunio | gpg --dearmor --yes --output /usr/share/keyrings/download.grommunio.com.gpg
chmod 0644 /usr/share/keyrings/download.grommunio.com.gpg
cat > /etc/apt/sources.list.d/grommunio.sources <<'EOF'
Types: deb
URIs: https://download.grommunio.com/community/Ubuntu_24.04
Suites: Ubuntu_24.04
Components: main
Signed-By: /usr/share/keyrings/download.grommunio.com.gpg
EOF
chmod 0644 /etc/apt/sources.list.d/grommunio.sources
apt-get update
apt-get install -y --no-install-recommends gromox grommunio-common grommunio-web grommunio-admin-api grommunio-sync grommunio-dav postfix postfix-mysql sasl2-bin libsasl2-modules mariadb-server redis-server rspamd clamav-daemon clamav-freshclam clamdscan certbot libnginx-mod-http-brotli-filter libnginx-mod-http-brotli-static
python3 "$stage/deploy/bootstrap-grommunio.py"
