# MassPanel: Installation & first setup

Edition 1, 6 December 2026. Beta candidate documentation.

## Read this before installing

This guide follows the native Ubuntu 24.04 beta installer. Start with an expendable server, then rehearse recovery before admitting customers.

![Real MassPanel dashboard in an isolated Ubuntu lab; synthetic users only.](screens/dashboard.jpg)

*Real MassPanel dashboard in an isolated Ubuntu lab; synthetic users only.*

1. Use a clean Ubuntu 24.04 LTS x86-64 server. The preflight minimum is 4 GB RAM and 15 GiB free disk. Allow additional space for customer data, mail, updates and backups.
2. Ubuntu 22.04, Debian 12/13, AlmaLinux 9 and Rocky Linux 9 currently provide planning profiles. Full installations remain blocked pending complete hosting and Grommunio acceptance.
3. Have a static public IPv4 address, root or sudo access, a provider recovery console, two distinct hostnames and an independently stored backup.
4. Use the versioned release containing the native mail fix. These screenshots document the development candidate dated 6 December 2026; they are not proof that an older published archive contains it.

> The lab validated native components, internal delivery and panel rollback. Public DNS/ACME, Internet delivery, signed live upgrades and complete mail/SQL recovery remain release gates. Never install over another hosting panel.

## Plan names, DNS and ports

Replace every example with names and addresses you control. example.com and 203.0.113.10 are documentation examples; .test names in screenshots work only in the lab.

| Purpose | Example / requirement |
| --- | --- |
| Panel address | panel.example.com: one unproxied A record to the public IPv4 |
| Mail address | mail.example.com: a separate unproxied A record to the same IPv4 |
| Reverse DNS | Provider PTR for the public IPv4 points to mail.example.com |
| Website DNS | Decide between external DNS and your BIND authoritative nameservers |
| Inbound TCP | 22 (or your SSH port), 80, 443, 25, 587, 465, 993; 995 if POP3 is offered |
| DNS service | TCP and UDP 53 if this server is authoritative |
| Outbound | HTTPS for packages/ACME; TCP 25 for Internet delivery; DNS resolution |

1. Create the panel and mail A records before setup. The installer checks that each name resolves exclusively to the specified IPv4 address.
2. Ask the IP provider to set PTR and confirm that outbound TCP 25 is permitted. DNS providers normally cannot change provider-owned PTR records.
3. Keep mail records DNS-only when using Cloudflare. If you publish AAAA records, also configure and test IPv6 routing and mail identity.
4. Allow only required services in both provider and host firewalls. Keep SSH or the recovery console open while changing firewall rules. Internal Gromox and admin listeners stay private.

> The installer runs on localhost:8080 through SSH. Do not expose it publicly. The native Grommunio admin proxy uses localhost:8090; customer webmail uses HTTPS /web/.

## Back up and verify the release

A snapshot gives you a clean starting point if installation fails. A release checksum detects corruption; publisher signatures establish who supplied it.

1. Take a provider or VM snapshot before setup. Record its ID and test how to restore it. If the machine already contains customer data, use a separate clean destination instead.
2. Download a versioned archive and its verification material from the MassPanel GitHub Releases page. Verify the signature against a signing key you already trust, then verify the published archive checksum.
3. If the release has no verifiable publisher signature, stop the public deployment and obtain the signed release. Do not treat the archive's internal inventory as a publisher signature.
4. Extract to an empty release directory. Keep the archive, release notes and verification result with your deployment record.
5. Run plan and check. These commands inspect the host without provisioning packages or services. Resolve every failed check before starting setup.

```text
tar -xzf masspanel-VERSION.tar.gz -C /path/to/empty-release-directory
cd /path/to/empty-release-directory
./setup.sh plan
sudo ./setup.sh check
```

> Installer backups cover pre-install configuration only. They do not back up customer websites, databases, mail stores or the entire disk. Do not pipe an unverified downloaded script into a root shell.

## Open the private installer

Run setup on the new server, then view its private wizard from your own computer through SSH.

![Actual installer form preview with documentation-only values. No installation was submitted from this screenshot.](screens/installer.jpg)

*Actual installer form preview with documentation-only values. No installation was submitted from this screenshot.*

