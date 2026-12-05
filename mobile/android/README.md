# Luch Mobile M1 — native Android source and acceptance fixture

This is the separate Android workstream requested by Founder M1. Kotlin 2.0.21, Jetpack Compose and Material3; Android SDK 35, min SDK 26, JDK 17, AGP 8.7.3 / Gradle 8.9. Native Activity and Compose views, not a web wrapper. One shared product/contract: [mobile contract](../contracts/MOBILE_CONTRACT_V1.md). Existing iOS PR37 is untouched.

The only build target today is an **offline debug fixture** (`com.luch.mobile.fixture`). Two synthetic accounts, no network permission, no contacts/storage/media-library/microphone permission, no real model calls, no production login or upload and no release variant. Its local wire fixture is test data, not a backend. The actual contract adapter `HomeApi` and `HomeHttpTransport` consume the existing Home API, tested separately with real HTTP. A production client must receive a correctly authenticated per-session Home/Core client from the existing owner through supported system auth; it must not copy browser cookies or infer an issuer subject.

## Try the vertical slice

1. Install the debug APK on an authorized disposable Android test device. Open Luch (fixture badge is always visible).
2. Load conversations → Fixture device → chatgpt conversation → enter text → Send. It admits a synthetic job, obtains its saved status/result via the same adapter, and shows the fixture receipt. No fake live token stream.
3. Tasks → Read saved file → Save or Share. The result bytes are exact fixture bytes. The OS picker/share recipient is chosen explicitly by the user.
4. Attach → Photo or video / Files. The system returns only selected items. They are visibly local and prevent a text-only submission that would drop attachments. Removing them restores a normal text send. Sharing content to the activity offers it for draft review, not automatic Send. Dictate uses the installed system recognizer if available.
5. Account → Fixture B: A's conversation, read file, draft, pending share and selected attachments disappear. Switching back reads A's fixture history in that app process. The fixture server substitute is in-memory; durability across actual client restart is exercised separately against Home SQLite, not claimed for the offline UI.

## Build/reproduce

With Android SDK 35 and supported Gradle/JDK installed locally (no paid CI or server):

```sh
cd mobile/android
gradle :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest
```

No signing key, credential or SDK installation is committed. A build uses the local SDK and an ordinary debug certificate. Standard Gradle 8.9 distribution may be used directly, no checked-in wrapper binary. `NativeComposeSmokeTest` launches the actual native Activity and drives its Compose semantics in Robolectric API 34; `PlatformIntentAcceptance` verifies Android picker/share intents and exact file bytes there and on a real instrumentation target. `MobileUiAcceptance` exercises device-only Compose clicks; use `gradle :app:connectedDebugAndroidTest`. A software-only emulator boot was incomplete on the M1 host; device/emulator instrumentation and physical device proof remain separate.

### Exact Home integration (no production)

From a checkout of this branch, obtain the existing Home candidate in a **separate detached checkout** at `b8f99b1c56fd87a897ca16a929b13b645b6a7350`:

```sh
git worktree add --detach /tmp/luch-mobile-m1-home b8f99b1c56fd87a897ca16a929b13b645b6a7350
cd mobile/android
python3 -B tools/exact_home_fixture.py --home-checkout /tmp/luch-mobile-m1-home
```

The script prints `HOME_FIXTURE_URL=http://127.0.0.1:<port>/`. In another terminal in the same local environment:

```sh
LUCH_TEST_HOME_URL=http://127.0.0.1:<printed-port>/ gradle :app:testDebugUnitTest --tests '*ExactHomeIntegrationTest'
```

This uses unchanged Home request handlers, account binding, SQLite, chat admission/result checks and native byte-receipt verifier. Only the Core provider is synthetic and the local edge prefix is emulated; credentials are fixture values, not real secrets. The fixture binds loopback and uses a temporary database. The test deliberately loses the send response **after** real Home admits it, constructs a new mobile instance, recovers the same request ID from Home history without a second send, verifies reply receipt and exact binary/Unicode filename, then proves B cannot read A's task or file. The fixture logs only tool name and synthetic owner; exactly one `chat_bridge_send` should occur. Without the env URL this extra test is skipped, never substituted with an invented pass.

Files and UI are not yet a production mobile release. Real canonical account login, Android physical device and iOS build, installed real Core authorization on both surfaces, actual media upload and common live streaming remain separately named dependencies. No production modifications are needed to reproduce M1.
