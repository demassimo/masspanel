# Server analytics and post-quantum readiness

Open **Server analytics** as an administrator. The monitoring worker records CPU,
memory, swap, root filesystem usage, one-minute load and host network rates about
once a minute. Choose the last hour, 24 hours or seven days; use **Refresh
analytics** to reload. The accessible measurements table accompanies the charts.

Measurements stay in the local panel database for seven days. There is no external
analytics service, visitor tracking, cookie, URL, IP address or mailbox-content
collection. Clients cannot access these server-wide measurements or the crypto
check API. Network totals exclude loopback but can include virtual interfaces and
are not suitable for billing. The first CPU/network sample after startup, a reboot,
a long collection gap or counter reset is unknown, not zero. Missing samples and
stale data are visible; absence of an alert is not proof that monitoring is running.

The existing `masspanel-operations.timer` runs the worker. Check it and the
`masspanel-operations.service` journal if samples stop. The history is part of the
panel database and is included in normal recovery backups. Original raw histories
are minute samples; longer views aggregate them into five- or thirty-minute
averages. Peaks are calculated from the original samples.

## What the crypto checks establish

**Check connections** runs bounded probes against fixed loopback endpoints. It
cannot be pointed at arbitrary servers. Automatic checks run about hourly; manual
checks require an administrator, a CSRF token and a one-minute rate limit.

| Result | Meaning |
| --- | --- |
| SSH configured | Effective `sshd -T` configuration offers an OpenSSH hybrid key exchange. This does not prove what a particular remote client negotiated. |
| TLS verified | A real local TLS 1.3 handshake negotiated `X25519MLKEM768` on that service. |
| TLS unsupported | The installed OpenSSL is older than 3.5 and cannot offer this ML-KEM TLS group. |
| TLS unverified | The handshake or capability check failed. Investigate the service, provider, SNI or local TLS policy. It is not a passing result. |

The panel, webmail, SMTP submission and IMAP are checked separately. These probes
check key exchange, not certificate trust, public routing, mail delivery or all
customer virtual hosts. A custom per-site TLS policy can override the server
policy. Normal certificate validation and external acceptance tests remain
necessary. The installer and updater prefer hybrid TLS in Nginx when the
installed OpenSSL supports it, with classical groups for older clients. Postfix
also receives the supported hybrid group ahead of its existing group list, for
both its SMTP server and client. Nginx
configuration is validated before activation; a rejected policy restores the
previous file. Existing SSH authentication keys and passwords are preserved.

## Quantum protection has separate parts

A sufficiently capable quantum computer would threaten RSA, ECDSA and Ed25519.
Switching from RSA to Ed25519 alone is **not** a post-quantum migration.

Hybrid key exchange combines a post-quantum algorithm with established classical
cryptography. It addresses collection of encrypted sessions today for decryption
in the future. Both peers must support it. OpenSSH supports the sntrup761/X25519
hybrid from 9.0 and ML-KEM/X25519 from 9.9. OpenSSL 3.5 supports hybrid ML-KEM TLS.
MassPanel uses the distribution's supported packages instead of replacing the
system cryptography library with a custom build.

Debian 13 is the current native beta target with OpenSSL 3.5. Ubuntu 24.04's
OpenSSL 3.0 does not provide hybrid ML-KEM TLS, although its OpenSSH supports
hybrid SSH. The page reports this limitation explicitly. Do not enable an
unsupported TLS group manually on Ubuntu: Nginx will reject it.

Certificate authentication, SSH identity signatures, DKIM signatures and release
signatures are separate migration work. Existing DKIM RSA keys and Ed25519 update
trust anchors remain in place for compatibility. No signature is labelled
post-quantum. A future signature migration needs protocol/client support,
interoperability tests, dual trust or a documented transition, and a recovery
path. This release does not claim complete quantum safety or public-mail
post-quantum interoperability.

Sources: [OpenSSH post-quantum guidance](https://www.openssh.org/pq.html),
[OpenSSL 3.5 group configuration](https://docs.openssl.org/3.5/man3/SSL_CONF_cmd/),
[Postfix forward secrecy](https://www.postfix.org/FORWARD_SECRECY_README.html),
[Nginx TLS group selection](https://nginx.org/en/docs/http/ngx_http_ssl_module.html#ssl_ecdh_curve).

## Webmail update compatibility

This release also repairs the known older MassPanel authentication replacement,
using the exact installed Grommunio package checked against trusted APT metadata.
It preserves upstream Keycloak behavior and adds only a narrow mailbox-access
check. Per-mailbox web access and account suspension use separate deny-lists so
re-enabling one does not undo the other. Existing disabled mailbox settings are
carried into the policy during update. Unknown vendor login layouts fail the
update instead of replacing authentication blindly. If independently upgrading
Grommunio packages, reapply the MassPanel integration and verify both disabled
mailbox access and normal login before reopening service.

The updater now checks the managed webmail page over certificate-validated local
HTTPS as well as the panel API. A webmail HTTP failure cannot pass update health.