1. On the server, run sudo ./setup.sh from the extracted, verified release. Keep the terminal open and read the printed tunnel instructions.
2. On your computer, run the SSH forwarding command below, replacing user@server. If local port 8080 is busy, free it before following this guide.
3. Open the exact localhost setup URL printed by the server. Keep its token private. It expires after four hours and is removed from the address bar by the wizard.
4. If an unused token expires, run sudo ./setup.sh --renew-token on the server. Renewal is refused after installation has started.

```text
ssh -L 8080:127.0.0.1:8080 user@server
```

> This is a form reference, not a screenshot of a successful public installation. Never open or forward this wizard on the production server you are migrating away from.

## Complete the setup form

Use the same hostnames and public IPv4 address that you prepared in DNS.

![Installer fields; the password fields are intentionally empty in this reference.](screens/installer.jpg)

*Installer fields; the password fields are intentionally empty in this reference.*

1. Enter the server public IPv4, panel hostname and distinct mail hostname. Use hostnames only in those fields, without https:// or a path.
2. Choose the administrator username and a unique password of at least 16 characters. Confirm it and store it in your password manager.
3. Enter a working certificate contact email and your company/panel name. Check the DNS confirmation only after the records point correctly.
4. Choose Install everything once. Setup saves configuration, installs hosting and mail, configures firewall, antivirus and tools, saves your public IP, applies identity and requests certificates before health checks.
5. Wait for completion. Closing the browser does not remove the journal. Do not submit a second installation or remove state files to force a retry.

> The native mail bootstrap initially uses a short-lived self-signed certificate. Successful public setup still requires trusted certificates for the panel and mail host.

## CLI setup and progress

The command-line path uses the same validation and journal as the browser installer.

1. Create /root/masspanel-config.json with the non-secret fields below. Use your real public address and contact email.
2. Create a separate root-owned password file with mode 0600 using a secure editor or password manager workflow. Put only the administrator password in it; never put the password in command arguments or Git.
3. Run the install command only after plan and check pass. --accept-changes does not bypass OS, DNS, conflict or integrity checks.
4. Watch status and the protected log. On failure, retain both the log and pre-install backup; investigate the failed stage or restore the clean VM snapshot. Automatic resume is not implemented.
5. After success, remove the password input file using your normal credential-handling procedure. Keep the password itself securely stored.

```text
{"panel_host":"panel.example.com",
 "mail_host":"mail.example.com",
 "public_ip":"YOUR_PUBLIC_IPV4",
 "admin_user":"admin",
 "cert_email":"owner@example.com",
 "panel_name":"Example Hosting"}

sudo ./setup.sh install --config /root/masspanel-config.json \
  --password-file /root/masspanel-password --accept-changes
sudo ./setup.sh status
sudo tail -f /var/lib/masspanel-installer/install.log
```

> The journal lives at /var/lib/masspanel-installer/state.json. Do not delete it to bypass a partial installation. Setup is not the upgrade command.

## First sign-in and identity

Open the panel URL only after certificate validation and installation health checks succeed.

![Real login page. Local screenshot forwarding is a lab-only arrangement; operators use their trusted HTTPS panel address.](screens/login.jpg)

*Real login page. Local screenshot forwarding is a lab-only arrangement; operators use their trusted HTTPS panel address.*

1. Browse to https://panel.example.com and confirm that your browser accepts the certificate without a warning. Sign in with the administrator created during setup.
2. Open Settings. Check the panel URL, central mail hostname, company name and support contact. Save only the values you intend customers to see.
3. Open Getting started for the setup checklist. Empty website and mailbox lists are expected on a new server.
4. Use Account security to enroll an authenticator. Save recovery codes outside the server, then test a fresh sign-in before relying on the account.

> Panel credentials, client credentials and mailbox credentials have different purposes. A Linux root password is not automatically a MassPanel administrator password.

## Confirm certificates and mail identity

Panel HTTPS, website HTTPS and the central mail certificate are separate settings.

![The lab uses .test names and a private issuer, so certificate attention messages are expected here.](screens/certificates.jpg)

*The lab uses .test names and a private issuer, so certificate attention messages are expected here.*

