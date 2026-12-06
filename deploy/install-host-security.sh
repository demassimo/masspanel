#!/usr/bin/env bash
set -Eeuo pipefail
test "${EUID}" -eq 0
stage=${MASSPANEL_STAGE_DIR:-/tmp/masspanel-stage}
# Never enable a competing firewall manager over an existing one.
if systemctl is-active --quiet firewalld; then
  echo 'Existing firewalld policy requires review before UFW can be configured.' >&2
  exit 1
fi
export DEBIAN_FRONTEND=noninteractive
apt-get install -y --no-install-recommends ufw nftables fail2ban python3-systemd
# Preserve all configured SSH ports, including provider-specific ports.
ssh_ports=$(/usr/sbin/sshd -T | awk '$1 == "port" {print $2}')
test -n "$ssh_ports"
for port in $ssh_ports; do
  [[ "$port" =~ ^[0-9]+$ ]] && (( port >= 1 && port <= 65535 ))
  ufw allow "$port/tcp"
done
for port in 25 53 80 110 143 443 465 587 993 995 8443; do ufw allow "$port/tcp"; done
ufw allow 53/udp
ufw default deny incoming
ufw default allow outgoing
ufw --force enable
install -m 0644 -o root -g root "$stage/deploy/fail2ban/masspanel-auth.conf" /etc/fail2ban/filter.d/masspanel-auth.conf
install -m 0644 -o root -g root "$stage/deploy/fail2ban/grommunio-web-auth.conf" /etc/fail2ban/filter.d/grommunio-web-auth.conf
install -m 0644 -o root -g root "$stage/deploy/fail2ban/masspanel.local" /etc/fail2ban/jail.d/masspanel.local
# Ubuntu's packaged web configuration can use another log name. Create the
# monitored log now so Fail2ban never silently skips the webmail jail.
install -d -m 0755 /var/log/nginx
touch /var/log/nginx/nginx-web-error.log
install -m 0755 -o root -g root "$stage/deploy/masspanel-fail2ban-ignore" /usr/local/libexec/masspanel-fail2ban-ignore
printf '[sshd]\nport = %s\n' "$(echo "$ssh_ports" | paste -sd, -)" > /etc/fail2ban/jail.d/masspanel-ssh.local
chmod 0644 /etc/fail2ban/jail.d/masspanel-ssh.local
# Seed the panel's block lists, then restore only its table at boot. Never
# flush the host's full ruleset (which would erase UFW and Fail2ban rules).
printf '{"operation":"firewall_status"}' | /usr/local/libexec/masspanel-helper >/dev/null
install -m 0644 "$stage/deploy/masspanel-firewall.service" /etc/systemd/system/masspanel-firewall.service
systemctl daemon-reload
systemctl enable --now masspanel-firewall
fail2ban-client -t
systemctl enable --now fail2ban
systemctl restart fail2ban
for attempt in {1..30}; do
  if fail2ban-client ping >/dev/null 2>&1; then break; fi
  sleep 1
done
fail2ban-client ping
ufw status | grep -q '^Status: active'
