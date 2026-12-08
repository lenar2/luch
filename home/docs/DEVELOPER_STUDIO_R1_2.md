# Studio SDK quickstart — R1.2 candidate
Use the private saved configuration export inside Studio. It includes the saved app ID, callback and requested scope, not an OAuth client or consent. The checker uses the existing exact R15.6.1 SDK from [#4055](https://github.com/lenar2/ai-factory-evidence/pull/4055), source [pinned here](https://github.com/lenar2/ai-factory-evidence/blob/7fc4a54f1fdd3a037c4d07aefc3f53ca77936f49/P029_LUCH/r15-6-1-developer-sdk-20261113/luch_core_sdk.py); SHA256 `0fb75debd4fbf7eb507ef07890e864cad1c87b7038e6f55d3f6f624e8a4a5a94`. No SDK copy or second runtime is introduced.

Download `studio-app.json` and `studio-sdk-check.py` to validate the exported manifest locally.

    python3 studio-sdk-check.py studio-app.json --validate-only

The local result reports `sdk_bytes_verified: false` until you supply `--sdk-file luch_core_sdk.py` from the exact approved SDK package. With that file present, the checker compares its SHA-256 to the pinned digest.

For staging, set `LUCH_MCP_ENDPOINT`, `LUCH_OAUTH_CLIENT_ID`, `LUCH_REGISTERED_REDIRECT_URI` (must match saved draft) and `LUCH_OWNER_GRANTED_OAUTH_TOKEN` through the existing issuer's authorized OAuth/PKCE flow. Never paste secrets into the manifest, UI, arguments or output.

    python3 studio-sdk-check.py studio-app.json --sdk-file luch_core_sdk.py

Default is actual SDK tool discovery, not execution. For an explicitly granted synthetic file, configure `LUCH_GRANTED_DEVICE_ID` and `LUCH_GRANTED_TEST_FILE`, then use `--read --expected-sha256 <expected test content hash>`. Only the result digest/size is reported. The checker distinguishes no granted tool, denial/revocation, uncertain action outcome, mismatch, and returned result. It never retries actions automatically. HTTPS is required except an explicitly selected `--isolated-fixture` at existing gate or loopback. A fixture result is NOT Core proof; even a real endpoint response does not itself attest that the token belongs to this Studio app. Client registration/binding is not yet implemented. Independent QA and actual browser acceptance remain open.

Reproduce: `python3 home/tests/test_studio_r1.py`, `python3 home/tests/test_studio_sdk_check.py /path/to/exact/luch_core_sdk.py`. Next: bind saved draft to issuer-registered client with real owner consent and use the exact #4055 isolated gateway/authority/provider harness; no second issuer.
