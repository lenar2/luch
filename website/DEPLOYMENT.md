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


## Runtime OAuth consent mount correction — 2026-11-28

The first consent-page publication populated the static website volume but not the separate `/media` bind mount consumed by the live Browser Bridge MCP process. The process therefore continued returning `ENOENT: no such file or directory, open '/media/auth-ux-v1/consent.html'` even though `https://luch.lenarsalimov.ru/media/auth-ux-v1/consent.html` was HTTP 200.

- Confirmed live route: `api.lenarsalimov.ru/browser-bridge-v1/*` → AWS Caddy → `luch-aws-public-20261016` container port 9253. Its `/media` bind mount is `/opt/luch-reserve/src/luch-media`, distinct from the static website's volume.
- Corrected the **runtime** mount on AWS EC2 instance `i-0b04d742f0a624bfa` (us-east-1): installed `consent.html`, `consent.js`, and `consent.css` into `/opt/luch-reserve/src/luch-media/auth-ux-v1/`, owner UID/GID 1001, directory mode 0755, files mode 0644. Source was fetched from the already-published public HTTPS assets and each SHA-256 was checked before installation.
- Runtime file hashes: HTML `8d0b3aaea3325df19897cc7f5ae8c010a465bc7fdcf98f8d3b9273b1c96b8837`; JS `25789ab0d7a3a2a4d19c1051995bebebc8bc574235e8c03908e16e131df12182`; CSS `467879bcfea91899302f9b7492d29e94f45583c13a0977b34a4fe18d3d6794f9`.
- The shared mount also made the exact assets visible in `luch-aws-standby-20261016` and `luch-aws-mcp-canary`; their SHA-256 readbacks matched.
- Public smoke tests after deployment: `https://api.lenarsalimov.ru/browser-bridge-v1/oauth/consent` → HTTP 200 `text/html`; `/oauth/consent.js` → HTTP 200 `application/javascript`; `/oauth/consent.css` → HTTP 200 `text/css`. Public responses matched the three exact expected SHA-256 hashes. `node --check /media/auth-ux-v1/consent.js` passed inside the active container.
- No container restart was required; `luch-aws-public-20261016` remained running with restart count 0. No OAuth authorization was initiated, no consent granted, and no token issued by this static-asset repair. A fresh owner-initiated OAuth flow, callback, token refresh and authenticated MCP tool calls remain to be verified.


## Consent browser SDK loading correction — 2026-11-29

- Opera reproduced a visible `Не загрузилась библиотека авторизации` state even after the consent HTML/JS/CSS were present on the live MCP mount.
- Root cause: the HTML loaded Supabase JS from jsDelivr with an external SRI dependency. The browser did not expose `window.supabase`, so the consent UI stopped before authentication. This was a browser-side dependency failure, distinct from the already-fixed filesystem `ENOENT`.
- Corrected the page to load same-origin `./supabase.js`. The live MCP route already serves `/oauth/supabase.js` from `/app/node_modules/@supabase/supabase-js/dist/umd/supabase.js`; verified package version `2.116.0` and the required `getAuthorizationDetails`, `approveAuthorization`, and `denyAuthorization` symbols in that bundle.
- This removes the third-party CDN and SRI dependency. Keep the LUCH visual identity redesign separate; it is intentionally deferred until OAuth works.
- Required post-deployment verification: HTML and same-origin SDK both return HTTP 200 from the actual Codex MCP route; fresh browser load shows the login/consent controls rather than the library-load error; owner completes OAuth; Codex receives callback; authenticated `server_device_list` succeeds. Until the final steps pass, OAuth E2E remains open.


## Post-deployment browser verification — 2026-11-29

- Live Codex route `https://api.lenarsalimov.ru/browser-bridge-v1/oauth/consent` returned HTTP 200 for the consent HTML, local Supabase SDK, consent JS and CSS. The HTML SHA-256 matched the deployed runtime file. The SDK response was 218,318 bytes and contained the OAuth SDK methods `getAuthorizationDetails`, `approveAuthorization`, and `denyAuthorization`.
- Reloaded the existing Opera consent tab after deployment. The prior `Не загрузилась библиотека авторизации` error disappeared; the page proceeded to the authorization lookup and displayed `authorization not found`. This confirms the local SDK is now loaded and executing.
- Read-only Supabase Auth lookup for the tab's authorization request showed client `Codex`, scopes `openid email profile offline_access`, a loopback `127.0.0.1` callback, status `expired`, and no `approved_at`. No owner consent or authorization code was issued. The remaining screen state is an expired/stale OAuth request, not a missing SDK or missing consent file.
- Next step is to restart the LUCH connection from Codex to obtain a fresh authorization request, then verify the consent details and owner approval, callback receipt, and authenticated MCP tool call. The visual identity refresh remains deferred.
- The updated consent source and manifest are recorded in the same branch; the 16-assertion static contract test passed on the AWS runtime.
