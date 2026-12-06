# DISPATCHER-LUCH-MOBILE-20261206-M10 — actual native modal conversation chooser

**M10_NATIVE_FULL_SHELL_MODAL_CHOOSER_VERIFIED / PHYSICAL_AND_LIVE_AUTH_NOT_CLAIMED.** Final author run completed 2026-12-06 02:53:07 UTC (09:53:07 Altai). Same existing Mobile Sol Max and isolated Android lane. No production writes, new backend/worker/queue, paid resource, GitHub Actions or Founder Mac.

## Exact source and owner boundary

- Parent exact M9 `726f958cfa4dc00652990dc9687c7bf670d90d94`, tree `3ff2e34481e57dc00f12973e5663d6706af2d40e`; before editing, direct `git ls-remote` verified existing `p029/mobile-android-m1-20261206` still at that parent, no M10 change. Detached clean worktree at the exact parent. Final tested 16-file source/contract tree `d77b2e442f86edc91f78b0c23d36a71e8fc4a62a`, no unstaged changes; source plus four exact final native graphics receipts before this acceptance document tree `f399e23ab9e900fe53ca946b44cf930d18d825af`.
- Consumed entire [Mobile HEA A2 c7448731636](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7448731636) and [A3 c7449600044](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7449600044). A3 independently visually/source accepted M9 HEA-M8-02 with scope; HEA-M8-01 was still open and explicitly assigned here. A3's separate iOS canonical consent-language and intent continuity P0 remains PR37's sole owner. Actual PR35 head `2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24` and PR37 `7c298f26854a9cfb345f9599657580fe62acf5a1` both independently read at start and before publish; no shared Home/website/Core, iOS source, release, provisioning, auth or device change. [Approved Pearl R6/Inter/full wordmark manifest](../../contracts/brand-tokens-v8.json) and M9 exact [guest/answer boundary](../../contracts/GUEST_AND_SAVED_ANSWER_V9.md) untouched. No native production guest or auth invented.

## Actual corrected interaction

The M8/M9 local Chat-only scrim and pane left the header/locale/profile/refresh and compact/tablet primary navigation outside its scope. Replaced that local overlay with a genuine `androidx.compose.ui.window.Dialog`: separate focusable, touch-modal Android window, default Back/outside dismissal, centered adaptive panel, real whole-window `FLAG_DIM_BEHIND` at 0.30. Complete scaffold is retained visually behind it, but hidden from accessibility via clearing/invisible semantics; primary controls are disabled and their callbacks check the live modal state even when invoked from an outdated cached action. This includes draft edits, explicit Send, picker/media, saved-answer export/read, profile/locale/refresh and navigation. Normal M1–M9 paths remain when modal is closed.

Opening hides software keyboard, clears editor focus and stops speech/interrupted dictation just as M8's context change did. Explicit Close has focus; dismissal of the exact request (Close, OS Back or outside-window touch) restores focus to the trigger after dialog detachment, not the editor. Touch-mode focus properties were added after an actual initial focus-return failure, then verified with native semantics. Reopening does not revive an old choice/dismissal. A local transient opening is scoped to exact workspace epoch, account journal scope, current session identity, explicit locale and Chat section. Logout/revocation/account or section change hides and invalidates it. No persistent modal or second queue.

Current committed device/provider/thread is visually marked. Re-read the existing options and its available device if already selected (otherwise the only available device), never automatically choose a conversation. Fresh choices become actionable only after current reads. Browse a different device without modifying the committed route; cancellation preserves the still-available exact route and multiline unsent draft, and only explicit choice writes the existing M8 remembered route. `Workspace.loadConversations`/`selectDevice` accept guard rejects responses after cancellation or replaced context. A successful current read proving the old route/device unavailable may clear that invalid route, never resurrect or silently replace it. Closing UI is not cancellation of a Home task. No Send, provider generation, login or account reauth on choosing/cancelling. Existing actual original PR35 device/options/chat contract only; detailed [M10 shared semantics](../../contracts/NATIVE_CONVERSATION_MODAL_V10.md).

