#!/usr/bin/env bash
set -Eeuo pipefail
export PYTHONDONTWRITEBYTECODE=1
stage_root=$(cd "$(dirname "$0")" && pwd)
renew=0
if [[ ${1:-} == --renew-token && $# -eq 1 ]]; then renew=1; shift; fi
if [[ ${1:-} == --help ]]; then
  echo 'Usage: ./setup.sh [plan [--os ID:VERSION] | check | status | install OPTIONS]'
  echo 'With no arguments, starts the private web wizard on a clean supported server.'
  echo 'Use --renew-token to restart an unused wizard with a fresh four-hour token.'
  exit 0
fi
command -v python3 >/dev/null || { echo 'Install Python 3 from your OS package manager first.' >&2; exit 2; }
if [[ $# -gt 0 ]]; then exec python3 "$stage_root/installer/masspanel-install.py" "$@"; fi
[[ ${EUID} -eq 0 ]] || { echo 'Run: sudo ./setup.sh' >&2; exit 1; }
python3 "$stage_root/installer/release.py" "$stage_root"
python3 "$stage_root/installer/masspanel-install.py" check
[[ ! -e /var/lib/masspanel-installer/state.json ]] || { echo 'An installation journal already exists. Run ./setup.sh status.' >&2; exit 3; }
if [[ $renew -eq 0 ]]; then
  [[ ! -e /opt/masspanel-installer/stage ]] || { echo 'A setup stage exists. Use --renew-token only if installation has not started.' >&2; exit 3; }
  # Checks run before any package, firewall, account or service changes.
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 ca-certificates curl openssl
  umask 077
  install -d -m 0700 /opt/masspanel-installer/stage
  # Exclude development state and secret files from the deployment tree.
  tar -C "$stage_root" --exclude=.git --exclude=node_modules --exclude=__pycache__ --exclude=.venv \
    --exclude=.env --exclude='.env.local' --exclude=installer.env -cf - . | tar -C /opt/masspanel-installer/stage -xf -
  chmod 0755 /opt/masspanel-installer/stage/setup.sh /opt/masspanel-installer/stage/installer/*.py /opt/masspanel-installer/stage/installer/*.sh /opt/masspanel-installer/stage/deploy/*.sh
else
  python3 /opt/masspanel-installer/stage/installer/release.py /opt/masspanel-installer/stage
fi
umask 077
token=$(openssl rand -hex 24)
expires=$(python3 -c 'import time; print(int(time.time())+14400)')
install -d -m 0750 /etc/masspanel
printf 'MASSPANEL_INSTALL_TOKEN=%s\nMASSPANEL_INSTALL_TOKEN_EXPIRES=%s\nMASSPANEL_INSTALL_STAGE=/opt/masspanel-installer/stage\n' "$token" "$expires" > /etc/masspanel/installer.env
chmod 0600 /etc/masspanel/installer.env
install -m 0644 /opt/masspanel-installer/stage/installer/masspanel-installer.service /etc/systemd/system/masspanel-installer.service
systemctl daemon-reload
systemctl enable masspanel-installer
systemctl restart masspanel-installer
printf '\nOn your computer, create an SSH tunnel (replace user@server):\n'
printf '  ssh -L 8080:127.0.0.1:8080 user@server\n'
printf '\nThen open: http://127.0.0.1:8080/#token=%s\n' "$token"
printf '\nThe token expires in four hours. No public setup port or firewall rule is opened.\n'
