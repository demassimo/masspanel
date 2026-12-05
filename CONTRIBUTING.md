# Contributing to MassPanel

Contributions to original MassPanel code are accepted under the [MassPanel Hosting License 1.0](LICENSE). Contributions to separately licensed components must use their applicable existing licence; see [LICENSING.md](LICENSING.md).

1. Discuss large or security-sensitive changes before implementation.
2. Keep each change focused.
3. Do not commit credentials, customer data, certificates, private keys, database dumps or machine-specific configuration.
4. Add or update tests for changed behaviour.
5. Run backend tests, the frontend build and release compliance checker.
6. Document user-visible and operational changes.
7. Record the origin and licence of every new dependency or copied file.

Bug reports should include the MassPanel version, Ubuntu version, expected and actual result, and sanitized logs. Security reports follow [SECURITY.md](SECURITY.md), not the public issue tracker.

By submitting a contribution, you certify that you have the right to submit it and agree that it may be distributed under the licence applicable to the files you change. This does not assign your copyright or grant additional commercial relicensing rights without a separate agreement.

## Installer changes

Run `python3 -m unittest discover -s qa -p test_installer.py` for the standard-library
installer tests. Run the full QA suite in a virtual environment with the backend
requirements installed. For a local OS-container check, bind this repository
read-only at `/src` and run `bash /src/qa/container-installer-tests.sh` inside a
disposable target image. Never run that container bootstrap script directly on
your workstation or a customer server. It installs test prerequisites.

A passing container test is not full-stack OS support. Follow the clean-VM release
gates in `docs/PLATFORMS.md`; every admitted OS must include Grommunio.
