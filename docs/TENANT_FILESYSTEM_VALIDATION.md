# Tenant filesystem hardening — 6 December 2026

Version: **2026.12.06.3-beta**. MassPanel remains beta. No production host was
accessed; tests used disposable Ubuntu 24.04 and Debian 13 KVM guests with the
excluded production IP and external SMTP blocked.

## Behavior

Website creation/deletion, PHP `.user.ini` changes, cron-log creation, PHP temp
and Nextcloud data directories, application-failure cleanup, WordPress handoff
plugin writes and website ACL maintenance now execute as the owning Linux
client. The installed worker refuses root/system accounts and nonstandard homes.
Python runs in isolated mode. Directory components use `O_NOFOLLOW` and open
directory descriptors; writes use exclusive random staging files and descriptor
relative replacement. Cleanup uses Python's descriptor-based recursive deletion.
Existing domains/data containers are not silently adopted or cleared.

Old Nextcloud installations may have a root-owned `nextcloud-data` container.
Only that exact protected directory is opened without following links and given
to the client using its file descriptor. Children are not recursively chowned;
unexpected ownership or writable shared permissions cause rejection.

ACL maintenance runs as the client, preserves executable bits and adds nginx
read access plus inherited client/file-manager access. It does not take
ownership of files created by another account. Static assets remain readable
under restrictive service umasks. Shared file-manager-created files retain their
inherited ACLs.

Administrator/reseller workspace synchronization validates root ownership and
permissions, serializes updates and pins mount sources/targets before mounting.
The helper re-enters the host mount namespace when called from the panel's
private namespace. Existing bind mounts are compared with the requested source
inode. Removed mappings are detached using the pinned mount descriptor;
in-flight handles remain valid until closed. Tenant-supplied symlinks are not
followed to create, delete or mount directories as root.

The installer deploys the worker, and the updater includes it in installation
and rollback snapshots. A failed tenant cleanup cannot prevent PHP pool
configuration restoration.

## Validation

- 167 Python regression tests, including 20 filesystem/boundary tests.
- Native Ubuntu and Debian probes: symlinked logs, domains, temp directories,
  Nextcloud containers and PHP settings leave a root-owned sentinel's contents,
  owner and mode unchanged; normal website create/delete and cleanup succeed.
- Both Linux identities can write the intended shared website files. Nginx
  serves a static file created under a restrictive umask.
- Workspace creation, repeated synchronization and removal succeed. A source
  directory swapped for a symlink immediately before mounting still exposes
  the pinned website, not the replacement target.
- Ubuntu HTTP file-manager tests: normal client reads/create/delete work;
  traversal, external symlink reads/writes and forged administrator headers are
  rejected; administrator workspace access still works.
- Fresh WordPress, Joomla and Nextcloud application installations complete.
  The first Nextcloud attempt exposed the legacy root-owned data container;
  the corrected migration and retry pass.
- WordPress SQL and 1 MiB binary-file snapshot/restore pass, with the pre-restore
  snapshot retained.

- Lab-key-signed updates succeed on both OSes. A deliberately broken signed
  update overwrites the helper and file worker, then exits; rollback restores
  their previous hashes and passes health checks on both OSes. The Ubuntu HTTP
  file-manager isolation checks also pass after the update and rollback.
  Signing keys and failure artifacts remain private lab fixtures.

## Boundaries and remaining work

This closes specific privileged path-handling failures, not the complete tenant
security assessment. Certificate issuance, other privileged integrations,
reseller authorization changes and stale/renamed legacy workspace mounts need
broader lifecycle review. Tests use synthetic data and a private CA; public
DNS/ACME/mail acceptance remains open.

Hosting filesystem quotas are still accounting-only. Full AlmaLinux/Rocky
runtime ports, actual-runtime source reconciliation, load/failure/recovery scale,
production signing/publication and monitored security/support arrangements
remain commercial release gates. See [the commercial assessment](COMMERCIAL_READINESS.md).
