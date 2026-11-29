# R148 — working browser interactions (0.8.11)

Release date: 2026-11-30, Asia/Barnaul.

## Problem and change

The running Browser Companion returned empty text for populated form fields, synthetic clicks did not open pointerdown-driven menus, and screenshots failed without an activeTab grant. Prepared attachments also had a separate application toggle and a 2 MiB inline cap that blocked ordinary images.

This release:

- Reads the current complete value of ordinary input and textarea controls, including controls outside a form; discovers visible controls before hidden menu entries.
- Uses the existing debugger access for native pointer clicks. Target resolution, origin checks and hit testing happen before the click; a partial click is not blindly repeated.
- Captures the specified tab with Page.captureScreenshot, including an inactive tab, without adding browser permissions or changing the active tab.
- Removes the separate prepared-attachment toggle. Attachments use the existing interaction grant.
- Raises the current inline attachment envelope from 2 to 25 MiB, validates the whole batch before decoding, and replaces callback-based byte conversion with a linear decoder.
- Reports the installed extension version through the authenticated heartbeat, so status no longer keeps the version recorded at pairing.
- Aligns the local broker screenshot result bound with the deployed relay (900,000 UTF-8 bytes). Invalid or oversized results no longer delete a waiting job before validation.

The 25 MiB value is the implemented inline transport bound, not a claim of unlimited uploads or a limit imposed by target websites. Streaming/path-based transport is not introduced by this patch.

## Deployed artifact

The cloud release uses `deployments/r148-relay/index.ts`, a minimal patch of the actual deployed v9 source. It deliberately does not deploy the larger source template containing other unreleased operations.

- Supabase project: `axeudbiyabdqtdvjjhns`.
- Function: `p029-browser-companion`, deployment **v10**, ACTIVE.
- Read-back of deployed source: exact equality with the release artifact.
- Authentication, JWT configuration, database schema and tab-grant model: unchanged.
- ChatGPT existing connection metadata: refreshed; UI shows **51 tools**, including `browser_attach_files` and `browser_list_approved_tabs`.

## Verification

- Existing unit suite: **73/73 pass**.
- Prepared-file Chromium test: three files, 6,291,553 bytes in total, including a 6,291,510-byte BMP, received with exact names, MIME types, sizes and SHA-256 digests. The page's real change handler posted multipart data and cleared its hidden file input. Negative cases also passed.
- DOM Chromium test: live values, controls outside forms, visible-first discovery with 240 hidden buttons, native pointerdown menu and unavailable targets.
- Full MV3 worker in isolated Chrome 158.0.8127.37 on macOS: exit 0, empty stderr; exactly one trusted click, full fill/readback, inactive red-tab screenshot while a blue tab remained active, debugger detached, unchanged manifest permissions. Control captureVisibleTab failed without activeTab while the patched screenshot succeeded.
- Broker route test: oversized result rejected with 413; the same waiting job subsequently accepted a 600 KB result and returned all bytes to its caller.
- Package validation and `git diff --check`: pass.

### Live Chrome verification

The existing unpacked installation was updated in place and reloaded, preserving pairing. Cloud status reports **0.8.11, online**.

Through the user's existing Companion connection:

- A normal click opened the actual ChatGPT profile menu (`method: native-pointer`); the menu was observed and closed.
- The existing Workspace LUCH case textarea returned its full current text.
- A screenshot returned the exact inactive Workspace case tab while ChatGPT remained active.

These checks did not submit messages or alter the Workspace case draft.

### Live Opera verification

The existing unpacked Opera installation was backed up and updated in place with the same ZIP; all 15 packaged files were compared byte for byte. The extension was reloaded through Opera's native extensions page, retaining its extension ID and existing pairing.

Both the native extension card and authenticated cloud heartbeat report **0.8.11**. Opera is online; a fresh Companion target successfully read the existing freelance profile page after reload.

### Remaining scope boundary

The current executing ChatGPT turn still exposes its original 49-tool snapshot even after the native UI refreshed to 51. `browser_attach_files` cannot be invoked by this turn. The relay registration and real browser attachment handler are verified separately; a live ChatGPT MCP → relay → paired-browser file upload has **not** been claimed as verified.

## Exact extension bytes

ZIP: `dist/LUCH-Browser-Companion-v0.8.11.zip`, 62,489 bytes.

SHA-256: `b0b6d641f7b6af7e6ed1ac227b9467cedf7daf2f94a98a291175d72aa2cdff0e`.

| File | SHA-256 |
| --- | --- |
| background.js | `47df31087ee77b518973e7c5485f821070a62b8aec41372aa8d62b32b3663ba3` |
| dom-ops.js | `c1917d8f9a9fd1bbcbe94c4590602b08ce0cf92435da5bdefd5064b659d00187` |
| manifest.json | `ccc901aa4ad4eeaf726a8ba286c70a36a849b6309dbe2fa3e39eb5e143e46861` |

Reproduce:

```sh
node --test tests/*.test.mjs
LUCH_TEST_CHROME=/path/to/chromium node tests/prepared-attachments-chromium.mjs
LUCH_TEST_CHROME=/path/to/chromium node tests/effective-dom-chromium.mjs
LUCH_TEST_CHROME='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' node tests/effective-worker-chromium.mjs
bash package.sh
```
