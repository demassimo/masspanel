# Hosting health and recovery rehearsals

Open **Hosting health** from the dashboard, or scroll to it in **Getting started**. These controls and server-wide reports are administrator-only. Existing client access restrictions still apply to email diagnostics.

## Website availability

New and existing managed websites are monitored automatically by the operations worker. Each site is due every five minutes, with at most six due websites processed per worker run, oldest first. Checks use the root page, follow at most three redirects within the same domain or its `www` alias, and verify trusted HTTPS when configured. Public DNS addresses are validated and pinned before connecting. Private/reserved addresses, nonstandard ports, HTTPS downgrades and arbitrary redirect destinations are not followed. External redirects count as a reachable response; their destination is not tested.

Each card shows the latest result, response time, certificate days remaining, recent samples and 24-hour successful-sample percentage. History is retained for 30 days. Three consecutive failed checks open an incident; the next successful check records recovery. Suspended sites are skipped. Pause/resume and Check buttons control the background queue; they do not restart services or rewrite website configuration. The existing operational-alert and configured webhook system receives incident and recovery events.

This is a check from this server, not a worldwide uptime SLA. The server cannot report while it is offline. Missing samples and paused periods are excluded from the percentage; check the sample count and timestamps. One resolved address is sampled, so this does not verify every load-balancer endpoint or both IP families. HTTP 2xx/3xx is considered reachable; a healthy login-only site returning 401/403 may need monitoring paused. MassPanel health-check requests are excluded from website traffic analytics. Bodies are not downloaded or retained, and application login, content correctness and transactions are not tested. Each website subprocess has a 35-second maximum; large fleets or slow failures can delay the nominal interval.

## Mail diagnostics

Local SMTP ports 25 and 587 and IMAP port 993 receive hourly greeting and hostname-verified TLS checks. These do not send messages or authenticate as a client. SMTP greeting mismatches and certificates within 14 days of expiry are flagged. The configured mail hostname must be covered by the certificate. The server's public PTR and forward DNS should agree with its outgoing mail identity.

**Email DNS diagnostics** checks MX (including null MX), a single SPF record and unsafe `+all`, DMARC policy, DKIM public key structure/size, mail hostname and forward/reverse DNS consistency. `auto` tries `mail`, `x` and `default`; enter a custom selector if your signer uses another. RSA and Ed25519 public keys are recognized. A published key is not proof that messages are signed with it. The checks do not evaluate SPF include chains, message authentication alignment, spam reputation, outbound port 25 to remote receivers, or inbox placement. DMARC inheritance from a parent domain is not evaluated; a domain without its own record may still inherit policy.

Reference: [Gmail sender requirements](https://support.google.com/mail/answer/81126).

## Backup restore rehearsals

By default, MassPanel queues each site's latest local website-file backup and processes one queued rehearsal per worker run. The operation opens the archive without following a symlink, computes its SHA-256 fingerprint, restores regular files into a private temporary directory, and reads them back to compare checksums. It checks gzip integrity and removes temporary files afterward. Nothing is executed and no live document root is overwritten.

The dashboard distinguishes **queued**, **running**, **passed**, **failed** and **limited**. You can retest a backup, or pause automatic scheduling. Already queued and manual tests still run when automatic scheduling is paused. An interrupted worker marks stale running tests as failed so they can be queued again. Latest failed or limited tests appear in operational alerts.

Limits are 2 GiB compressed/expanded data, 50,000 entries and a 100-second subprocess deadline, with spare-disk checks. Archives containing links or special files are explicitly limited rather than passed; perform a separate controlled recovery rehearsal for those. A failed or limited test does not delete the backup.

A pass proves that supported contents can be read back from that local archive. It does not establish that the archive includes every necessary file or that the application starts. Hosted databases, mailboxes, file permissions/ownership, symlinks, remote storage retrieval and full-server disaster recovery need separate testing. These are the same website-file backups already produced by MassPanel; this feature does not silently expand their scope or restore production data.
