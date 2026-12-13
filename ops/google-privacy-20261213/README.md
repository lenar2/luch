# Google privacy disclosure candidate — 13 December 2026

This package adds the missing Google data disclosure to the three existing public privacy pages. It has not been published by the preparing agent.

## Scope and factual basis

- Google identity sign-in is separate from optional Gmail, Drive and Calendar grants.
- The disclosure describes Gmail reads and user-requested sending, Drive names/metadata and supported text reads, and Calendar list/event reads and requested rescheduling in an owned calendar.
- It explains task-relevant Google data sent to OpenAI, identity processing by Supabase, hosting, Telegram where used, intended email recipients, server-side OAuth records, history and existing retention limits.
- It commits to Google's Limited Use rules and excludes general-purpose AI training, advertising, data sales and credit/lending uses. It makes no claim of zero retention, an encryption implementation or a security certification.
- Existing commands were checked in live source: `/disconnect google` deletes the local Gmail/Drive grant and leaves Calendar unchanged; `/lesson_calendar stop` disconnects the separate Calendar grant. Google-wide revocation and LUCH data deletion requests are described separately.
- Contact `lenar1983@gmail.com` is the verified support address supplied for this task. The existing private reporting channel is preserved.

The published pages were fetched without authentication and matched the live server files byte for byte. Canonical repository `lenar2/luch` main was older than these pages. Therefore, a baseline reconciliation commit records the already-published HTML first; the following Google disclosure commit adds the section and updates the effective date. Do not deploy the obsolete main versions or unrelated repository files.

Live files are served by Caddy's `luchone.com` `@public_site` handler from `/srv/luch-public-releases/20261205-aws-static-id72vho1`. All three targets were root-owned regular files, mode 0644. The public transport container does not serve these static HTML files. No service restart, Caddy change, token change or account action is part of this package.

## Exact publication

Use the final candidate commit, not a moving branch. Its `website/` and `ops/google-privacy-20261213/` directories must remain in their repository-relative positions. `manifest.json` pins all three live preimages and candidate hashes, the active static root, and the observed Caddy configuration.

From that checkout on the existing AWS host:

```bash
python3 -B ops/google-privacy-20261213/release.py check
sudo python3 -B ops/google-privacy-20261213/release.py apply
```

`check` is read-only. `apply` acquires the existing public-static publication lock, verifies the complete preimage, saves exact backups, replaces only the three HTML files, preserves ownership and permissions, and requires public HTTPS readback of every candidate hash. It does not reload or restart a service. If publication or readback fails, it restores only files still matching this package's postimage. The backup directory is printed before the first replacement.

For a deliberate rollback, use the same pinned package and the exact printed backup directory:

```bash
sudo python3 -B ops/google-privacy-20261213/release.py rollback --backup-dir /var/backups/luch-google-privacy/EXACT_TIMESTAMP
```

No live publication was performed while preparing this package. The corresponding in-product notice belongs immediately before the existing Google Connect action; the Calendar/parser package owns that separate small bot-text change. Static publication does not itself constitute Google approval or completion of a security assessment.

## Sources and evidence

- Google API Services User Data Policy: https://developers.google.com/terms/api-services-user-data-policy
- Google Workspace user data and developer policy, including Limited Use and contextual disclosure: https://developers.google.com/workspace/workspace-api-user-data-developer-policy
- Restricted scope verification, privacy-policy requirements: https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification
- Live HTTP capture receipt: `dfc20064-3361-4c26-91ec-617db26902e4`.
- Live Caddy route and exact file hash receipt: `a3e4f55a-1a45-4083-97bf-35bc0082e2e5`.
- Local disconnect implementation receipt: `b999421b-795e-4f1a-9193-f2ad5666dc40`.

Validation is scoped to the concrete change: exact preservation of existing content after removing the new sections and date update; one `google-data` anchor and valid document structure on each page; expected external links and actual disconnect commands; Python syntax for the bounded publisher. Provider calls, grants and external messages are not exercised by these checks.
