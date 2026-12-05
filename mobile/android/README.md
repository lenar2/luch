# Luch Mobile M1–M5 — native Android source and acceptance fixture

This continues the existing Android workstream, preserving M1–M4. Kotlin 2.0.21, Jetpack Compose and Material3; Android SDK 35, min SDK 26, JDK 17, AGP 8.7.3 / Gradle 8.9. Native Activity and Compose views, not a web wrapper. One shared product/contract: [mobile contract](../contracts/MOBILE_CONTRACT_V1.md), [M2 media staging/recovery](../contracts/MEDIA_STAGING_V2.md), [M3 session continuity](../contracts/NATIVE_SESSION_V3.md), [M4 native task management/recovery](../contracts/NATIVE_TASKS_V4.md), [M5 observed task notifications/saved results](../contracts/TASK_NOTIFICATIONS_V5.md). Existing iOS PR37 is untouched.

The only build target today is an **offline debug fixture** (`com.luch.mobile.fixture`). Two synthetic accounts, no network permission, no contacts/storage/media-library/microphone permission, no real model calls, no production login/upload/task cancellation and no release variant. M5 adds Android's notification permission/channel only; no server push, new service or worker. Its local wire fixture is test data, not a backend. `SessionActivity` is the installed M5 launcher; historical M1/M2 acceptance Activity remains private. The actual contract adapter `HomeApi` and `HomeHttpTransport` consume the existing Home API, tested separately with real HTTP. The app can explicitly open the existing canonical `luchone.com` Home web entry in a system browser; web sign-in does not authorize the native fixture. A production client must receive a correctly admitted per-session Home/Core client from the existing owner through supported system auth; it must not copy browser cookies or infer an issuer subject.

## Try the vertical slice

1. Install the debug APK on an authorized disposable Android test device. Open Luch (fixture badge is always visible). Choose Chat/Tasks/Account and EN/RU; tap Test sign-in → choose synthetic Fixture A or B in the private approval Activity. On return the latest chosen section opens. Restart verifies the saved synthetic session using the encrypted private vault; no automatic sign-in or task. Open Home in browser is a separate web-only action, not native authentication.
2. Load conversations → Fixture device → chatgpt conversation → enter text → Send. It admits a synthetic job, obtains its saved status/result via the same adapter, and shows the fixture receipt. No fake live token stream.
3. Tasks → Read saved file → Save or Share. The result bytes are exact fixture bytes. The OS picker/share recipient is chosen explicitly by the user.
4. Attach → Photo or video / Files / Take photo / Record video. The OS returns selected Content URIs only. M2 copies actual bytes to private, non-backed-up storage, shows progress/cancel and length/SHA-256 (up to six entries, 20 MiB aggregate fixture bound). A complete selected snapshot survives restart; an interrupted or denied copy must be selected again. Removing it restores normal text Send. Incoming share requires explicit Add to draft; no automatic upload. Dictate uses the installed system recognizer if available.
5. Account → Use another account / Sign out: old workspace and local selected snapshots are fenced/removed, then explicitly sign in with the intended synthetic account. Same verified binding after Activity restart restores the local selected bytes. Expiry/revocation or wrong-account reauth never exposes old state. The M1/M2 legacy regression fixture still exercises A→B→A selected snapshot isolation. The fixture chat server substitute is in-memory; chat durability is exercised separately against Home SQLite.
6. Tasks → observe waiting, dispatched and completed summary/file rows with their exact IDs. Explicit Cancel waiting job applies to the selected existing waiting UUID only. Foreground task page polls the existing bounded status snapshot; Check saved status is a read, not task replay. After lost response/restart, the same verified binding reads the previous UUID and intent receipt; missing list or unconfirmed status never means success. The fixture retains fixed synthetic task states, not a real history/backend.
7. Account → Task notifications → Enable (Android 13+ system permission; System settings manage the channel). Only a new observed proven completion/cancellation can display a local OS notification. In Tasks, cancel the synthetic waiting task or in Chat send one synthetic message and wait for its saved reply. Tap the notification → exact saved result/status in its intended section, with the chosen language unchanged. Save/share the same verified file when available. Initial terminal history, denied permission, repeated final, switched/revoked account or stale tap never creates a duplicate alert or task. No remote push while closed.

## Build/reproduce

With Android SDK 35 and supported Gradle/JDK installed locally (no paid CI or server):

```sh
cd mobile/android
gradle :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
```

