# Existing WordPress websites

MassPanel discovers WordPress in registered, non-suspended website roots automatically. Open **Websites → Applications → Installed** to manage discovered sites. **Scan websites** queues another check; results refresh while the page is open.

The maintenance worker runs about once a minute, checks at most ten websites per pass, and checks each website again after ten minutes. Large servers need several passes. Administrators can pause **Existing WordPress discovery** under Maintenance. A manual scan respects that pause. Clients can request scans and see results only for their own websites.

Discovery runs WP-CLI as the website's Unix owner. It reads the installed version, administrator login, database names and website URLs. It does not reinstall WordPress, reset passwords, change database credentials, install plugins, or change website URLs. The existing administrator with the lowest user ID is used for the existing secure administrator handoff. The handoff plugin is installed only when **Open admin** is requested.

Detected sites support the same management tools as newly installed WordPress: secure administrator access, maintenance mode, updates, and files-and-database snapshots. Updates take a recovery snapshot first. Local snapshots still need an off-server disaster-recovery copy. **Open admin** requires HTTPS and working DNS for the website.

A site that fails inspection is marked **Needs attention** with a diagnostic; its controls stay disabled until a successful rescan. Check PHP, WP-CLI, database access, ownership and WordPress's canonical URLs. Missing sites retain their panel record and recovery history. A scan never replaces an installation already in progress or reclassifies another managed application.

Automatic management currently supports single-site WordPress installed directly in a registered webroot with the standard `wp-content` directory. Multisite, subdirectory installs, symbolic-link layouts and custom content directories need manual integration. Discovery does not crawl arbitrary filesystem paths or register unconfigured domains.
