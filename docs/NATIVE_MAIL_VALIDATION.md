# Native Ubuntu mail repair - 6 December 2026

The merged installer installed Grommunio packages without creating a usable mail
system. The native bootstrap now creates the protected local database/configuration,
protocol services, TLS listeners, PHP routes, Postfix SQL routing and authenticated
submission. It refuses unmanaged mail state and retains a configuration backup.
A completed bootstrap verifies health without changing credentials or certificates.

## Bugs reproduced and repaired

- Missing native package dependencies, including SASL, Postfix SQL and Nginx Brotli.
- Signing key unreadable by APT under the installer's `umask 077`.
- Empty database `domain list` exit status incorrectly treated as a failure.
- Gromox message store not enabled and IPv4-mapped exmdb ACL missing.
- Ubuntu PHP socket paths and upstream appliance Nginx port/default-server conflicts.
- Grommunio admin now listens only on localhost:8090, coexisting with the private
  setup wizard on localhost:8080.
- A fresh database uses local homeserver 0. A protected native settings file now
  selects that value; explicit migration settings and legacy fallback are preserved.
- Missing submission services, SASL socket access, and unauthenticated submission.
- Gromox TLS contexts retaining old certificates after reload. Renewal now restarts
  protocol services and reloads Postfix/Nginx, with failures propagated.
- Multi-service `systemctl is-active` false success when only one unit was active.
  Bootstrap, finalization and updater now check each required service individually.
- Service inventory includes native Redis and the message store rather than showing
  the unused appliance Redis instance as the native cache.

## Disposable VM evidence

Ubuntu 24.04.5 amd64 cloud image SHA-256:
`04e8f2461a16a44e78a370284471f29616cdd9baf1893df25807b71f985b6c94`.
Four vCPUs, 5 GiB guest memory, 40 GiB disk, KVM, isolated container networking.
Production server access and outbound SMTP were blocked outside the guest. Only
localhost SSH forwards were published. No existing customer server was contacted.

Clean core, website, DNS and native mail components completed under umask 077.
The final fixture also installed integrated tools and mail-security configuration,
set panel identity, and kept a real private wizard listening on 8080 while mail
installed. The source candidate was copied into the disposable stage; this was
not a signed public release installation or a public-ACME end-to-end engine run.

| Check | Result |
| --- | --- |
| Owner login, real helper client creation | Passed |
| Panel-created website, mailbox and SQLite database | Passed |
| Created mailbox SMTP/IMAP password login | Passed |
| Cross-client domain visibility, private file access and session ownership | Passed |
| CSRF rejection and revoked-session rejection | Passed |
| SMTP AUTH absent on 25 and before STARTTLS on 587 | Passed |
| Wrong SMTP password and unauthenticated submission rejected | Passed |
| Authenticated submission on 587 and 465 | Passed |
| Local SMTP message arrives through IMAPS | Passed |
| Unauthenticated relay rejected from the guest network interface | Passed |
| Plaintext IMAP authentication blocked | Passed |
| Internal mail/admin ports inaccessible through guest non-loopback IP | Passed |
| Webmail HTTPS login and actual password authentication | Passed |
| Real certificate helper and renewal hook replace served certificates | Passed with lab issuer |
| Panel files/SQLite rollback and operations timer restoration | Passed |
| Mail protocol health after rollback | Passed |
| Completed bootstrap preserves secrets and live configuration | Passed |
| Unit suite | 108 tests passed locally |

The certificate test substitutes only issuance with a synthetic private issuer;
actual helper configuration, hook execution, trust and hostname checks run normally.
It does **not** prove public Let's Encrypt issuance or renewability.

Captured packages: Gromox `3.14.225.m8b00a9cf-1+56.1`, Grommunio Web
`5.2.285.gc27ca9ecc-1+794.1`, admin API `1.21.104.m11ba217-1+130.1`,
Postfix `3.8.6-1ubuntu0.1`, MariaDB `1:10.11.14-0ubuntu0.24.04.1`,
Nginx `1.24.0-2ubuntu7.21`, PHP-FPM `8.3.6-0ubuntu0.24.04.14`.
Upstream repositories remain moving sources; these are observed versions, not pins.

## Automatic installer acceptance

A subsequent clean Ubuntu 24.04 VM ran all ten stages through the same engine
used by the browser form: core, web, DNS, mail, tools, mail security, host security,
identity, certificates and final health. No operator service-configuration steps
were needed. DNS answers and certificate issuance were explicit lab fixtures;
all provisioning, service checks, HTTPS trust and administrator login ran normally.
This does not validate public DNS propagation or Let's Encrypt issuance.

The corrected run passed:

- Completion marker only after all ten stages, protected log redaction and a
  SHA-256-verified pre-install configuration archive.
- UFW with the SSH/hosting/mail/DNS ports, Fail2ban jails and persistent panel
  address block lists; the updater does not enable a competing firewall manager.
- Rspamd-to-ClamAV rejection of the harmless EICAR test attachment.
- Anonymous tool access denied and authenticated file-manager access successful.
- Saved public IPv4 used for a panel-created zone instead of the VM's NAT address.
- The client, mail delivery, protocol, webmail and isolation checks above.
- Reboot with a running system, firewall/jails, antivirus rejection, authenticated
  file manager, mail login/delivery, webmail and required hosting services intact.

The lab's updater timer was disabled after the final health stage to prevent
external update requests. DNS/ACME were simulated; public Internet mail remained
blocked. VM disks, configuration archives and Git bundles were retained privately.

`qa/native_installer_engine_smoke.py` exercises the full engine on a fresh
`masspanel-lab` VM with the verified release extracted at `/home/lab/stage`.
It uses `qa/native_lab_issuer.py` to replace Certbot **inside that disposable VM**
with a private test issuer. Both require root and `MASSPANEL_DISPOSABLE_TEST=1`.
Run `qa/native_automatic_setup_smoke.py` after completion and after reboot to check
the archive, firewall, scanner, public address and authenticated tool access.

## Reproducing the mail checks

The native scripts deliberately require root, hostname `masspanel-lab`, and
`MASSPANEL_DISPOSABLE_TEST=1`. Never run them on a customer server. They create or
reset synthetic fixtures and mail credentials. `native_panel_smoke.py` expects a
fresh fixture and the root-only `/root/lab-panel-password` produced by lab setup.

- `qa/native_panel_smoke.py`: owner/client provisioning and isolation, mailbox login.
- `qa/native_mail_smoke.py`: actual SMTP, IMAP, delivery, relay, private ports and webmail.
- `qa/native_mail_certificate_smoke.py`: actual certificate helper and renewal hook
  with a private synthetic issuer; never run against a production certificate.

Keep test logs, configuration archives and VM disks private: they can contain
infrastructure details. Backups and the pre-change Git bundle were retained.

## Remaining release gates

Public DNS/ACME, external mail deliverability, full mail/SQL restore onto a second
machine, signed live upgrades, exhaustive
application/security integration, mailbox quota enforcement and other-OS runtimes
remain unvalidated. The older [VM report](VM_ACCEPTANCE.md) is historical evidence
of the failure that prompted this repair. Do not promote OS candidates or claim
production readiness based on container CI or this native-component report alone.

The [illustrated manuals](manuals/README.md) use real lab screenshots and describe
these boundaries. Upstream references: [native installation](https://docs.grommunio.com/admin/installation/)
and [core administrator manual](https://docs.grommunio.com/admin/manual_core/).
