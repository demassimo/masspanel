# Hosting and recovery validation — 6 December 2026

Release: **2026.12.06.2-beta**. This is additional beta acceptance, not a
commercial-readiness certification. The excluded production server was not
accessed. All native work used disposable KVM virtual machines with outbound
SMTP and the excluded host blocked. Public DNS and ACME were replaced by lab
DNS answers and a private CA; public Internet acceptance remains open.

## Changes

- Debian 13 is admitted as a **beta** installer target after native acceptance.
  PHP packages, pools, service controls, bootstrap checks and the database-tool
  socket now use the OS's PHP version: 8.3 on Ubuntu 24.04 and 8.4 on Debian 13.
  Ubuntu 22.04, Debian 12, AlmaLinux and Rocky remain installation-blocked.
- AdminNeo's upstream 5.7.0 ZIP changed at the same download URL, causing the
  pinned installer to stop. The previous reviewed ZIP is now bundled and hashed
  in the release. It retains its copyright/license headers and Apache-2.0 text.
- Nextcloud 35.0.3 and Joomla 6.2.2 use fixed versions and SHA-256 checks instead
  of moving latest releases. Extraction runs as the client, rejects traversal,
  hard links, devices, sparse files and excessive expansion, and never follows
  existing destination symlinks or overwrites existing files. Internal archive
  symlinks to ordinary files become regular copies. License-file targets are
  cached so compressed archives are not decompressed repeatedly.
- Application database creation records each successful DDL operation. Failure
  removes only newly created objects; a collision cannot delete an existing
  database or user. Utility failures no longer echo private stdin, including SQL
  credentials, into panel errors.
- Backup termination via Ctrl-C, SIGTERM or SIGHUP runs service cleanup. A second
  termination signal is ignored during restarts. `resume-services` validates the
  private journal and recovers previously active managed units after an abrupt
  interruption without needing repository credentials or claiming backup success.
- Runtime inventory now records installed mail/PHP/security packages and their
  exact source-package versions after installation and updates. This inventory
  does not itself prove corresponding-source completeness.
- The private QA CA now has proper key-usage extensions for Python 3.13's strict
  TLS verification. Production TLS validation was not weakened.

## Native results

Debian image: official Debian 13 generic amd64 cloud image, verified against its
HTTPS SHA-512 inventory:
`34df5beb4e112480ee30c205083cc0890ca2b9f27471b15dcf183799c3c5a547ce0b5fa75fcf1447a353ba077a9da1fee2820ef147027a977c57ffc3f8fe7af0`.
Each VM had 4 virtual CPUs, 5 GiB RAM and a 40 GiB disk.

| Check | Evidence |
| --- | --- |
| Regression suite | 147 Python tests pass |
| Ubuntu application installs | WordPress 7.1.5, Joomla 6.2.2 and Nextcloud 35.0.3 install using the revised helper/extractor |
| Database collisions | Real MariaDB preserves a pre-existing database and its sentinel row; a pre-existing SQL user survives while the newly created database is rolled back |
| WordPress recovery | Managed snapshot, SQL option change and 1 MiB binary-file mutation, then managed restore: original SQL value and exact file hash return; pre-restore snapshot retained |
| Backup interruption | A real backup is deliberately paused before SQL export, then receives SIGTERM. It exits unsuccessfully, restores services and retains the partial journal; `resume-services` succeeds without claiming completion |
| Debian clean installation | All ten real engine stages complete on a clean VM, including Grommunio, firewall, antivirus and private-CA HTTPS; the candidate admission check was bypassed only in the disposable harness before beta promotion |
| Debian access and hosting | Owner/client logins, real Linux accounts, domain visibility, CSRF/session checks, private-file isolation and WordPress with MariaDB pass |
| Debian mail | Authenticated SMTP on 465/587, SMTP-to-IMAP delivery, plaintext-auth rejection, wrong-password rejection, unauthorized-relay rejection, webmail password login and private internal listeners pass |
| Debian security/tools | Firewall and jails active; harmless EICAR test rejected by Rspamd/ClamAV; anonymous tools denied and authenticated file manager opens |
| Debian encrypted recovery | Snapshot `3d7c4be900a52af8b3eaa1ea9ebe587ab62bf6b03a5c686c9f855e381bff6972` passes repository data verification and staged restoration; 7,564 restored files verified |
| Separate clean Debian destination | Matching core package versions and service UID/GIDs checked before operator-directed application of the restore; original admin and two client logins, Linux password hashes and complete message hashes match, including a message with a 4 MiB attachment |
| Restored application/data | All 3,779 WordPress file hashes match; a SQL binary sentinel matches and WordPress reads its restored site name; new SMTP/IMAP delivery preserves a 1 MiB attachment |
| Signed updates, both OSes | Lab-key-signed release downloads over verified lab HTTPS, installs and passes health checks; mail package inventory is recorded |
| Failed updates, both OSes | Signed fixture corrupts the API and runtime helper then exits 42. Rollback restores application/helper/catalog hashes and working services |
| Debian reboot | Restored/upgraded server reboots; panel login, authoritative DNS and web/PHP/mail/file services work. The upstream admin API took its stop timeout on the observed reboot; shutdown latency needs further review |

The failed-update fixtures and signing private key were confined to the lab.
No release was signed with or published through production signing infrastructure.
The restore is a matching-platform, operator-directed rehearsal, not unattended
bare-metal recovery or proof of arbitrary cross-OS migration. It tests one small
SQL-backed site and several messages, not large-customer recovery time or scale.

## Storage finding and remaining gates

Hosting filesystem quotas are still **not enforced**. A native ext4 probe first
confirmed that an 8 MiB project quota rejected a 12 MiB write. The ordinary owner
then cleared the directory's project-inheritance flag, created a child directory
and successfully wrote the same 12 MiB under project ID 0. Therefore simple
project-quota tagging is unsuitable for this tenant model. Shared file-manager
ownership also makes plain per-UID quotas insufficient. No bypassable quota
implementation or automatic filesystem conversion was deployed.

Commercial release still requires tenant-wide storage enforcement, full
AlmaLinux/Rocky runtime ports with SELinux enforcing, public DNS/ACME/mail tests,
actual-runtime source/patch reconciliation, broader failure/load/recovery tests,
and operational signing, publication, security reporting and support arrangements.
See [the commercial assessment](COMMERCIAL_READINESS.md) for the remaining gates.

Upstream references: [AdminNeo 5.7.0](https://github.com/adminneo-org/adminneo/releases/tag/v5.7.0),
[Joomla 6.2.2](https://github.com/joomla/joomla-cms/releases/tag/6.2.2),
[Nextcloud archive checksum](https://download.nextcloud.com/server/releases/nextcloud-35.0.3.tar.bz2.sha256),
[Debian cloud images](https://cloud.debian.org/images/cloud/trixie/latest/).
