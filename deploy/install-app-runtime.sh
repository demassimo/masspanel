#!/usr/bin/env bash
set -euo pipefail
test "${EUID}" -eq 0
stage=${MASSPANEL_STAGE_DIR:-/tmp/masspanel-stage}
eval "$(python3 "$stage/backend/host_runtime.py")"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends mariadb-server php${MASSPANEL_PHP_VERSION}-fpm php${MASSPANEL_PHP_VERSION}-mysql php${MASSPANEL_PHP_VERSION}-curl php${MASSPANEL_PHP_VERSION}-gd php${MASSPANEL_PHP_VERSION}-intl php${MASSPANEL_PHP_VERSION}-mbstring php${MASSPANEL_PHP_VERSION}-xml php${MASSPANEL_PHP_VERSION}-zip curl ca-certificates acl certbot bzip2
stage=${MASSPANEL_STAGE_DIR:-/tmp/masspanel-stage}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
python3 "$stage/installer/download.py" wp-cli "$work/wp"
install -m 0755 -o root -g root "$work/wp" /usr/local/bin/wp
/usr/local/bin/wp --allow-root --info >/dev/null
systemctl enable --now mariadb php${MASSPANEL_PHP_VERSION}-fpm
