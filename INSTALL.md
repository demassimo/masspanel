# Install MassPanel

MassPanel remains a public beta. The executable full-stack installer currently
accepts **clean Ubuntu 24.04 or Debian 13 x86-64 servers**. Ubuntu 22.04, Debian 12,
AlmaLinux 9 and Rocky Linux 9 have explicit planning profiles and container
checks, but installation is intentionally blocked until their **complete hosting
and Grommunio stack** is validated. See [platform status](docs/PLATFORMS.md).
No web-only release is planned for those platforms.

Use a clean server with at least 4 GB RAM, 15 GiB free disk and a public static
IPv4 address. Existing hosting panels, database/mail installations and occupied
service ports are rejected. This installer is not a migration tool and never
uninstalls another panel. Prepare unproxied, single-address DNS A records for two
different hostnames, e.g. `panel.example.com` and `mail.example.com`. Configure the
mail hostname's PTR record with your provider. Provider firewall rules must allow
HTTP/HTTPS, authoritative DNS TCP/UDP 53, and your required mail ports.

## Inspect before changing the server

Download a versioned release from [GitHub Releases](https://github.com/demassimo/masspanel/releases).
Verify its release signature using the separately trusted signing key and verify
the published archive checksum before extracting it. The internal manifest detects
changed/missing files; it is not an independent proof of publisher authenticity.
Do not pipe an unverified remote script into a root shell.

```bash
tar -xzf masspanel-VERSION.tar.gz -C /path/to/empty-release-directory
cd /path/to/empty-release-directory
./setup.sh plan
sudo ./setup.sh check
```

`plan`, `check` and `status` do not install packages, alter configuration or start
services. `check` exits 2 if a requirement fails. A preview of another OS is also
read-only; the target override cannot be used to install on a different OS:

```bash
./setup.sh plan --os rocky:9
./setup.sh plan --os debian:13
```

## Browser installation through SSH

```bash
sudo ./setup.sh
```

The wizard listens only on `127.0.0.1:8080`. It does not open a public firewall
port. From your computer, leave this SSH tunnel open:

```bash
ssh -L 8080:127.0.0.1:8080 user@server
```

Open the localhost URL printed by setup. Its single-use token expires after four
hours; it is carried in the URL fragment and Authorization header, not server
request logs. Enter the public IPv4 address, hostnames, administrator account,
password (at least 16 characters), company name and certificate email. The
password travels inside the encrypted SSH connection. If an unused wizard token
expires, `sudo ./setup.sh --renew-token` verifies the saved release and restarts
the wizard with a new token. Renewal is refused once installation has started.

Choose **Install everything** once. From these details the installer automatically:

- Saves a verified pre-install configuration backup and installs the panel, Nginx,
  PHP, MariaDB, authoritative DNS, Grommunio and mail services.
- Installs the file/database tools, Rspamd and ClamAV with signature updates.
- Configures UFW for hosting/mail/DNS and all SSH ports reported by `sshd -T`,
  installs Fail2ban and persists MassPanel address block lists across reboots.
- Saves your public IPv4 for DNS defaults, applies your branding and administrator
  credentials, requests panel/mail certificates and checks the running services.

No separate service-configuration commands are required after a successful run.
You still create customer accounts, domains, mailboxes and backup destinations in
MassPanel. Registrar DNS/delegation, provider PTR records and provider firewalls
remain external prerequisites; the installer cannot change those without access
to those accounts. It does not import another panel's customers automatically.

The browser and CLI use the same validation, process lock, backup, journal and
installation engine. Closing the browser does not erase the installation journal.
On service restart, the wizard reports the persisted result and will not start a
second installation over partial data.

## Unattended CLI installation

Create `/root/masspanel-config.json` with these non-secret fields:

```json
{
  "panel_host": "panel.example.com",
  "mail_host": "mail.example.com",
  "public_ip": "YOUR_PUBLIC_IPV4",
  "admin_user": "admin",
  "cert_email": "owner@example.com",
  "panel_name": "Example Hosting"
}
```

Put the administrator password in a separate root-owned file with mode `0600`.
Do not put it in a command argument, committed configuration or shell history.

```bash
sudo ./setup.sh install --config /root/masspanel-config.json \
  --password-file /root/masspanel-password --accept-changes
```

`--accept-changes` confirms installation on this clean server. It cannot bypass
OS, conflict, DNS, architecture or release-integrity checks. No `--force` option
exists. Delete the password input file after successful installation using your
normal credential-handling process; the installer does not delete operator files.

## Progress, recovery and backups

```bash
sudo ./setup.sh status
sudo tail -f /var/lib/masspanel-installer/install.log
```

The protected journal records completed steps, the current/failed step, source
digest and recovery location. A configuration archive is saved and read back
before service provisioning begins. **This archive covers pre-install
configuration, not customer files, databases, mail or a whole disk.** Take a
provider/VM snapshot before installation. A complete success marker is written
only after service, HTTPS, administrator-login and sudo-helper checks pass.

A failure retains the log and backup. The installer deliberately does not retry
steps blindly, reset admin credentials, erase mail stores, or automatically
restore old configuration over newly written data. Restore the clean VM snapshot
or investigate the failed stage before a reviewed recovery. Do not delete the
journal simply to force a retry. The current engine has no automatic resume.

For ongoing installations, use the separately signed updater described in
[UPDATES.md](UPDATES.md); rerunning setup is not an upgrade path. MassPanel's
website backup UI currently archives website files. Maintain and test independent
mail-store, SQL, configuration and off-server backups as well.

## Building a development release

The installer accepts an inventoried release rather than an arbitrary working
folder, avoiding accidental publication of untracked passwords or runtime data.

```bash
python3 tools/build-release.py /tmp/masspanel-development.tar.gz
mkdir /tmp/masspanel-development
tar -xzf /tmp/masspanel-development.tar.gz -C /tmp/masspanel-development
python3 /tmp/masspanel-development/installer/release.py /tmp/masspanel-development
```

Only tracked files are packaged. Stage new source files in Git before a development
build. Public release builds must use `--require-clean`, pass the complete OS
acceptance matrix, and be signed with the established release-signing process.
The local build command produces a checksum, not a release signature.
