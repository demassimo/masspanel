# Platform support and release gates

The portable release target is the same complete product on **Ubuntu, Debian,
AlmaLinux and Rocky Linux**: websites, per-client PHP pools, databases,
authoritative DNS, Grommunio/groupware, mail security, TLS, backups and upgrades.
A web-only installation does not meet this release requirement.

| Target (x86-64) | Native PHP profile | Current status |
| --- | --- | --- |
| Ubuntu 24.04 LTS | 8.3 | Native component installation/mail passed; public engine and recovery acceptance still required |
| Ubuntu 22.04 LTS | 8.1 | Plan, checks and installer tests; full installation blocked |
| Debian 12 | 8.2 | Plan, checks and installer tests; full installation blocked |
| Debian 13 | 8.4 | Plan, checks and installer tests; full installation blocked |
| AlmaLinux 9 | Distribution PHP / Python 3.11 | Plan, checks and installer tests; full installation blocked |
| Rocky Linux 9 | Distribution PHP / Python 3.11 | Plan, checks and installer tests; full installation blocked |

Newer releases, derivatives and ARM are rejected rather than guessed from
`ID_LIKE`. Alma/Rocky minor releases match major version 9; this does not imply
support for major version 10. Native PHP versions describe distribution packages,
not a promise that every current application supports those PHP versions.

`installer/platforms.json` is the target catalog. `platforms.py` maps package
names, web users, PHP pool paths, DNS paths and service names. Candidate metadata
is planning information; the old provisioning scripts have not yet been ported
to consume every profile. Setting the catalog status to `beta` alone is not a
valid port and must not be used as a workaround.

## Evidence collected for this installer change

Installer unit/HTTP tests and read-only plans run in disposable containers for
all six target OS versions. Base distribution package metadata was queried.
Ubuntu and Debian resolve the listed core hosting packages. AlmaLinux and Rocky
need EPEL for `certbot` and `rclone`; repository configuration and signature trust
must be implemented and tested before either platform is admitted.

Container tests do **not** validate a systemd boot, SELinux policy, firewall
behavior, actual hosting installation, mail delivery or a backup restore. CI
makes that distinction explicit. No existing customer server is a test target.

## Required work before enabling each candidate

1. Route all provisioning and privileged helper operations through the platform
   runtime paths. Remove hardcoded PHP 8.3, `www-data`, Debian BIND layout and
   package-manager assumptions. Python 3.13 no longer provides `spwd`; account
   lock checks now use NSS through `getent`, with failures treated as locked.
2. Implement and pin the full Grommunio runtime, including database bootstrap,
   SMTP authentication/relay restrictions, DKIM, webmail handoff, TLS renewal,
   spam/quarantine integration and the matching source offer. Upstream package
   availability alone is not an integrated MassPanel installation. A consistent
   verified container runtime is an option, but must be integrated with host
   networking, firewall rules and backups before enabling it.
3. Test EL-family installations with SELinux enforcing. Do not solve policy
   failures by disabling SELinux or granting the panel unrestricted root access.
4. Run clean-VM acceptance on each OS: install; reboot; owner/client login;
   cross-client isolation; PHP/database application; authoritative DNS; mail
   account creation; authenticated submission, receipt, IMAP and webmail;
   rejection of unauthorized relay; certificate issuance and renewal; updater
   rollback; complete mail/SQL/file backup and restore to a second clean VM.
5. Publish exact release artifacts, verified checksums/signatures, component
   versions, source notices and the acceptance results. Only then promote a
   candidate and advertise it as a supported full-stack platform.

Reference material: [Grommunio integration documentation](https://docs.grommunio.com/admin/manual_core/),
[Ubuntu PHP packages](https://packages.ubuntu.com/search?keywords=php-fpm),
[Debian PHP packages](https://packages.debian.org/search?keywords=fpm&suite=trixie).
These describe upstream components; they are not a MassPanel support certification.

Native Ubuntu results and package versions: [6 December validation](NATIVE_MAIL_VALIDATION.md).
Illustrated guides: [installation and operations manuals](manuals/README.md).
