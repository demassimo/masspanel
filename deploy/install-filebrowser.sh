#!/usr/bin/env bash
# Upgrade the managed file service with a private, stopped-writer backup.
set -Eeuo pipefail
test "${EUID}" -eq 0
stage=${MASSPANEL_STAGE_DIR:-/tmp/masspanel-stage}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
python3 "$stage/installer/download.py" filebrowser "$work/filebrowser"
config=/etc/masspanel/filebrowser.yaml
for path in "$config" /var/lib/masspanel/filebrowser /usr/local/bin/masspanel-filebrowser; do
  test ! -L "$path" || { echo "Refusing symlink: $path" >&2; exit 1; }
done
legacy=false
if test -f "$config" && grep -q 'database: "' "$config"; then
  expected=6f98a79ede1d9ed7d6ca170572b9465b00bb185f1b34daca0679afeac85d25e4
  actual=$(sha256sum "$config" | cut -d ' ' -f 1)
  if test "$actual" != "$expected"; then
    echo 'Custom v1 FileBrowser configuration detected. Convert it using the upstream v2 migration guide before retrying; no running service was changed.' >&2
    exit 1
  fi
  legacy=true
fi
was_active=false
systemctl is-active --quiet masspanel-filebrowser && was_active=true
install -d -m 0700 /var/backups/masspanel-filebrowser
backup=$(mktemp -d /var/backups/masspanel-filebrowser/upgrade-XXXXXXXX)
paths=()
for path in etc/masspanel/filebrowser.yaml var/lib/masspanel/filebrowser usr/local/bin/masspanel-filebrowser etc/systemd/system/masspanel-filebrowser.service; do
  if test -e "/$path"; then paths+=("$path"); fi
done
if $was_active; then systemctl stop masspanel-filebrowser; fi
if test "${#paths[@]}" -eq 0; then paths=(--files-from /dev/null); fi
if ! tar --acls --xattrs --numeric-owner -czf "$backup/before.tar.gz" -C / "${paths[@]}"; then
  if $was_active; then systemctl start masspanel-filebrowser; fi
  exit 1
fi
rollback() {
  result=$?
  trap - ERR
  systemctl stop masspanel-filebrowser || true
  rm -rf /var/lib/masspanel/filebrowser
  rm -f /etc/masspanel/filebrowser.yaml /usr/local/bin/masspanel-filebrowser /etc/systemd/system/masspanel-filebrowser.service
  tar --acls --xattrs --numeric-owner -xzf "$backup/before.tar.gz" -C /
  systemctl daemon-reload
  if $was_active; then systemctl start masspanel-filebrowser; fi
  echo "FileBrowser migration failed. Previous files restored; backup: $backup" >&2
  exit "$result"
}
trap rollback ERR
install -d -m 0750 -o masspanel -g masspanel /var/lib/masspanel/filebrowser
install -m 0755 -o root -g root "$work/filebrowser" /usr/local/bin/masspanel-filebrowser
if $legacy || ! test -f "$config"; then
  install -m 0640 -o root -g masspanel "$stage/deploy/filebrowser-config.yaml" "$config"
  if $legacy && test -f /var/lib/masspanel/filebrowser/filebrowser.db; then
    sed -i '/path:.*filebrowser.sqlite/a\    migrateFrom: /var/lib/masspanel/filebrowser/filebrowser.db' "$config"
  fi
fi
chown root:masspanel "$config"; chmod 0640 "$config"
chown -R --no-dereference masspanel:masspanel /var/lib/masspanel/filebrowser
# Existing hosting accounts need the same parent-directory access as new ones.
python3 - <<'PYTHON'
import pwd, re, subprocess
from pathlib import Path
for account in pwd.getpwall():
    if re.fullmatch(r'[a-z][a-z0-9_-]{2,31}',account.pw_name) and account.pw_dir == '/home/'+account.pw_name and (Path(account.pw_dir)/'domains').is_dir():
        subprocess.run(['setfacl','-m','u:masspanel:r-x',account.pw_dir],check=True)
PYTHON
install -m 0644 "$stage/deploy/masspanel-filebrowser.service" /etc/systemd/system/masspanel-filebrowser.service
systemctl daemon-reload
systemctl enable --now masspanel-filebrowser
curl --fail --silent --show-error --unix-socket /run/masspanel-filebrowser/filebrowser.sock http://localhost/file-tool/ >/dev/null
if $legacy; then
  sed -i '/^[[:space:]]*migrateFrom:/d' "$config"
  systemctl restart masspanel-filebrowser
  curl --fail --silent --show-error --unix-socket /run/masspanel-filebrowser/filebrowser.sock http://localhost/file-tool/ >/dev/null
fi
trap - ERR
echo "FileBrowser installed; previous state retained at $backup"
