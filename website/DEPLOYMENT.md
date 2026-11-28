# LUCH static website — release 2026-11-05

**Live URL:** https://luch.lenarsalimov.ru/ (English at / and /en/, Russian at /ru/).

**Deployment source:** reviewed R3.1 site plus explicitly preserved original /docs/get-started/, /downloads/, /privacy/, /security/, /support/ and /terms/. The synthetic review/fixture page is intentionally absent.

**Release evidence:**
- Independent GPT exact-source verdict: `PASS_WITH_SCOPE`, Peer Bus `msg_1d2acb94-6a85-4ca2-8a1a-21192854edc0`.
- Reviewed source ZIP: `e3c7ae19e1120c3c574a30e0da439c9b6b9192191f03411d5c955e28480e449a`.
- Full deployed composite backup tar.gz SHA-256: `2da28fb3adcf2447dc4a433516e8f55def6984230b42a5831a4b2191cc6cc8e3`.
- Composite 44-file SHA-256 manifest SHA-256: `215e6bcbd6450f1e680840b4be3ac6437df16ee396a2a7da62043bea2266b038`.
- Pre-release rollback tar.gz SHA-256: `17ed18df03e74a6dd9ebc31143395d087f7b34f6c60f8b29e2053ce10b76ab04`.
- Public verification: all principal EN/RU routes and preserved documents/download respond HTTP 200; /review/fixture/ responds 404; full deployed composite 44/44 file hashes verified.

**Source provenance:** all 43 deployed public text files appear under `website/` and their hashes are listed in `website/MANIFEST.sha256`. The 20,568-byte preview-client ZIP is served at https://luch.lenarsalimov.ru/downloads/luch-chatgpt-0.1.6-preview.zip and is **not** stored as a Git binary. See `website/downloads/README.md`.

**Operational rollback:** host-side timestamped pre-release snapshot is retained under `/home/lenar/luch-public-release-backups/` on the authorized LUCH server. An atomic-ish rsync deployment used delayed file updates and a scripted rollback on failed checks. Preserve this snapshot before further releases.

**Boundary:** Publishing the static product website does not prove fresh-user signup, OAuth, pairing, or execution by an arbitrary user. Those remain UNKNOWN. Do not misrepresent the independent source QA as full production product E2E.


## New website release — 2026-11-07

The publication described above is a **historical 2026-11-05 R3.1 record**. The later human-first redesign was published from exact GitHub `main` commit [`06daa8d6b89a3dfd65e74628b895879e79a0c931`](https://github.com/lenar2/luch/commit/06daa8d6b89a3dfd65e74628b895879e79a0c931), tree `a6d91332181d8d639dc95b7cd159ad456c97edfe`. It retained 32 HTML routes, the preview client ZIP and the effective legal and technical pages. [Release evidence](https://github.com/lenar2/ai-factory-evidence/issues/4009#issuecomment-6692683064) includes backup, hashes and smoke tests. This was a website/content release, **not** an independent new-customer activation test. [Creative self-audit](https://github.com/lenar2/ai-factory-evidence/issues/4009#issuecomment-6705944671) found further experience problems, motivating the next design branch.
## Owner OAuth consent UI repair — 2026-11-28

- Consent page source: `website/media/auth-ux-v1/` from implementation commit `f0c0e09a63e4e01a645aa08717d4029529e58c3f`.
- Deployed only the public HTML, JavaScript and CSS assets to the existing LUCH static site root on `zagon-prod-1`: `/srv/factory-scratch/luch-public-site-v01/media/auth-ux-v1/`.
- AWS front-door Caddy now has a dedicated `/media/auth-ux-v1/*` proxy route with `Cache-Control: no-store`, `Referrer-Policy: no-referrer` and `X-Content-Type-Options: nosniff`. Configuration validated and Caddy reloaded. Pre-change backup: `/etc/caddy/Caddyfile.backup-luch-oauth-consent-20261128`. Post-change config SHA-256: `0ee994c02fcb04a1d5d1dde67ceae0ef9746925806752b333243d16307ab8c28`.
- Static contract test: **PASS, 16 assertions**; `node --check consent.js` and test syntax check pass. Supabase JS UMD SDK `2.119.2` exposes `getAuthorizationDetails`, `approveAuthorization` and `denyAuthorization`; downloaded CDN SRI matches the pinned hash.
- Public HTTPS smoke checks: consent HTML, JS and CSS all return HTTP 200 with expected content types and security/cache headers. The existing MCP endpoint still returns its expected unauthenticated HTTP 401 challenge; protected-resource metadata and Supabase OIDC discovery return HTTP 200. `api.lenarsalimov.ru` remains the Audio2Text Payments API.
- **Not yet verified:** a fresh owner-initiated Codex OAuth flow, explicit owner consent, callback receipt, token refresh and successful authenticated MCP tool calls. No consent was granted and no access token was issued by this deployment work.
