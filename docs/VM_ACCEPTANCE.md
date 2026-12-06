> Historical report. See the [6 December native mail repair](NATIVE_MAIL_VALIDATION.md)
> for subsequent passing native mail/provisioning checks and remaining gates.

# Ubuntu VM validation — 5 December 2026

**Partial component validation, not a full installation pass.** Grommunio
fails on a clean machine. The installer and public-feature PRs remain drafts.
No production server was used.

## Environment and scope

Ubuntu 24.04.5 amd64 cloud image; KVM; 4 virtual CPUs, 5 GiB RAM, 40 GiB disk.
Image SHA256: `04e8f2461a16a44e78a370284471f29616cdd9baf1893df25807b71f985b6c94`.
The [Ubuntu image](https://cloud-images.ubuntu.com/noble/current/) was verified
against its published SHA256SUMS. SSH was localhost-only; outbound SMTP was
blocked. All accounts and files were synthetic.

Source began at `c57e750d6bab75044c18598431faf7bc05304354`, with the fixes below.
The preflight CLI and deployment components ran on a real systemd guest. The
complete installation engine was not declared successful. Public DNS, ACME
and outside delivery were unavailable; the panel used a locally trusted
self-signed certificate. This is not evidence of public TLS working.

A Git bundle, pre-install configuration archive and updater rollback archives
were retained. The failed first VM disk was kept; corrected core installation
was repeated on a fresh disk.

## Results

| Check | Result |
| --- | --- |
| Fresh Ubuntu preflight | Initially rejected systemd-resolved's private port-53 stubs. Now recognizes only standard loopback sockets owned by the actual resolved process; unknown/wildcard listeners still fail. |
| Core installation under umask 077 | Initially denied the service user access to its Python runtime. Explicit root ownership and service-group access fixed installation on a fresh disk. |
| Core services | MassPanel, Nginx, MariaDB, PHP-FPM and BIND active. BIND and the original systemd resolver restart together with upstream resolution working. Final code leaves resolver configuration unchanged. |
| Running HTTPS API | Owner login and two real Linux/client accounts created through Nginx/Gunicorn. |
| Access controls | Client admin access and CSRF-less session deletion denied; cross-client session deletion had no effect; revoked sessions denied. Linux denied cross-client reading of a mode-0600 fixture. This is not a full PHP/webroot isolation review. |
| Panel rollback | Restored frontend bytes and SQLite state, retained accounts, removed an introduced file, and passed panel/service health checks. |
| Operations timer | Manual rollback originally left it stopped. Fixed and repeated successfully. Regression tests also cover an inactive timer and rollback to a release without the timer. |

The first rollback retest after mail installation encountered the mail package's
incomplete Nginx configuration. For the **core-only** retest, its
`grommunio-admin.conf` was moved aside inside the disposable VM. That retest does
not establish a working Grommunio rollback or full mail-server recovery.

## Reproduced mail blockers

- SMTP authentication setup fails: `saslauthd.service` is absent. The runtime
  installer omits the SASL daemon dependency.
- Postfix submission/smtps services are absent; their overrides report unmatched
  services.
- `grommunio-admin domain list` reports missing database credentials and an
  unavailable database. Database bootstrap is missing.
- Gromox HTTP fails; zcore and midb remain inactive.
- The Grommunio admin Nginx include references a missing TLS configuration file.

These require a complete native Grommunio bootstrap and another clean install.
Do not hide service failures or disable mail to obtain an installation pass.

## Remaining acceptance

Run the full engine from an exact release on a separate test server/domain.
Verify public certificates/renewal, submission, receiving, IMAP/webmail, relay
rejection, PHP/database isolation, full mail/SQL/files restore to a second clean
server, and signed upgrades/rollback. Repeat on every target OS before claiming
support. The 90 local unit tests and CI checks complement these requirements;
they do not replace them.
