#!/usr/bin/env bash
set -Eeuo pipefail
test "${EUID}" -eq 0
stage=${MASSPANEL_STAGE_DIR:-/tmp/masspanel-stage}
repository=$(python3 - "$stage" <<'PYTHON'
import platform,sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1])/'installer'))
from platforms import platform_for,read_os_release
profile=platform_for(read_os_release(),platform.machine())
if profile['family'] != 'deb' or not profile['grommunio_repository']:
    raise SystemExit('No native Grommunio repository for this target.')
print(profile['grommunio_repository'])
PYTHON
)
export DEBIAN_FRONTEND=noninteractive
stage=${MASSPANEL_STAGE_DIR:-/tmp/masspanel-stage}
python3 "$stage/deploy/bootstrap-grommunio.py" --preflight
apt-get install -y --no-install-recommends curl ca-certificates gnupg
if [[ "$repository" == Ubuntu_* ]]; then
  apt-get install -y --no-install-recommends software-properties-common
  add-apt-repository -y universe
fi
curl --fail --show-error --location --proto '=https' --tlsv1.2 https://download.grommunio.com/RPM-GPG-KEY-grommunio | gpg --dearmor --yes --output /usr/share/keyrings/download.grommunio.com.gpg
chmod 0644 /usr/share/keyrings/download.grommunio.com.gpg
cat > /etc/apt/sources.list.d/grommunio.sources <<EOF
Types: deb
URIs: https://download.grommunio.com/community/${repository}
Suites: ${repository}
Components: main
Signed-By: /usr/share/keyrings/download.grommunio.com.gpg
EOF
chmod 0644 /etc/apt/sources.list.d/grommunio.sources
apt-get update
apt-get install -y --no-install-recommends gromox grommunio-common grommunio-web grommunio-admin-api grommunio-sync grommunio-dav postfix postfix-mysql sasl2-bin libsasl2-modules mariadb-server redis-server rspamd clamav-daemon clamav-freshclam clamdscan certbot libnginx-mod-http-brotli-filter libnginx-mod-http-brotli-static
python3 "$stage/deploy/bootstrap-grommunio.py"

# Keep mailbox access policy separate from upstream authentication and MFA.
python3 "$stage/deploy/repair-webmail-runtime.py"