1. In Certificates, review the panel and mail host rows. For a real deployment, configure Nginx and obtain a trusted certificate after their DNS A records resolve correctly.
2. For customer websites, choose Let's Encrypt after the domain points at this server. Self-signed mode is for controlled testing and does not establish browser trust.
3. Check webmail at https://mail.example.com/web/ and verify IMAPS 993 plus authenticated submission 587 or 465 with a test mailbox.
4. Rehearse certificate renewal in a controlled environment. The mail helper restarts Gromox protocol services so they actually serve the renewed certificate; it also reloads Postfix and Nginx.

> Do not use an “HTTPS enabled” label alone as proof of trusted TLS. Verify the certificate hostname, chain, expiry and actual mail-client connection. Public ACME issuance was not exercised in this lab.

## Build the first customer service

Follow this order so every resource belongs to the right customer.

![Getting started links to the real setup pages. Checklist ticks describe configuration, not a completed disaster-recovery test.](screens/getting-started.jpg)

*Getting started links to the real setup pages. Checklist ticks describe configuration, not a completed disaster-recovery test.*

1. Users > Create client: give each customer a separate account. Choose /usr/sbin/nologin when shell access is not required.
2. Users > Configure hosting: assign a package or custom limits and enable only the needed tools.
3. Websites > Add website: enter the domain and explicitly choose its client owner. Then configure DNS, website content and TLS.
4. Email & Groupware > Create mailbox: choose that customer's domain. Publish MX, SPF, DKIM and DMARC through the DNS provider you actually use.
5. Create and download a website backup. Set up independent SQL/mail recovery and perform a restore rehearsal before moving valuable data.

> The companion Operations manual explains each screen, including migration and preserving supported existing password hashes.

## Acceptance before inviting customers

Treat the following as a deployment record. A green service indicator alone is not enough.

| Check | Record the result |
| --- | --- |
| Identity and isolation | Owner login; two separate clients; each sees only its own resources |
| Website and database | Correct virtual host; PHP execution; real database read/write; trusted HTTPS |
| DNS | Authoritative answers, registrar delegation, MX/SPF/DKIM/DMARC and provider PTR |
| Mail | External send and receive; attachment and folder preservation; IMAP/webmail login |
| Authentication | Wrong password denied; TLS required; unauthenticated relay rejected |
| Recovery | Off-server backup; restore files, SQL and mail on a second isolated machine |
| Maintenance | Trusted renewal; signed update; rollback; services healthy after reboot |

1. Use synthetic customers first. Keep delivery to real recipients blocked during a restore rehearsal and remove test data only when its purpose is complete.
2. Record the exact release, OS image, package versions, tested domains, backup IDs and any exceptions. Repeat affected checks after changes.
3. Keep other OS candidates blocked until their complete hosting and Grommunio runtime is validated; a container package check is not an installation test.

> 6 December lab evidence: clean Ubuntu components, private wizard/mail port coexistence, panel provisioning, internal mail delivery, renewal hooks, account separation and panel rollback passed. Internet delivery, public ACME, full mail/SQL restore and other-OS runtime remain unvalidated.

## Installation troubleshooting and references

Start with the failed stage and its log. Preserve evidence before attempting recovery.

| Symptom | First action |
| --- | --- |
| Unsupported platform | Use the documented Ubuntu 24.04 beta target; do not edit the OS gate |
| Existing service/port conflict | Use a clean destination; identify the listener instead of deleting customer services |
| DNS mismatch | Compare both hostnames with the one public IPv4 supplied to setup |
| Setup token expired | Renew only an unused wizard; otherwise inspect persisted status |
| Mail service inactive | Inspect that individual unit and its journal; an active Nginx does not prove mail works |
| Certificate failure | Check DNS, port 80 reachability and issuance logs; do not disable verification |
| Partial install | Keep state and backups; investigate or restore the clean snapshot |

1. Repository installation instructions: github.com/demassimo/masspanel/blob/main/INSTALL.md
2. Platform status and native validation: docs/PLATFORMS.md and docs/NATIVE_MAIL_VALIDATION.md in the same repository.
3. Upstream component guidance: docs.grommunio.com/admin/installation/ and docs.grommunio.com/admin/manual_core/.
4. For operating tasks, use the companion Operations manual. For security reports, follow the repository SECURITY.md rather than posting credentials or customer logs publicly.

> MassPanel is source-available under its Hosting License; upstream components retain their own licences. Consult LICENSING.md, NOTICE and SOURCE_OFFER.md. This manual does not change licence or domain-tier terms.
