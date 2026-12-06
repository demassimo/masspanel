# Recovery (development preview)

Three different recovery mechanisms exist. Do not confuse their coverage:

| Mechanism | Coverage | Limits |
| --- | --- | --- |
| Backups / scheduled backups | Website files, local or FTP/SFTP/Drive/S3 | Does not include SQL, mail or account configuration |
| WordPress recovery | One managed WordPress site's files and database | Local root-protected snapshots; no automatic expiry; not a full client backup |
| `masspanel-recovery` | Encrypted server recovery set with SQL, Gromox stores, Linux identities and configuration | Requires maintenance; restoration stages files; operator must rehearse application recovery |

## Encrypted server recovery sets

The installer installs Restic and `/usr/local/sbin/masspanel-recovery`. Create a
root-owned mode-0600 `/etc/masspanel/recovery.json` and a separate mode-0600
password file. Store another copy of the repository password off this server;
losing it makes encrypted backups unusable. Example configuration (placeholders):

```json
{
  "repository": "s3:https://s3.example.com/your-bucket/masspanel",
  "password_file": "/etc/masspanel/recovery-password",
  "environment": {
    "AWS_ACCESS_KEY_ID": "YOUR_ACCESS_KEY",
    "AWS_SECRET_ACCESS_KEY": "YOUR_SECRET_KEY",
    "AWS_DEFAULT_REGION": "YOUR_REGION"
  }
}
```

A separate mounted backup volume or another supported Restic repository can
also be used. Never place a local repository beneath an included source path.
Restrict bucket access, enable object versioning/retention where appropriate,
and test against your storage provider before relying on it.

1. Run `masspanel-recovery plan` to inspect paths and services that will pause.
2. Run `masspanel-recovery init` once for a new repository.
3. Schedule a maintenance window; pause any additional application writers,
   imports, external jobs and direct database writes not managed by MassPanel.
4. Run `masspanel-recovery backup --maintenance-window`. The tool pauses known
   writers, captures a logical SQL dump and consistent panel SQLite copy, records
   package versions and identities, and snapshots the complete `/var/lib/masspanel` state, mail stores/configuration in
   the same window. It restarts previously active services even after a failure.
5. Retain the exact snapshot ID. The command reads repository data for integrity
   verification. This does **not** prove that mail and databases can be restored.
6. Run `masspanel-recovery restore-stage SNAPSHOT_ID /srv/rehearsal-NEW` on an
   isolated test machine with sufficient disk space. The target must not exist.
   Restic verifies the restored files. No running system files are overwritten.

On failure, inspect `/var/lib/masspanel-recovery/current/services.json` and the
service states before retrying. The partial work directory is deliberately kept;
it contains private SQL and identity information. Do not upload it to support.
Full backups are not scheduled automatically because they interrupt services.

The CLI handles Ctrl-C, SIGTERM and SIGHUP by aborting the active operation and
restarting paused services; another termination signal is ignored during that
restart. SIGKILL, kernel failure and power loss cannot run cleanup. After such
an interruption, stop any remaining backup process and inspect its log, then run
`masspanel-recovery resume-services`. This uses the locked, root-private service
journal to restart only previously active managed units. It needs no repository
credentials, retains the partial work directory, and never marks the backup as
complete or removes repository locks. Check services and repository integrity
before moving the retained partial directory aside and retrying.

## Disaster-recovery rehearsal

Provision an isolated destination with matching OS, MassPanel, MariaDB and
Grommunio package versions recorded in the manifest. Block outbound delivery to
real recipients during rehearsal. Take a destination snapshot before applying
restored data. Compare UID/GID allocations and account names: never overwrite
`/etc/passwd`, `/etc/shadow`, `/etc/group` or `/etc/gshadow` wholesale on a new host.
Recreate only the required client identities and preserve their original hashes,
IDs and memberships after resolving collisions.

With application writers stopped, restore reviewed configuration, client homes,
Gromox stores, SQL databases/grants and the consistent `current/panel.sqlite`
copy. Copy that SQLite file to the panel's database location with correct
ownership; do not reuse stale WAL/SHM files. After restoring MariaDB system
tables/grants, run `mariadb -e "FLUSH PRIVILEGES"` before starting the mail
services; otherwise cached destination grants can reject the restored service
passwords. Confirm `gromox-istore` and the configured mail services are healthy. Inspect hostname/IP-specific settings,
TLS keys, DNS and service credentials before starting services. Follow the
[upstream Grommunio recovery procedure](https://docs.grommunio.com/guides/backup-restore/)
for matching directory rows and mailbox stores. The snapshot alone does not
install software or reconfigure a different OS.

Verify: original client login; ownership boundaries; website content and a real
SQL query; mailbox counts, folders, dates and attachment bytes; isolated send and
receive; DNS answers; certificate trust; and the next backup. Record actual
results and do not publish a supported-restore badge until they pass.

Selective client restore and automatic conflict-safe identity/database/mail
recreation are **not implemented** in this preview. Do not use a full server SQL
dump to restore one client onto a shared server. cPanel/Plesk import and
cross-OS full recovery are also unvalidated.

## WordPress snapshots

Managed updates first pause WordPress using its maintenance mode and create
checksummed files and SQL snapshots under `/var/lib/masspanel-wordpress`.
Backup failure prevents the update. A restore requires the current password and
second factor and first creates a pre-restore snapshot. SQL and filesystem
changes are not one atomic transaction; inspect failures before retrying. Pause
external cron, queues and writers during backup/restore. Test this flow on an
expendable WordPress installation before live use. Local snapshots consume disk
until an operator removes them; keep an off-server recovery set as well.
