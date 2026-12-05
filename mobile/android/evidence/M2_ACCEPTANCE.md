# SUPERVISOR-LUCH-MOBILE-20261206-M2 — Android selected-media acceptance

**M2 SOURCE + NATIVE SELECTED-BYTE FIXTURE VERIFIED / NO LIVE UPLOAD OR RELEASE.** Final run 2026-12-05 18:26:34 UTC (2026-12-06 01:26:34 Altai).

## Exact identity and owner boundary

- Branch `p029/mobile-android-m1-20261206`, parent `22c5b117ef7ff72acfc6efa5ca81412e378888c1` (M1 verified). Tested root tree before this evidence note: `b3cce6adb7e4cdf697998978a26cc1242724f345`, 22 changed/added files, only Android and shared mobile contract.
- [M1 preserved receipt](M1_ACCEPTANCE.md). Actual latest PR35 Home `6c6ca5be562a6f6f284e548d38cbb5591fd05713` tested without modifying its code; source blobs server `fa2bf624a1b3177a8474fa1c161d752042c90a6f`, account_core `bcb618f3723dde0374f7526c1a1cdc653ae0944f`, native_file_result `f8fb7e2d2525acb97904f97c0d5d63870464097c`. Read PR42 Home candidate `64a4d08636f0b45c63d84c97e84d32d19a2ccf46` POST body/dispatch; no established common upload route. Telegram A31/A32 source/owner receipts consumed; their 20 MiB / six-file constraints inform M2 fixture, not a production mobile capability. [Exact contract and boundaries](../../contracts/MEDIA_STAGING_V2.md).
- PR37 latest observed `5930e1d1f439b33b25c8f672d00f41d91411700a` (local Xcode build script/readme), existing iOS author retains source/login/build/physical acceptance. No modifications to PR35, PR42, PR37, PR4209, production, or main.
- Local toolchain from M1: Temurin JDK 17.0.21.1, Gradle 8.9, AGP 8.7.3, Kotlin 2.0.21, SDK35, Compose BOM 2025.02.00. Actual command with `LUCH_TEST_HOME_URL` from documented loopback fixture: `gradle -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:testDebugUnitTest :app:assembleDebugAndroidTest`. **BUILD SUCCESSFUL, exit 0. JUnit 53 tests, 0 failures, 0 errors, 0 skipped.**

## Actual tested outcomes

| Suite | Count | Evidence |
|---|---:|---|
| MediaStageStoreTest | 10/10 | Shared photo/video/document hex fixtures copied and re-read exact bytes/hash/order; actual 20 MiB and six-entry boundary, unknown/incorrect lengths and oversized/empty camera rejection; no partial bytes after cancel or lost grant; provider close on cancel; interrupted local record and tamper; scope isolation; durable revoke/purge intent after interruption. |
| MediaDeliveryTest | 10/10 | Explicit synthetic admission checks; durable same-id/manifest before any port call; one submit despite lost receipt/cancellation/overlap; status-only recovery; missing status remains uncertain; reservation interrupted before response; false/mismatched account/length/hash/receipt, revocation mid-transfer, impossible progress and corrupt journal denied. No real network/endpoint/model upload. |
| MediaDraftControllerTest | 3/3 | M1 composer fenced before copying and until explicit removal; no duplicate chat Send; same-account restored local bytes versus other account; stale picker epoch, cancellation before worker and failure requiring dismissal. |
| NativeMediaComposeTest | 1/1 | Actual native Activity/Compose semantics in Robolectric API 35: real synthetic FileProvider incoming share, explicit add, local filename and checksum, upload-unavailable message and disabled Send, B cannot see A, return to A restores same bytes, remove clears. |
| PlatformMediaAcceptance | 2/2 | Android system multiple photo/document picker contracts; actual ContentResolver on synthetic scoped camera/Share output URI, exact selected byte copy, cleanup source and reopen staged snapshots. No external camera/recipient actually launched. |
| PlatformMediaPermissionTest | 2/2 | Synthetic registered ContentProvider denies the actual resolver open after successful metadata (permission revoked); no bytes/ref; delayed actual ViewModel picker callback cannot attach to B after A→B switch. |
| M1 regression | 25/25 | Workspace 9, HomeApi 11, Stream 2, actual exact current Home HTTP/SQLite 1, native Compose API34 1, Android picker/share/export 1. All passed, including one real Home admission to synthetic Core, lost admission response, same-id history/result and B foreign result/file 404. Home synthetic provider call tally: one chat_bridge_send, two chat_bridge_result, no replay. |

During author verification, Kotlin rejected a custom getter smart cast (corrected), then cross-test AndroidX FileProvider static root retained a previous Robolectric data directory. Test harness reattaches the manifest provider to current context, not widening production URI roots. M1 and M2 Compose semantics now run in separate API34/API35 sandboxes; both passed in the full final run. Earlier separate M1 smoke also passed. No failed test is counted in the final acceptance.

## Binary verification

| Local output | Bytes | SHA-256 |
|---|---:|---|
| app-debug.apk (version M2-fixture/code 2) | 9,940,639 | `2f5637d4479c7219d9fd199291e675d63f157243a289716492c03f895463d93d` |
| app-debug-androidTest.apk | 1,048,963 | `c765c0e49edcd03d2aa4fa2458e51f2bae904bfc4409e4984932de99445a5ae0` |

`apksigner verify --verbose` app APK: verifies, v2 true, one local debug signer. Actual `aapt dump permissions`: only AndroidX application-local signature receiver permission. No INTERNET, CAMERA, microphone, broad storage/media permission. APKs/credentials/toolchain not committed; hashes and build recipe recorded. Android instrumented test APK compiled, no physical camera/device/emulator launch in M2 (M1 host software-only emulator did not boot). Fixture is offline and clearly labelled. No production login, media upload, provider/model, physical acceptance, or common stream claimed.

## Next

Owner handoff: same shared account/binding generation and admitted common upload/status/receipt contract from existing Home/Core owner; PR37 keeps iOS lane, PR4209 keeps Telegram A31/A32. M3 independent Android session continuity, system-browser/auth callback bound to existing verified Home/account contract in isolated fixture if live route remains absent. No second backend or competing release.
