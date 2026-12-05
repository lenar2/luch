# Developer Studio R1.1 — reliable private app registration

2026-12-03 Asia/Barnaul. Founder lane #4104 c7351033688; original strategy #4104; previous R1 commit 0b235784a2ae942d0bd43b91ee151dc8fff193d9. Targeted remediation of PR35 c7352071094 (dispatcher diagnosis, not independent QA). No second Home, Core, OAuth issuer, production deploy, public domain change, or paid resources.

## User-visible correction

- Registration has a random 128-bit intent key saved in tab sessionStorage, scoped to the current account (opaque account hash). SQLite uses one atomic transaction and a unique (owner, intent) mapping to the app and digest of normalized registration input. The identical retry returns the original ID, different input under the same key returns HTTP409, different owners and intentionally distinct New App actions remain independent. Existing R1 rows are not destroyed.
- A successful save whose GET readback fails is labelled **saved / refresh listing**; the returned ID survives a tab reload until authoritative readback. The app ID must actually be present in the returned listing before confirmation.
- An uncertain POST is shown as **outcome unknown**; keep the exact pending form and key, block accidental second registration, explicitly read the existing listing before retry. If the app is already present, no second POST; otherwise explicit recovery reuses the same key. A definite validation rejection permits correction. No automatic effect retry.
- Tab sessionStorage survives reload, not guaranteed across closing the tab or browser; no persistent token or resource access introduced. This is metadata only, not an OAuth grant. Existing session/CSRF/origin policy stays unchanged.

## Exact tested implementation

Commit 755fa24b5b793a769deca8a10459227808d56d85 (the following hashes are the source bytes obtained again from that GitHub commit).
- home/app/server.py: f154a72b3265de5f9323d26bc499685804d2b37db5c0c719fddb59e98aa66c77
- home/app/owner_agent.py: 80742cf32931869de9ba35d74b8e2b524c70e91f39cb1857cf24426873287378
- home/app/developer_studio.py: 47349a7d2e3aef0978b5ea4ac75ab68e0e7aea702a8b534c96bdbee3ad8b75d4
- home/frontend/studio.html: 6476deca39fdf59f7ef60ab6e60ccb602b4aa0698bc2c8b42208330927270931
- home/frontend/studio.css: f6eb3d71b1f8b5c8a43a6e914746774063db537955a888e8aa7fef6af9ee3ecd
- home/frontend/studio.js: eac74a41898e157c00a8abdb7c399aed76f5ac1a011ab53bea4318f14f447899
- home/tests/test_studio_r1.py: a93c2ad8a3eaa0b9ee435c2839f094fc09c9b9fc04f28cd812fa15e1b09c64cf
- home/tests/test_studio_r11_ui.cjs: 1a4d23567e289f44509a03acb1954fe26f5faa9c16107f73ffea85cfd67d9f4f

## Author test outcomes

1. `python3 home/tests/test_studio_r1.py` — actual isolated HTTP/Home Handler/session/SQLite on LUCH control server, temporary DB, re-run from exact committed source: **33/33 PASS**, exit 0. Prior 23 checks retained; new checks for same intent, payload conflict, single row, owner-bound lookup, same key separate owner, intentional duplicate metadata, malformed key, four simultaneous submissions (one 201, three 200, identical ID), separate owner deletion, orphan intent cleanup. No production data. Initial test failure caused by the new test deleting B before checking B's cross-owner access, corrected ordering and nondeterministic row selection; final rerun passed.
2. `node home/tests/test_studio_r11_ui.cjs` — Node v22.16.0 executing exact JS and matching test bytes, **18/18 PASS**, exit 0. DOM/fetch/sessionStorage fixtures (not a browser). Normal create/edit; known committed response + failed GET; known commit survives reload; readback only; unknown POST after commit; double-submit guard; reload with original pending values; find existing without POST; intentionally identical app with new key; precommit failure; readback-first retry exact key; definite validation rejection (direct and after recovery); per-account pending isolation; cleanup.
3. Actual Chromium was available in separate cloud sandbox. A newly authored loopback test using byte-verified Studio JS/HTML/CSS/Python module and disposable SQLite test-only session shim failed on the initial navigation with `net::ERR_BLOCKED_BY_ADMINISTRATOR` before UI interaction. No browser PASS, no attempt to route around the administrator restriction. The earlier R1 same limitation remains; independent exact-HEAD UI and QA are open.

## Next bounded stage

Attach the existing pinned #4055 R15.6.1 SDK/Gateway isolated harness (head 7fc4a54f1fdd3a037c4d07aefc3f53ca77936f49, SDK blob 6868f26858fbea1ce18512b5f9f53377447ad203; existing quickstart and wrapper read). Existing wrapper requires stacked R15.5/R15.6 and its isolated runtime; previous control-server Docker permission unavailable. Do not write a second issuer/provider or fake a Core result. Bind private app registration to a genuine staging OAuth client, exact callback, owner resource consent, PKCE; SDK discovery/read/revoke against the shared existing Core/Gateway, showing source-backed results and explicit no-grant/revoked/unknown states. Use a permitted isolated browser environment for actual /home proxy, Secure session and two-user desktop/mobile UX. Independent reviewer on exact candidate remains mandatory. No merge/deploy. No UI-chat/model binding attestation.