Mobile width targets available width minus 32dp, capped at 560dp; height capped at 600dp within configuration bounds; actual tested 288dp panel on 320dp / 200% and 560dp on 900dp tablet. Heading/Close remain above scrollable choices, large labels wrap, exact Pearl and Inter 400/550, RU/EN, existing app mark, no wallpaper-derived palette. Synthetic multi-device/10-route options are injected only into the native test Application via the same debug Home wire fixture; installed default fixture preserves two original synthetic accounts/single route, no live provider capability.

## Actual full build and acceptance

Existing JDK17/Gradle8.9/AGP8.7.3/Kotlin2.0.21/SDK35/min26/Compose 2025.02.00; exact offline API34/API35 Robolectric JAR cache. Fresh exact original PR35 loopback HTTP/SQLite and original M1–M9 tests. Reproduce (see README):

```sh
LUCH_ROBOLECTRIC_DIR=/path/to/exact/frameworks LUCH_M10_VISUAL_DIR=/path/to/visuals \
LUCH_TEST_HOME_URL=http://127.0.0.1:<fixture-port>/ gradle --offline --no-daemon --console=plain \
 -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest
```

Actual first whole-run attempt stopped at the old test-only four-minute watchdog after 127 PASS and no detected product test failure (the interrupted run's XML was not saved); extended that existing finite test-only watchdog to ten minutes, not a runtime/product change. Final actual **BUILD SUCCESSFUL in 6m 30s**, exit 0, 69 actionable tasks including both exact signed APKs. Final JUnit **238/238 Android, 66 suites, zero fail/error/skip (231 M1–M9 + 7 M10)** and 238 PASS lines; full Gradle log SHA-256 `ba2406d05cd3ff2cfd6533cc78dacf02db86be968c2e05bc3e535710b66b5e89`. Existing original PR35 Home/Core independent 109/109, exact A38 `5680a1b49a45d21a5201a20c0af100951cdb2d67` 127/127, exact existing Google browser contract 6/6 synthetic SQLite/HTTP (source SHA-256 `a1c095099f2295fc67ab07de8631e47ceb67bc0fd9dc2e6365384be9258dd880`). No production task/account/auth. Native fixture harnesses now drive the actual separate Android Dialog root; no old assertion removed or mocked chooser substituted. All M1–M9 prior native, M9 clipboard/selection/chooser, brand, voice, task/media/artifact, exact Home and account tests rerun successfully.

| Actual new test | Count | Verified effect |
|---|---:|---|
| ConversationModalContractTest | 3/3 | Late missing device or route read after cancellation cannot change original selected route/draft. Current authoritative missing route is not resurrected. Exact epoch/account/session/locale, new opening identity and switch fence. Zero send. |
| NativeConversationModalTest | 1/1 | Actual API35 SessionActivity with two synthetic devices, two explicit different real fixture routes, native window not `NOT_TOUCH_MODAL`/`NOT_FOCUSABLE`, DIM flag/0.30. IsDialog semantics, hidden background, cached actions on Chat/History/profile/locale/refresh/Send/media/voice/editor cannot mutate; no extra authority inspection/send. Initial Close focus and restored trigger focus, not editor; cancel retains exact stored route and original multiline Unicode draft. Native outside event and Back dismiss; stale old choice and close cannot act in new modal. Explicit new route only, same stored draft, one initial synthetic exchange, zero send. |
| NativeCompactConversationModalTest | 1/1 | API35 actual RU 320×720 200%, title no visual overflow and reachable Close, long 10-route LazyColumn scroll to last row/wrapped label; no clipping or task dispatch; exact last explicitly tapped route and original draft. |
| NativeTabletConversationModalTest | 1/1 | API35 actual 900×1000 RU tablet, 560dp bounded centered separate modal covers whole rail/header; stale rail action and Android outside-window event do not navigate; unchanged draft, no route auto-selection or send. |
| NativeConversationRevocationTest | 1/1 | Actual modal dismissed by original account revocation; no old draft/route, stale callback rejected after account B restores; only explicit B device/thread admitted, zero send. |

`ConversationModalDeviceAcceptance` compiled in the real instrumentation APK; it injects a physical-screen-coordinate pointer on the covered History control via Instrumentation and Android Back, then checks only the modal dismissed and original draft/navigation remained. Not claimed executed on a device.

## Native visual and APK receipts

Four actual final API35 host-native graphics frames inspected by author. The harness draws the actual existing Activity decor and actual Android Dialog decor, compositing the real Window dim flag/amount and center position; this is a native-host two-window render, not a simulated chooser or physical display capture. All full-shell nav/rail/header are dimmed; original draft visible underneath, selected current route indicated in EN; 200% title/Close remain and scrolled last route wraps. Approved brand untouched.

| Raster | Size | SHA-256 |
|---|---|---|
| [EN phone modal](m10-native-visuals/m10-chooser-en-390x844.png) | 390×844, 52257 B | `1dda785e68864732130ef84e38cbc13c881f8b924ac32ce2fb2974a6a0578302` |
| [RU 200% initial](m10-native-visuals/m10-chooser-ru-320x720-font200.png) | 320×720, 50389 B | `4b3e3d250dbf1215de331f5ee6fdc8f4d53624519fc0d1cf5a19935a0d0c2154` |
| [RU 200% scrolled](m10-native-visuals/m10-chooser-ru-320x720-font200-scrolled.png) | 320×720, 45749 B | `8b4e49a70f9df529e62f81184d5a94f74b654864d6569ec63095e0883be218eb` |
| [RU tablet modal](m10-native-visuals/m10-chooser-ru-tablet-900x1000.png) | 900×1000, 57202 B | `6f57970f32fdd3768534091284e7bf7dbedaeb8b700259397dbac07784d95db6` |

| Actual local APK (binary not published/committed) | Bytes | SHA-256 |
|---|---:|---|
| `app/build/outputs/apk/debug/app-debug.apk` | 11,193,772 | `7babee8aea30563b01cd21ac779dd0c61b086adf4e37c63a8f332a7c702f1778` |
| `app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk` | 1,066,010 | `7c6fb73801a946ab00d670a25fb582cef1c5ccfe4f62da8ba52bbb9562495222` |

Both `apksigner verify --verbose --print-certs`: Verifies, APK v2 true, one local Android Debug signer SHA-256 `d383f56a1b12b46aaac33b2d537fcaf6e2489bf02eba95151b733939d5abe84c`. **This resumed environment's default debug signer differs from M9 `32f6067011f1956df37091311699475901795e4bf17bf8a535399182fe2799de`.** No signing configuration or release key change in source; not an update-compatible receipt over an existing M9 installation with the old signer. No device installation or removal performed. For a later in-place fixture upgrade, use the matching authorized prior debug signing identity or a separately approved clean fixture install. `aapt`: `com.luch.mobile.fixture`, versionCode10 / `M10-fixture`, minSdk26 targetSdk35, `com.luch.mobile.SessionActivity` launcher; existing POST_NOTIFICATIONS and AndroidX application-local signature permission only. No INTERNET, microphone, broad storage, new release variant or auth permission. ADB actual device list empty and /dev/kvm absent. Physical Android WindowManager/IME/TalkBack, physical iOS, real native production guest/account/task/result and agreed latency remain separately unverified.

## Next independent M11

Native real guest and account admission remain current shared-owner dependencies; do not make competing APIs or repeat web release work. Until admitted, the next independently useful HEA A2 correction is the compact 320dp RU at 200% first meaningful-use action: reduce only incidental vertical space above the truthful existing draft/browser handoff so the principal action is reachable earlier without shrinking typography, truncating approved brand, faking native guest/auth or hiding access. Reassess actual current HEA/owner source before work. Existing iOS A3 consent continuity remains PR37 owner.
