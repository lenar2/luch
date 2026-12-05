# FOUNDER-LUCH-MOBILE-20261206-M1 — Android acceptance receipt

**Result:** M1 SOURCE + NATIVE FIXTURE VERIFIED / LIVE RELEASE NOT CLAIMED. Final local run finished 2026-12-05 17:42 UTC (2026-12-06 00:42 Altai).

## Exact identity

- Parent `dd28b0007c35deea46e4ce43e256b543ec9d4437`; separate workstream `p029/mobile-android-m1-20261206`.
- Tested source root Git tree (before adding only this evidence note): `1a50dbffb1cd7f8c4f51ea9f288091f380420524` (28 added files). No edits to existing paths or PR37 source.
- Exact Home source tested: `b8f99b1c56fd87a897ca16a929b13b645b6a7350`, unchanged server and account/receipt code. Synthetic Core and two synthetic accounts in a temporary SQLite database; loopback HTTP only.
- Current iOS reference: PR37 `5bbe1b14aee550a0d369fbb1f4eab98025d4caf7`. Its owner retains iOS source, physical-device, system login and release work.
- Linux local workspace, JDK Temurin 17.0.21.1; Gradle 8.9, AGP 8.7.3, Kotlin 2.0.21, Compose BOM 2025.02.00, compile/target SDK 35. No paid resources or external CI.

## Build and tests — actual final run

`gradle -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest` with `LUCH_TEST_HOME_URL` set by the documented exact-source fixture runner: **BUILD SUCCESSFUL, exit 0**. Final JUnit XML: **25 tests, 0 failures, 0 errors, 0 skipped**.

| Suite | Count | Observed assertions |
|---|---:|---|
| WorkspaceTest | 9/9 | Explicit chat/task/file flow, lost acknowledgement restored with same request id, missing history remains unknown, A→B late send/file isolation, selected media not silently dropped, UTF-8 request limit, revocation clears state, journal write failure does not submit. |
| HomeApiTest | 11/11 | Actual loopback HTTP, exact request routes/Origin/CSRF/body, response/receipt identity, one-shot POST 503/redirect/cancellation, wrong account, wrong request/carrier, exact file bytes and Unicode basename, denied/non-attachment/oversized file, restricted local content URI. |
| ExactHomeIntegrationTest | 1/1 | Actual existing Home HTTP/SQLite + receipt verifier; deliberately lost send response after admission, fresh client recovered same row, two result reads produced proved synthetic reply; exact binary + Cyrillic filename; B denied with 404 on A result and file. |
| StreamProjectionTest | 2/2 | Shared JSON fixture, duplicate/foreign/gap handling and snapshot reconciliation, receipt/terminal state rules. |
| NativeComposeSmokeTest | 1/1 | Actual FixtureActivity with Compose semantics on Robolectric API 34: device/conversation choice, native composer, send and result, Tasks/file, account switch. |
| PlatformIntentAcceptance | 1/1 | AndroidX photo/video picker and document picker intent, FileProvider-scoped Content URI share, metadata, reject file URI and exact content-resolver output bytes (Robolectric API 34). |

Actual existing Home fixture Core calls: `chat_bridge_send=1`, `chat_bridge_result=2`, A owned `job_status=1`, B foreign `job_status=1` (404), B foreign chat result rejected at Home before provider call. No automatic submit retry. This is not live ChatGPT/Claude or real provider acceptance. The fixture receipt is explicitly synthetic.

## Binary proof and limitations

| Output | Bytes | SHA-256 |
|---|---:|---|
| app-debug.apk | 9,798,148 | `3c83e7990bf23e40988c5f7fe8b354c78b8f22f1f7329219af33fa2cfb764db4` |
| app-debug-androidTest.apk | 1,041,108 | `670f20dcf7aae7340e25df6a0980f53a05fd7ec867e06cd3fa65c36b3c19ae07` |

`apksigner verify --verbose` on app APK: verifies, v2 signature true, one local debug signer. `aapt dump permissions`: only the AndroidX application-scoped signature receiver permission `com.luch.mobile.fixture.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`. No INTERNET, broad media/storage, camera or microphone permission in the APK. No APK, signing credential, SDK or real user data committed; source/build recipe and hashes are the handoff.

The former full Compose/Espresso-style test on JVM did not settle on this host. It was kept as Android device instrumentation; actual native Activity/Compose semantics were instead exercised directly in Robolectric, which passed. API35 ATD emulator installed locally, no /dev/kvm; forced software emulation reached an ADB device but did not complete boot in bounded run, so no native device install/launch or device-only instrumentation PASS is claimed. Final debug and instrumentation APKs compiled. Visual pixel/physical phone, tablet/TalkBack, real native OAuth and real Core/media/stream transport acceptance remain open, not fabricated.

## Next

Shared contract: [MOBILE_CONTRACT_V1](../../contracts/MOBILE_CONTRACT_V1.md), [stream fixture](../../contracts/stream-v1-fixture.json). Android M2 independently implements selected-media byte staging/recovery against the common existing Core/Telegram media contract; PR37 remains owned by the original iOS engineer. No second upload backend, production/writes to other branches, model call, financial action, public release, new worker or paid resource.
