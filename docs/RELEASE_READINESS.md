# Path from public beta to a broadly usable MassPanel release

**Current decision: remain beta.** See the [commercial readiness assessment](COMMERCIAL_READINESS.md) for verified fixes, native recovery/update evidence and remaining launch gates.

MassPanel should be straightforward to install, operate, recover and upgrade on
all four target OS families. The release requirement includes Grommunio on every
platform. Existing production servers are excluded from development testing.

## Installer foundation (this change)

- One CLI/browser engine with validated input and a root-owned journal.
- Read-only plan/check/status commands and explicit OS/architecture profiles.
- Private browser setup over SSH; expiring setup token; protected password input.
- Exclusive process locking, release inventory verification and pre-install
  configuration backup. Existing hosting/customer state is rejected.
- Final service, TLS, admin login and helper checks before declaring success.
- Six-image CI coverage for installer behavior and repository inventory.

This is a foundation change, not completion of the cross-platform release.
Keep public promotion gated until the new Ubuntu 24.04 setup flow passes public-domain
end-to-end acceptance. Keep other OS candidates blocked until their runtime ports pass.

[Ubuntu VM validation](VM_ACCEPTANCE.md) records real component tests and fixes
for resolver detection, service runtime permissions and rollback timers. The
initial clean Grommunio installation failed. The [native mail repair](NATIVE_MAIL_VALIDATION.md)
now passes clean Ubuntu component installation, real panel provisioning, internal
mail delivery and TLS/rollback checks. The full shared installer engine also passes
a clean Ubuntu run and reboot acceptance using fixture DNS and a trusted private
CA, including automatic firewall, antivirus and integrated-tool setup. Public ACME, external delivery and full
mail/SQL recovery remain required before general release.

[Illustrated installation and operating manuals](manuals/README.md) now include
real lab screenshots and clearly label unvalidated deployment steps.

## Full runtime portability

Implement the remaining work and acceptance matrix in [PLATFORMS.md](PLATFORMS.md).
Account separation, email functionality, source/licence obligations and secure
updates are release requirements, not optional post-launch additions. Restore
validation must include actual mail and database contents, not merely archive
existence or a successful checksum.

## Public release quality

- Publish a maintained compatibility matrix and known limitations.
- Build and sign releases from clean source; publish checksums and component
  provenance. Never use a checksum alone as publisher authentication.
- Provide an install guide, migration guide, recovery guide and tested update
  procedure. Keep install, migration and upgrade entry points separate.
- Use reproducible issue reports containing version, OS and sanitized logs.
- Run account-isolation and privileged-helper security reviews before general
  availability. Keep the vulnerability-reporting route in SECURITY.md current.
- Mark the demo clearly and keep real credentials/customer data out of it.
- Maintain changelogs, upgrade compatibility and a policy for security fixes.

The product remains a beta until this evidence exists. Marketing pages and OS
badges should follow validated capabilities rather than predict them.

See [PUBLIC_RELEASE.md](PUBLIC_RELEASE.md) for the feature-by-feature implementation and outstanding acceptance gates.
