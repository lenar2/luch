# P029 Unified Inbox R2 — common provider operations
05.12.2026. Reuses PR35 Instagram/Avito and PR39 Direct reply, not another Inbox store or another runtime. F167/F168/F172 first slice.
## Contract
One `home.app.unified_inbox.execute(subject,client,operation,args,resolve=...,version=...)` implementation for both authenticated routes. `DESCRIPTORS` supplies shared JSON Schemas. Register each operation only through the existing route-specific registry and authorization machinery, not a bypass of existing provider grants. Caller supplies trusted subject/client; user tool args cannot choose account IDs, tokens, scope, or operation IDs.
- `inbox_list`: providers=["instagram","avito"] (one or both); optional limit and cursors map. Returns provider-local status, normalized threads, next cursor, complete flag. Failure of one provider is not an empty inbox and does not erase the other provider result. Both bindings rechecked before aggregate release.
- `inbox_history`: pass exact thread object returned by list; optional cursor/limit. Instagram parent page limit and position retained, independent child message limit. Account/client/provider/connection generation pinning prevents stale refs from rebind/regrant. No provider paging URLs or tokens returned. Unknown sender/direction/time/attachment text stays unknown.
- `inbox_reply`: Instagram text reply to selected inbound message; exact thread and inbound message ID, body, optional page cursor. Uses PR39 Direct reply with existing standard window, owned thread/anchor, matching provider receipt. Core must supply an existing stable operation ID and existing persistent dispatch_once boundary. Do NOT pass an unjournaled direct callback. Avito write deliberately not exposed; FL.ru/R58 remains unchanged. Provider-confirmed != delivered/read.
- No new queue, DB, runtime server, credentials, or source enrollment. R58 drafts, event subscriptions, GetCourse and FL source integration not completed by this slice.
## Dual port integration
Owner: https://api.lenarsalimov.ru/luch/mcp. Public: https://api.lenarsalimov.ru/luch/core/mcp. Factory source: https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7435258512. Actual latest protected AWS source is not the legacy Zagon R5. Existing authorized Core release writer must wire trusted resolver + provider binding + current operation preferences + persistent write/receipt boundary into BOTH current registries. The Python facade does not register tools in the existing Node runtimes itself. Do not copy Founder credentials or use public control-server execution to bridge the provider. The operation must share an authorized provider connection/receipt mechanism rather than create a separate ledger per port. Source port registration and authenticated real tests remain OPEN.
## Test
On the paired Zagon isolated directory /tmp/luch-inbox-r2-td6BXD:
```sh
python3 -B -m unittest -v home.tests.test_unified_inbox
python3 -B -m home.app.instagram_professional
python3 -B -m home.app.instagram_direct_reply
python3 -B -m home.app.instagram_comment_reply
python3 -B -m unittest -v home.tests.test_avito_inbox
```
28 new + 20 Instagram read + 18 Direct reply + 12 comment reply + 16 Avito = 94 passing tests, OP-85156cbe967046fdbd4cf649cef92e38. Provider HTTP and dispatch journal in tests are fixtures; distinct owner/public simulated contexts are not actual authenticated endpoint tests. No real external send. Independent parent/history page limit bug corrected; cross-account, stale grant, mid-call revoke, aggregate revoke, partial provider errors, receipt replay/conflict, uncertain send and schema tested. Existing public Home client regression included by Avito tests, not actual public Core registration.
Actual deployment and live credentials are not claimed. User will authorize Instagram when available; develop independent features meanwhile.