No signing key, credential or SDK installation is committed. A build uses the local SDK and an ordinary debug certificate; no GitHub Actions or paid executor. Standard Gradle 8.9 distribution may be used directly. `NativeComposeSmokeTest` exercises M1, `NativeMediaComposeTest` M2, `NativeSessionComposeTest` M3 launcher/approval ActivityResult, encrypted vault, intended section and explicit language, and `NativeTaskComposeTest` M4 actual task cancellation, status polling and original-ID restore after Activity replacement. M5 `NativeTaskNotificationComposeTest`, `NativeTaskNoticePermissionComposeTest`, `NativeTaskNoticeRevocationComposeTest`, and `NativeChatNoticeComposeTest` exercise the installed Activity, system notification manager/channel/immutable content intent, denied permission, restart/cold tap, wrong session and direct saved status/reply/file. Test classes run in independent JVM forks to avoid static native Compose roots persisting across Robolectric Activity suites. `PlatformIntentAcceptance`, `PlatformMediaAcceptance` and `PlatformSessionAcceptance` exercise actual Android contracts there and compile for instrumentation; `AndroidKeystoreAcceptance` is device-only non-exportable AndroidKeyStore acceptance. Use `gradle :app:connectedDebugAndroidTest` on an authorized device; physical/emulator acceptance remains separate from Robolectric.

### Exact Home integration (no production)

From a checkout of this branch, obtain the current Home candidate used for M3/M4 in a **separate detached checkout** at `2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24` (M1/M2 receipts retain their original exact baselines; M4 six task-function source hashes match deployed AWS):

```sh
git worktree add --detach /tmp/luch-mobile-m3-home 2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24
cd mobile/android
python3 -B tools/exact_home_fixture.py --home-checkout /tmp/luch-mobile-m3-home
```

The script prints `HOME_FIXTURE_URL=http://127.0.0.1:<port>/`. In another terminal in the same local environment:

```sh
LUCH_TEST_HOME_URL=http://127.0.0.1:<printed-port>/ gradle :app:testDebugUnitTest --tests '*ExactHomeIntegrationTest' --tests '*ExactHomeTaskIntegrationTest' --tests '*ExactHomeNotificationIntegrationTest'
```

This uses unchanged Home request handlers, account binding, SQLite, chat admission/result checks and native byte-receipt verifier. Only the Core provider is synthetic and the local edge prefix is emulated; credentials are fixture values, not real secrets. The fixture binds loopback and uses a temporary database. The test deliberately loses the send response **after** real Home admits it, constructs a new mobile instance, recovers the same request ID from Home history without a second send, verifies reply receipt and exact binary/Unicode filename, proves B cannot read A's task or file, and exercises the actual session logout route without logging out B. The fixture logs only tool name and synthetic owner; exactly one `chat_bridge_send` should occur. Start with a fresh fixture database each complete run. Without the env URL this extra test is skipped, never substituted with an invented pass.

M4 adds separate synthetic C/D accounts to that same loopback fixture for actual Home waiting-job cancel/status tests: one cancellation per C UUID, lost receipt after Core cancel, readback from a new local journal instance, claimed and completed races, D foreign 404 and C logout while D remains connected. No chat/model replay or real provider. Existing PR35 author HTTP/SQLite cancellation coverage can also be rerun in the detached checkout with `PYTHONPATH=home/app python3 -B home/tests/test_account_core.py`.

M5 uses separate E/F accounts: the existing owned native file's running→completed→not-in-recent-list sequence drives one durable notice; a recreated client still reads the same verified artifact bytes via its exact UUID. An older stored chat reply outside Home's 20-row history is returned by existing `chat_result` directly from SQLite with the exact receipt, zero E/F chat submits/provider result calls; foreign and missing targets are 404, logout fences the old workspace. The M5 tests also exercise the shared JSON vectors. Run a fresh loopback fixture for each run.

For the exact current browser Google login mapping (no production login), download the existing owner's immutable [credential-free source package](https://github.com/lenar2/ai-factory-evidence/blob/cc44389aff3f43d7cb2bc7f80240ad5cbb28fc2b/p029/home-two-entries/20261205/release.json.gz.b64) as its original base64 text file. Then run:

```sh
python3 -B tools/exact_google_contract_fixture.py --home-checkout /tmp/luch-mobile-m3-home --source-package /path/to/release.json.gz.b64
```

The runner verifies its exact Git blob, applies the original Google module/identity guard to an isolated copy with fuzz 0, and tests actual SQLite account/subject/history mapping, browser-bound S256/callback, replay, cancellation, expiry, cross-account refusal and no fake Core authorization. Only issuer exchange/discovery are synthetic. It does not create an OAuth registration or call the provider.

Files and UI are not yet a production mobile release. Existing owner admission of the native callback/exchange and identity proof, real Google completion, Android physical device/Keystore, real Core authorization on both surfaces, actual media upload, common live streaming and remote mobile notification channel remain separate dependencies. M2 transfers, M3 native auth and M4/M5 debug tasks use synthetic fixture ports, not second backends or new production endpoints. The actual M4 cancellation and M5 direct read routes exist in AWS; no live job was cancelled, uploaded, read from a production account or remotely notified by this work. No production modifications are needed to reproduce M1–M5.
