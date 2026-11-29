# HEA-P029 R9.2 actual browser evidence

Date: 2026-11-30 (Altai local time)
Exact application source: `360357986215c847c82623d84193a971209b345d` (Home author branch `hea/home-r9-owner-core-status-20261129`).
Parent: `61145753c5a943968fd930ac277df8d90e05e8c6`.

These are real rendered Chrome screenshots of the exact candidate frontend served by the isolated local Home HTTP harness on the paired Mac, backed by a temporary SQLite database and a synthetic owner-bound read-only status provider. The test-only harness served a separate local script to accept browser confirmation dialogs; that script and all harness files were removed after execution and are not part of the product source.

- `desktop-1200.png`: Chrome desktop viewport 1200 × 693 CSS px, Russian UI, Agent001 status-only route checks with earlier/latest observations timestamped.
- `mobile-390.png`: Chrome narrow/mobile viewport 390 × 751 CSS px, Russian UI, same observation distinction.

English and Russian were both exercised on desktop and mobile. The live browser fixture was an isolated local test account; no production/product account, external send, paid model call, deployment, Core change or installer change was used. No physical iPhone test is implied.

Author test results on this source tree:
- `home/tests/test_owner_agent.py`: PASS — owner isolation, CSRF, duplicate/no replay, revoke discards late reply, interrupted job no replay; provider synthetic.
- `home/tests/test_owner_agent_availability.py`: PASS — socket-only model disabled, wrong owner denied, status-only consent, disconnected revoke, Unix HTTP transport with synthetic verifier; model E2E false.
- `home/tests/test_api.py`: PASS — 30 scenarios, two-user isolation, CSRF, revoke/logout/account deletion, no external network.
- Browser: actual desktop/mobile layout and interactions; unavailable model leaves message input/send disabled; status-only consent succeeds; late status result after revoke is persisted as failed with no receipt; earlier and latest route observations display distinct labels and timestamps.

Remaining: real owner-bound Agent001 route/model reply and independent QA/Critic acceptance. These screenshots are author evidence, not product acceptance or release approval.
