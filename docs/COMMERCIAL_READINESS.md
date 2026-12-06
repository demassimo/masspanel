# Commercial release assessment — 6 December 2026

**Decision: remain beta. Do not advertise general commercial availability or
full Ubuntu/Debian/AlmaLinux/Rocky support yet.** Passing the tests below is
necessary evidence, not certification that every feature or workload is safe.
No production customer server was accessed during this assessment.

## Follow-up: 2026.12.06.3-beta

Hosting filesystem mutations now run as the client, and workspace bind mounts
use pinned descriptors. Native symlink/mount-swap checks on Ubuntu and Debian,
shared file access, application installation and WordPress recovery pass. The
suite has 167 tests. [Evidence and limits](TENANT_FILESYSTEM_VALIDATION.md).
Storage enforcement and the other commercial release gates remain open.

## Follow-up: 2026.12.06.2-beta

The follow-up closes additional installer, application data-loss and backup
interruption issues. Debian 13 now joins Ubuntu 24.04 as a beta install target
following clean native installation, hosting/mail, separate-VM recovery,
signed-update/rollback and reboot checks. All public DNS/ACME and Internet mail
checks remain outstanding. [Detailed results and limits](HOSTING_READINESS_VALIDATION.md).

The regression suite now has **147 passing Python tests**. New native checks
also demonstrate safe MariaDB collision handling, complete WordPress SQL/file
restoration and preserved passwords/mail/SQL on a separate Debian installation.
Storage enforcement remains open: the attempted ext4 project-quota design was
rejected after an ordinary user bypassed inheritance in the lab.

The evidence below describes the preceding release unless updated by the
follow-up report. Neither release is ready for general commercial promotion.

## Fixes in this release

- Updated Flask, cryptography and dnspython after dependency advisory findings;
  pinned the tested transitive Python runtime as well. CI now audits the Python
  requirements and checks npm for high/critical advisories.
- Mailbox creation and changes now apply Grommunio send, receive and storage
  quota properties. Values are converted from MiB to KiB. A zero panel limit
  removes the properties: setting Grommunio properties to zero would block mail.
  Storage has a small allowance for internal objects; this is not a filesystem
  hard limit. Existing mailbox rows are not silently rewritten during upgrades;
  save their quota settings to apply the recorded limit to Grommunio.
- Mailbox passwords use the native CLI's private stdin input. WordPress database
  passwords use its prompt input. Nextcloud/Joomla install arguments enter PHP
  through stdin instead of the operating system command line. Newline mailbox
  passwords are rejected before mutation. Linux account passwords also reject
  control characters before invoking the account tools.
- FileBrowser Quantum is pinned to 2.1.0-stable, addressing the upstream scope/
  symlink vulnerabilities affecting the previously bundled version. It runs as
  the unprivileged panel account, uses a private Unix socket, and has writable
  hosting paths within its systemd sandbox. Hosting home traversal ACLs are
  applied without making those homes publicly readable.
- The managed v1 FileBrowser configuration/database migrates to v2 with a private
  backup taken while stopped. Startup failure restores the previous state.
  Customized v1 configurations are detected before changes and require the
  upstream migration procedure; they are not overwritten. Existing v2 config is
  retained. Backups live under `/var/backups/masspanel-filebrowser` and are not
  automatically pruned.
- WP-CLI, FileBrowser and AdminNeo installer downloads use a reviewed version/
  SHA-256 catalog, HTTPS-only redirects, size limits and private staging. The
  AdminNeo digest was recorded from its HTTPS download; this is not an upstream
  cryptographic signature. Optional application download/provenance review is
  still a release gate.
- Added the missing Ed25519 update-release builder. It verifies the source
  inventory, keeps private keys outside the package, refuses output overwrite,
  and rejects prerelease versions on the stable channel. It does not publish.
- Updates stop the panel and file service before snapshots, preserve rollback
  outcomes, include more affected configuration and file-service state, and
  handle prerelease ordering. Snapshot failure resumes previously active panel/
  file services. Fixed the mail-security install stage path during updates.
- Full recovery now includes all `/var/lib/masspanel` state and stops activation
  sockets as well as services/timers. The restore guide explicitly reloads
  MariaDB grants before restarting mail.

## Evidence

All native checks used disposable Ubuntu 24.04 VMs. Their networks blocked the
excluded production host and external SMTP. Public DNS and certificate issuance
were replaced with the previously documented private lab DNS/CA fixtures.

