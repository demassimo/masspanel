# Public release work and acceptance gates

This development branch adds functional foundations; it is not a generally
available release. The existing hosting licence, pricing and domain limits are
unchanged. Do not advertise all four OS families as supported yet.

| Requested item | Current implementation | Still required |
| --- | --- | --- |
| Complete recovery | Encrypted full-server snapshots, verified staged restore, WordPress files/SQL snapshots, S3 website backups | Selective complete client restore; automatic destination conflict handling; live SQL/mail rehearsal |
| Account security | TOTP enrollment, encrypted seeds, hashed one-use recovery codes, session listing/revocation, persistent attempt limits | Independent review, clock-drift/operator recovery procedure and clean upgrade test |
| Migration | Existing DirectAdmin inspection/import/mail verification integrated; supported Unix passwords retained and upgraded at sign-in | cPanel/Plesk adapters and representative fixtures; end-to-end destination validation |
| Onboarding | Per-account checklist with links to the actual website/DNS/TLS/mail/backup actions | Unified guided create flow and public propagation checks |
| Mail diagnostics | Tenant-scoped DNS and PTR checks with remedies | Verified SMTP/TLS/outbound-port probes, test delivery, queue diagnosis and relay configuration UI |
| Operations | Durable deduplicated alerts, signed retrying webhooks, private allowlisted support export | Email notification delivery, certificate-expiry checks, externally monitored failure of the monitor itself |
| WordPress | Backup-before-update, snapshot creation/listing, authenticated restore | Staging/cloning, version-selection UI and supported multi-PHP runtimes; real WordPress restore tests |
| Automation | Scoped expiring tokens, domain provisioning queue, idempotency keys and webhook events | Full client lifecycle, billing integrations, pagination and published versioning policy |
| OS support | Explicit Ubuntu/Debian/AlmaLinux/Rocky profiles and installer tests | Runtime ports and full Grommunio/hosting/restore/upgrade tests on clean VMs |
| Launch materials | Recovery, migration, security and API documentation; reproducible frontend dependency lock | Owner-confirmed pricing/contact, recording of a real installation, isolated resettable hosted demo, pilot feedback |

## Pilot acceptance

Use disposable machines and synthetic accounts, never the excluded production
server. Start with Ubuntu 24.04, then each candidate OS. For each OS record image
checksum, architecture, package versions, installation log, account isolation
results, send/receive/mail-content comparison, full restore on another clean
machine and signed update/rollback results. Candidate profiles remain blocked
until these results exist. A container package check cannot replace a VM test.

Invite a small group of operators only after these gates pass. Use a pilot form
covering installation completion/time, first website/mailbox setup, migration
exceptions, support requests and recovery results. Request explicit opt-in for
feedback; the software must not silently collect telemetry. No invitations,
marketing publication or production deployment is performed by this branch.

## Demo and installation video

Use a dedicated disposable VM and synthetic customers. Restrict outbound mail,
external webhooks and arbitrary jobs; disable real provisioning/payment
integrations. Restore a known clean snapshot between sessions. A public demo
must not contain access to the production panel or reusable infrastructure keys.
Record the installation from a verified signed release, first website, trusted
HTTPS, first mailbox, security setup and a restore rehearsal. Do not substitute
mock screens for a successful installation recording.
