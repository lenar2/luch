# P029 R14.7 — prepared file attachment (0.8.10)

Base: 539c2c896d36a7634adc5dabe4ceaa1d30d20c1a (R14.6).

## Scope and contract
The existing generic click/fill guard is unchanged. A dedicated `browser_attach_files` operation attaches already-prepared bytes to one file input in an authenticated, owner-authorized browser tab. The owner can enable or revoke prepared-file attachment access once in the extension popup. No confirmation is required for each subsequent attachment under that grant. No new local-path or filesystem permission is granted. The operation requires the live interaction grant and exact destination origin, validates base64 and SHA-256, and supports multiple files when the input supports multiple. The browser receipt verifies file selection, not acceptance by a website's upload server. A website may consume or reject the file; verify the resulting page or server outcome separately.

Transport: at most 2 MiB decoded bytes per request; explicit errors on invalid payload or overflow. This is a transport bound, not a file-type prohibition. Prepared bytes pass through the authenticated relay; the attachment job's payload is cleared at claim and in the completion/timeout cleanup. Large-file streaming and production cloud/connector deployment are not part of this candidate.

## Reproducible verification
- `node --test tests/*.test.mjs`: 71 passed, 0 failed.
- `node tests/prepared-attachments-chromium.mjs`: isolated real Chromium with synthetic binary and Cyrillic text files, exact multipart receiver SHA-256/size/name/MIME verification; five negative checks passed.
- `node --experimental-strip-types --check supabase/functions/p029-browser-companion/index.ts`: passed.
- `bash package.sh`: passed. ZIP SHA-256: 500890ac8451ae77808fb13738ae3c4e6686a3e2fdc42617eb5cf8d0c55689b8.

Status: engineering candidate, not deployed or installed into a live browser. Independent acceptance and authenticated MCP-to-real-tab integration remain to be verified before release. No permission guards were removed from the running connector.
