# Automatic maintenance

The installer and updater enable `masspanel-maintenance.timer`. It starts after boot and wakes every five minutes (plus up to 30 seconds of jitter). No GeoIP key, manual download or cron setup is needed on a fresh install. Existing installations receive the same defaults on update.

In **Getting started → Automatic maintenance**, administrators see each job's last run, next run and result. Pause/resume controls persist across restarts. Queue now requests a run at the next timer tick; it does not block the web request. A running job holds a lock so uploads, controls and another worker cannot race. Failed jobs retry after 15 minutes with exponential backoff up to a day. Failures and overdue jobs appear in Server alerts and existing configured alert webhooks.

| Job | Automatic behavior |
| --- | --- |
| Country map | Check daily for the current monthly DB-IP Country Lite MMDB. Download over HTTPS, bound compressed and decompressed sizes, validate metadata and IPv4/IPv6 records, then replace the file atomically. Retain the previous valid database. |
| Panel recovery | Every day, create an online SQLite snapshot, verify database integrity and archive readability, and retain seven private local archives. Includes the panel encryption key needed to recover encrypted panel settings. |
| Website defaults | Every hour, give eligible websites without a schedule a daily local file backup, staggered from 02:00–04:59 server time, retaining up to three copies within package limits. Existing schedules, paused schedules and schedules deleted after discovery are respected. |
| Certificates | Check panel, imported and Certbot-managed certificate files daily for expiry within 30 days. Check the existing Certbot renewal timer. Report problems; do not replace imported certificates or custom renewal hooks. |

DB-IP data is approximate and licensed under CC BY 4.0. Attribution remains on the map. [DB-IP download and license](https://db-ip.com/db/download/ip-to-country-lite). IP lookups happen locally; visitor IPs are never sent to DB-IP. HTTPS authenticates the download; the saved SHA-256 is a provenance check, not a provider signature. If the month's file is temporarily unavailable, the previous database stays live while the job retries.

A custom MMDB without matching MassPanel provider provenance is preserved and automatic replacement pauses. A successful manual upload also pauses updates. To switch a custom database back to the free provider, back it up, move `country.mmdb` out of `/var/lib/masspanel/geoip`, then resume the job. Do not remove the source metadata of an automatically managed file.

Pausing website-default setup does **not** pause existing backup schedules. Manage those in Backups. Changes to package eligibility are picked up at the next setup run for uncovered sites. A removed domain can receive defaults if created again.

Panel archives live in `/var/lib/masspanel/maintenance/backups` with mode 0600 inside private directories. They contain credentials and must remain private. For panel recovery, stop MassPanel and its workers, restore `masspanel.db` and the `MASSPANEL_SECRET_KEY` value from `recovery.json` together, ensure MassPanel owns its database, and start services. Retain existing configuration and code compatible with that database. Test recovery on an isolated installation before production restoration.

These local archives do **not** cover hosted SQL databases, mailbox data, operating-system configuration or loss of the server. Website backups cover files. Configure and test separate full-system and off-server backups. MassPanel does not automatically restore data, delete client accounts, change DNS at external providers or apply application upgrades. Those actions need deployment-specific inputs or administrator decisions.

Diagnostics: `systemctl status masspanel-maintenance.timer`, `journalctl -u masspanel-maintenance.service`, and the maintenance card. The worker runs as the MassPanel service user; narrowly scoped certificate inspection and backup cron synchronization use the existing privileged helper. Certificate checks inspect files, not the certificate served by every external endpoint. Existing custom renewal methods may need operator verification if they do not use `certbot.timer`.
