# Start a site and find the panel

On a clean supported server, use the verified release's `sudo ./setup.sh` and its private Next/Back web wizard. Review the details, then press Install. The wizard provisions the supported hosting stack and reports health checks. Existing servers should use their supported update path; do not rerun a clean-server installer over hosted clients.

After signing in, choose **Set up a website** on the dashboard or **Getting started**:

1. Create a client account for each customer.
2. Choose that client and enter the registrable website domain in **Launch a website**. MassPanel creates the website, local DNS zone and mail domain, starts collecting website traffic, and queues default backup setup. Account permissions and package limits still apply.
3. Point public DNS to this server, configure HTTPS in Certificates, and create the required mailboxes. DNS hosted at a registrar or third party still needs that provider's changes.

Every MassPanel-managed hosted website reserves `/masspanel` and `/masspanel/…` for a redirect to the **public panel URL** configured in Settings. The destination is a fixed HTTPS address; incoming query strings, paths and Host headers are not copied. Login is still required. This works on HTTP and on HTTPS where that website's TLS certificate is configured and valid. It does not repair DNS or a broken certificate encountered before the redirect.

New native website configurations receive the shortcut immediately. An hourly maintenance job updates existing managed virtual hosts, including suspended sites; the installer also configures the shared snippet. Saving a different panel URL queues synchronization. Nginx configuration is tested before reload and restored on failure. Custom virtual hosts outside MassPanel's managed domain files are not edited.

# Website analytics

**Server analytics → Website analytics** collects the existing Nginx access logs automatically, normally once a minute. No tracking script, visitor cookie, external analytics account or manual log import is required. Administrators can select all sites or one site, the last hour/day/week, and a country. Hover, focus or select the map; use the country dropdown as an accessible alternative. Collection health distinguishes waiting, catching up, unavailable and ready sources.

Metrics include recorded requests, estimated page requests, summed daily visitor estimates, response bytes, 4xx/5xx errors, recognizable bot requests, a timeline, top normalized request paths and referrer hostnames. Country lookup uses the local GeoIP database. DB-IP attribution appears when that provider supplies the country data.

These are log-derived metrics, not verified people, sessions, conversions or billing measurements:

- Requests include assets, redirects and bots. Page requests estimate successful GET requests after excluding common assets and `/api/` paths.
- Visitor estimates count distinct daily HMACs of source IP addresses per website, excluding recognizable bots and private/local addresses. They are summed across days and sites. Shared NAT, VPNs, CDNs, proxies and IP changes affect these estimates. Forwarded headers are not blindly trusted.
- Analytics stores no raw IP addresses, query strings or user agents. Referrers retain only hostnames. Common identifiers in paths are normalized, but a path can still contain personal information; administrators should consider their site's URL conventions. Original web-server logs have their own retention policy.
- Aggregates and visitor hashes expire after seven days. Path/referrer cardinality is capped at 200 distinct values per site/day/type plus an Other bucket. Visitor estimates are capped at 50,000 per site/day and identified in collection health.
- The initial collection reads at most a 512 KiB tail. Each subsequent read is bounded, processes complete records and resumes from a stored cursor. Standard rename rotation and copy-truncation are handled; logs rotated away or compressed before collection may leave gaps. At most 100 sites are processed per tick, oldest checks first. High traffic can produce a backlog; Catching up is explicit. Timeline gaps mean no requests were recorded, not proof that no traffic occurred.

Analytics is administrator-only; no client can access another client's traffic through these endpoints. No automatic changes are made to trusted-proxy configuration. The global Server analytics time selector controls both host and website views.
