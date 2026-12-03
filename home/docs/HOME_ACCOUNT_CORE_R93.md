# Home R93: account-owned Core adapter

Continuation of the existing Home author branch, not a second Core or model route. The public Core endpoint and issuer are the existing R161 contract; `core_mcp.py` retains R161 MCP initialization and account catalogue discovery (source oauth_link.py SHA256 a740d0e9274e5b2e9cdc1f923a408ddb89db608bd6428c3b87c9290957c9a42e). The existing Agent001 private model/owner route is unchanged. No paid API.

## Activation dependency

Core owner must admit a dedicated Home public OAuth client for the exact existing issuer and public Core audience, with callback `https://luch.lenarsalimov.ru/home/api/core/callback`, public authorization-code/PKCE exchange, authenticated UserInfo, and matching token client_id/sub/aud. Set `LUCH_HOME_OAUTH_CLIENT_ID` in the Home runtime only after that admission; the Telegram client is rejected. Existing public route returned 401 without authorization; no live Home client or account token is established by this candidate. See evidence issue #4187 comment 7352042832.

## Behavior

Home's signed-in session initiates linking, discovers the provider's actual catalogue, and can explicitly request device_list. Every new task discovers availability afresh. Results and state are stored in the user's SQLite history, with duplicate IDs not replayed; a late result cannot survive revocation. Disconnect removes Home-local permission and stored results; it does not globally revoke the user's Core credentials or device permissions. Tokens and OAuth state live only in process memory, so a restart or logout requires reconnecting; existing account mapping persists until disconnect. The panel does not claim that all catalogue operations are implemented in Home or that a model reply is connected.

## Executed author checks

On paired Zagon in isolated scratch checkout, real Home HTTP and SQLite with a separate loopback OAuth/MCP fixture: `python3 home/tests/test_account_core.py` 32/32; `test_api.py` 30/30; `test_owner_agent.py`, `test_owner_agent_availability.py` PASS; `node home/tests/test_owner_agent_ui.cjs` 12 synthetic DOM checks; `node --check home/frontend/app.js` and `git diff --check` PASS. Operation OP-8244e571d71c455486d039d279c404d9. Old R9.2 UI test had a stale historical-text assertion even on parent d072e77; corrected expectation, not private model behavior (OP-998431cdb8c44c25b562b8b7de233324). This is author integration evidence, not live OAuth, model, browser rendering, or production acceptance. No Founder Mac, deployment, paid API, or change to Core/Studio/Telegram/installer.
