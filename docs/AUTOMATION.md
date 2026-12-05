# Automation API (development preview)

Create administrator tokens in **Automation** after confirming your password and
second factor. Tokens are shown once, stored as hashes, expire within 365 days,
and can be revoked. They cover all tenants: never give an administrator token to
a hosting client. Browser cookies cannot substitute for an API bearer token.

Send `Authorization: Bearer TOKEN` over HTTPS. Scopes and endpoints:

| Scope | Endpoint | Result |
| --- | --- | --- |
| `sites:read` | `GET /api/v1/domains` | Domain, owner, HTTPS mode and suspension state |
| `backups:read` | `GET /api/v1/backups` | Latest 100 website-file backup records; no archive downloads |
| `monitor:read` | `GET /api/v1/alerts` | Active operational alerts |
| `provision:write` | `POST /api/v1/jobs` | Queue domain creation for an existing client |
| `provision:write` | `GET /api/v1/jobs/{id}` | Status for a job created by this token |

To provision, send an `Idempotency-Key` header (8–128 characters) and JSON:

```json
{"operation":"create_domain","domain":"example.com","owner":"alice"}
```

The response is HTTP 202 with an ID. Repeating the key and identical input returns
the same job. Changed input with that key returns 409. Normal domain validation,
licensing, account activity and capacity checks still apply during execution.
Revoking or expiring the token prevents queued work from running. A running job
can already have made changes; revocation does not undo them. An interrupted job
is never automatically rerun; inspect `needs_review` jobs before submitting anew.

The `masspanel-operations.timer` runs a bounded worker every minute. The initial
API has no account creation, billing collection or arbitrary command endpoint.

## Webhooks

Configure one HTTPS public endpoint in Automation. Saving rotates the signing
secret, which is shown once. Events are `alert.opened`, `alert.resolved`, and
`provisioning.completed`. Payloads contain an event ID, timestamp, event type and
minimal status data. They do not contain account passwords or mailbox contents.

Verify `X-MassPanel-Signature` as the lowercase hexadecimal HMAC-SHA256 of
`X-MassPanel-Timestamp + "." + raw_request_body`, using the signing secret.
Reject stale timestamps (for example, more than five minutes old) and deduplicate
by event ID. Compare signatures in constant time. Delivery is at least once,
with at most eight attempts and backoff up to one hour. Failed deliveries remain
visible. Only HTTP 2xx acknowledges delivery. Redirects are not followed. The
sender rejects private IP destinations and pins the public DNS result for TLS.

Changing the endpoint redirects pending events to the new endpoint. Disable
notifications before changing integrations if that is undesirable. Store secrets
outside source control. Integration tests must use an isolated receiver; no
notifications are sent merely by installing the feature.