| Check | Result and boundary |
| --- | --- |
| Python regression suite | 131 tests pass, including real OpenSSL signature verification, changed artifact/source rejection, password transport, quotas and backup failure behavior |
| Python advisory scan | No known advisories returned for the pinned requirements or installed lab runtime at assessment time; not a whole-OS security audit |
| Frontend | Production build passes; npm audit reports zero vulnerabilities at assessment time |
| Native mailbox quota | Original password authenticates; IMAP APPEND reaches `OVERQUOTA`; removing the limit permits APPEND again. SMTP send/receive threshold behavior needs broader acceptance |
| FileBrowser migration | Managed v1 database/config upgrades and restarts; simulated service startup failure restores the working service |
| FileBrowser access | Client reads, creates and deletes within its own domain; traversal, escaping symlink read/write, forged administrator headers and access to admin settings are denied; administrator workspace remains accessible |
| Applications | Real WordPress 7.1.5, Joomla 6.2.2 and Nextcloud 35.0.3 installations complete using the revised secret transport |
| Encrypted recovery | Restic backup and full-data check pass; staged restore verifies 3,912 files in the fixture |
| Recovery into separate empty installation | Synthetic client identity, original admin/client/mail passwords, directory SQL rows, website hash and four complete message-body hashes match the source; panel SQLite integrity passes |
| Restored mail delivery | Authenticated SMTP submission and IMAP receipt work; new binary attachment bytes match |
| Signed update | Lab-key signed source-inclusive release installs, updates the runtime and passes health checks |
| Failed signed update | A signed fixture deliberately corrupts the API and exits; rollback restores the prior version, removes the introduced file and passes health checks |

Recovery was an operator-directed rehearsal following `RECOVERY.md`, not an
automatic bare-metal restore. It used a matching preinstalled OS/package base
with no client accounts, and small synthetic data. It does not establish large
mailbox recovery time, arbitrary hardware migration, per-client SQL application
restore or unattended disaster recovery. Update signatures used an ephemeral
lab key; production signing-key custody/publication was not validated. OS
package upgrades and external service changes are not completely transactional.

The native smoke scripts in `qa/native_*_smoke.py` are lab tools, not production
health endpoints. The new mail-quota, filebrowser and application scripts require
root, hostname `masspanel-lab`, `MASSPANEL_DISPOSABLE_TEST=1`, a seeded
`democlient`/`example.test` fixture, private CA at `/root/lab-issuer/ca.crt` and a
mode-0600 `/root/masspanel-lab-input.json` containing synthetic `password`,
`client_password` and `mail_password` values. They create test data and must not
run on a customer host.

## Remaining release gates

1. **Full runtime ports:** Debian 12, AlmaLinux, Rocky Linux and Ubuntu 22.04 remain
   installation-blocked. Debian 13 has completed the beta native acceptance in
   the follow-up report. Complete and validate their native service paths,
   package repositories, firewall and SELinux behavior. Current Python pins need
   Python 3.11 or later. Container package checks are not native OS acceptance.
2. **Public hosting/mail acceptance:** validate authoritative public DNS, ACME
   issuance/renewal, PTR, SPF/DKIM/DMARC, outbound/inbound delivery, relay rejection
   and webmail/client behavior using a separate public lab host and test domain.
3. **Capacity and recovery:** implement/test account filesystem quota enforcement
   across PHP, SFTP and file-manager writers; the current hosting storage view is
   accounting. Rehearse per-client SQL/application restores, large mailbox and
   attachment recovery, interrupted backups, off-host retention and recovery
   time/data-loss objectives. Exercise upgrades under concurrent workload and
   failure at each deployment stage.
4. **Provenance and security:** reconcile the actual installed Grommunio package
   versions/patches with corresponding-source artifacts; the older source lock
   must not be represented as proof for every current runtime. Finish optional
   application download/extraction review and a broader tenant/helper security
   assessment. Clean dependency scans alone do not close these gates.
5. **Release operations:** validate production signing-key custody, publish the
   signed release/source artifacts and test the actual update endpoint. Confirm
   a monitored private security-report address and support contact, response
   expectations, incident procedure and supported deployment policy.

Public promotion must describe the project as beta until these gates pass.
The requested four-OS, full-hosting product is not complete yet.

References: [FileBrowser advisory](https://github.com/gtsteffaniak/filebrowser/security/advisories/GHSA-823x-gh7f-grmf),
[FileBrowser v2 migration](https://filebrowserquantum.com/en/docs/getting-started/v2/migration/),
[Grommunio recovery](https://docs.grommunio.com/guides/backup-restore/).
