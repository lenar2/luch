# Home A3 · verified native artifact download

`GET /home/api/core/artifacts/<native-job-uuid>` uses the active Home Core OAuth session. It discovers `job_status` on that public Core bearer and calls it once. Core scopes the job to its authenticated owner. Home matches the result receipt to the same issuer subject, native job UUID, and device, then rechecks the Home authorization binding before returning a no-store attachment. The UUID is a Core carrier alias. Canonical WorkItem resolution is a separate dependency.

The shared verifier `native_file_result.py` has SHA-256 `0fe5f891d704517c8648f55cc806af28b5d6aa8f6e9f545ce24accb4ea75defa`. It requires `resultByteBinding: VERIFIED` and a `luch.core.native-result-bytes.v1` receipt for a completed `files_read` result. It checks the original UTF-8 envelope, the complete canonical base64 payload, and the decoded byte count and hash. The legacy envelope requires a matching structured copy. If the authenticated catalogue advertises the exact `artifact-bytes-v1` input view, Home requests it in the same `job_status` call. A matching projected envelope can omit the structured copy after Core verifies the stored copies. Older Core releases keep the legacy request and response. Files and job metadata remain at Core. Home retains the existing MCP response limits, and the decoded artifact limit is 2 MiB. A large encoded envelope can reach the transport limit before the decoded artifact reaches 2 MiB.

The route requires a public Core release with the A3 receipt writer and an admitted Home task OAuth client with `job_status` available. An unavailable tool or unverified receipt fails closed. Public runtime admission and deployment remain with the existing owners.

The Home assistant panel offers **Download saved file** after the current Home session is bound to Core and its observed catalogue reports `job_status` available. Enter the native Core job UUID supplied with the file result. Home history currently contains local device-inventory request IDs. The button opens the existing same-origin attachment route using the Home session cookie. It does not submit work or obtain an OAuth token in the browser.

## Cloud verification

```bash
python3 -B home/tests/test_account_core.py
python3 -B home/tests/test_api.py
python3 -B home/tests/test_owner_agent.py
python3 -B home/tests/test_owner_agent_availability.py
CHROMIUM_PATH=/usr/bin/chromium node home/tests/test_core_artifact_ui.cjs
```

The Home HTTP and SQLite suite passed 65/65 with loopback OAuth and MCP. It observed one `job_status` call per download, identical original bytes on readback, and unchanged Home task history. A foreign job and a missing job returned the same 404. Home rejected a conflicting receipt, same-length reformatted raw JSON, truncated or noncanonical bytes, and completion after unlink and relink to a new subject. The 30 legacy Home API checks, both owner-agent suites and the three existing Chromium status-recovery checks passed. The Core responder and accounts were fixtures.

The Home UI overlay passed three Chromium checks at 390 px against a loopback Home API fixture. An explicit click downloaded the exact bytes with the server filename and one cookie-authenticated GET. A delayed A catalogue response did not restore the control or UUID after sign-in to B. The control stayed hidden without a bound Core session or available catalogue entry. This covers the staged Home A3 UI and download contract. The live public Home `/api/core` availability and public Core admission are separate owner checks. [Home R94 owner boundary](https://github.com/lenar2/ai-factory-evidence/issues/4187#issuecomment-7375649665)

The compact adapter passed 68/68 Home HTTP and SQLite checks. The legacy and advertised projection cases each performed one catalogue traversal and one native job read per Home GET. Both returned the same bytes and filename. This run used the existing loopback Core responder. A4 repeated the mobile-width Chromium download with the exact 2 MiB fixture from the [staged Core](https://github.com/lenar2/ai-factory-evidence/commit/b5c71962ae8f694f67d381b2cc3668f17cbce551). The browser received the correct attachment filename and every original byte in one authenticated GET.

A4 also adds **Check recent Core jobs** for linked sessions with `job_list` available. The read-only Home endpoint requests the advertised Core `summary-v1` view and returns owned native status metadata. The panel reports partial results and uncertain execution, clears the list when the session changes, and can copy a completed file-read alias into the existing download field. The local HTTP/SQLite suite passed 88/88, including revoked access during the list request. Four mobile-width Chromium checks passed, including a delayed A list after B signs in.

A waiting job shows **Cancel waiting job** only when the linked session's current catalogue supports the bounded `job_cancel` response. The existing Home session, Origin and CSRF checks protect the explicit request. Core performs the atomic cancellation. Home displays the returned terminal status and keeps a status check available after an uncertain response. The exact candidate passed 107/107 Home HTTP/SQLite checks and five mobile-width Chromium checks. The joined signed Core run cancelled the same pending UUID with zero device claims and verified that a foreign account could not cancel or read it.
