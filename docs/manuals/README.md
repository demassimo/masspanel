# Illustrated MassPanel manuals

Edition 1, 6 December 2026. Real screenshots from an isolated Ubuntu 24.04 lab,
with synthetic accounts and reserved example domains. No production customer
information or credentials are included. The installer image is a form preview;
public ACME and Internet delivery were not demonstrated by that image.

- [Installation and first setup (13-page PDF)](masspanel-installation-manual.pdf)
- [Hosting and Grommunio operations (27-page PDF)](masspanel-operations-manual.pdf)
- [Installation text and screenshots](masspanel-installation-manual.md)
- [Operations text and screenshots](masspanel-operations-manual.md)

The manuals distinguish current behavior, deployment instructions and unvalidated
release gates. They do not certify other OS runtimes or full mail/SQL recovery.
See [native validation](../NATIVE_MAIL_VALIDATION.md) and [platform status](../PLATFORMS.md).

## Maintain this edition

Edit `manuals.json`, replace affected screenshots in `screens/`, then run:

```bash
python3 build.py --output-dir .
```

Dependencies: ReportLab, Pillow and DejaVu Sans/Mono TTF fonts (the script uses
Ubuntu's `/usr/share/fonts/truetype/dejavu` path). The same source generates PDFs
and Markdown. Render PDFs with Poppler and inspect every page after changes;
the builder also rejects page overflow. Keep screenshots free of passwords,
setup tokens, authenticator seeds, private customer data and live API secrets.
