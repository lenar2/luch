# DISPATCHER-LUCH-MOBILE-20261206-M16 — complete localized tablet side-navigation labels

**M16_NATIVE_TABLET_NAV_WORDS_VERIFIED / PHYSICAL_AND_LIVE_AUTH_NOT_CLAIMED.** Final author run completed 2026-12-06 08:45:02 UTC (15:45:02 Altai).

Same Mobile Sol Max and existing isolated Android branch `p029/mobile-android-m1-20261206`. Exact M15 parent `769bf771ae8a81f5d153ca49fcb0214ea6bee974`, tree `af81a13cb2b822305f4cd373441fa7d1c12c8211`; clean detached worktree, exact initial remote ref and no duplicate M16 verified. [M15 terminal c7453764239](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7453764239). Source/test/contract-only tree `75efd2fb4cdd0f683739f5036ade73f7d9a9dbe3` (six changed/added files) staged before the full run. No production writes, spend, new backend/worker/queue, GitHub Actions or Founder Mac; iOS source/release/login remains PR37 owner.

## Current ownership, brand and browser admission

- Current Factory, HEA, PR35, PR37 discussions read before editing; M15 source/readback exact, M16 only the prior identified independent next stage and present Dispatcher admission. Existing HEA Founder Pearl/Inter and result-action corrections c7450197166 / c7453206413 remain untouched. Existing authorized sole Pearl publisher [HEA c7453994567](https://github.com/lenar2/ai-factory-evidence/issues/4113#issuecomment-7453994567), [Factory c7453997673](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7453997673), deployed guest start and Preview SSM `e855f1e9-8efd-4bca-9e54-35a491ed1d44` Success, 14:52:57 Altai; separate Stars c7454102360. Android makes no web owner change.
- Actual direct read-only canonical HTTPS from paired existing Linux server, OP-6169714444424b12b794db48c0b3e17f exit 0: `/` HTTP200 10957 B `c7dd10d3a5b9787f8b031bc21665d2ae4840ab2be009253dd6e813b28c67d788`; `/ru/` 200 11970 B `5fd114a97af41b5969a52a0a1c34c1d77c12fedcd5237c956d6da94cf4fdb3d4`, both reference `/assets/guest-task-focus-1.js` exact active M15/HEA asset 200 13938 B `6313a522e337c5b4c65e9f98c79f1b61f332924018fa33ed84767f1c20e98bef`; `/home/` 200 2379 B `33e7f40aec78294dcb335149d7d09c19b7b5acd7c5c733dd99580199bc5aa603`. Both existing Android `/home/guest-browser/?lang=en` and `?lang=ru` return 200, exact published guest HTML 4367 B `7018db81c0eb80081cbb97a735502abeb068562e35860cec64cb5acfc02c3351`, exact canonical respective final URLs. No POST, live login/task, guest-native endpoint or production mutation. The actual existing browser handoff remains.
- PR35 exact `2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24`; current [c7454283724](https://github.com/lenar2/luch/pull/35#issuecomment-7454283724) R7 owner admin/installer dependency and [c7454220380](https://github.com/lenar2/luch/pull/35#issuecomment-7454220380) paid-account boundary separate. PR37 exact `8f1085090e53dc5a893472b8e70081e88d4e0897`; A8 [c7453325806](https://github.com/lenar2/luch/pull/37#issuecomment-7453325806) separate iOS initial ordinary-consent selected-destination audit; M15 Android handoff c7453753940. No overlapping navigation writer or iOS modification/build/release, no Mac.

## Actual corrected native behavior

Same exact saved answer scenario: [M15 before](m15-native-visuals/m15-saved-actions-ru-tablet-900x1000-font200.png) splits “История” into “Истор” / “ия”; [M16 after](m16-native-visuals/m16-saved-answer-ru-tablet-900x1000-font200.png) shows it as a complete word, with the same M15 Copy/Share/Speak in one row. The original fixed rail126dp minus both existing outer/tab paddings (32dp) gave 94dp for the label. Actual approved `labelLarge` system-scaled RU History requires 114dp including one dp rounding room. M16 derives each full localized label width from Compose TextMeasurer, current density/font resolver and the existing actual scaled style; rail is max(126dp, max measured word +32dp). This is adaptive width, not reduced font, forced one-line clipping, ellipsis, icon-only or a new route. Preserve approved exact mark at100dp, existing two selectable destinations/selected visuals, original wide threshold ≥720dp ×480dp and bottom row when narrow; no third account tab. Existing `choose` callback, session/account and workspace state, committed conversation, exact local draft and result ticket actions untouched. [M16 contract](../../contracts/TABLET_NAVIGATION_SCALE_V16.md).

Actual native host (Android API35, mdpi / Compose, not HTML) measured from semantic nodes and actual TextLayoutResult:

| Actual viewport | Navigation group width | Label widths (Chat / History) | Actual tap targets |
|---|---:|---:|---:|
| RU tablet900×1000/100% | 126dp | 28 / 63dp | both110×60dp |
| RU tablet900×1000/200% | **146dp** | 49 / 114dp | both130×76dp |
| EN tablet900×1000/200% | 126dp | 62 / 94dp | both110×76dp |
| RU/EN 720×480 existing wide threshold / 200% | 146 /126dp | 49/114; 62/94dp | both130×76 or110×76dp |
| RU/EN phone320×720/200% | original bottom row320×84dp | 49/114; 62/94dp | both144×76dp |

All labels fully visible one line, width/height overflow false, unellipsized, actual glyph extents inside text bounds; unchanged actual labelLarge font size and font weight/family, configuration fontScale1 or2. Separate nonoverlapping ≥48dp tap targets, native Role.Tab/Selected/SelectableGroup and exactly two independent click actions; full100dp mark once in rail. Actual tablet reconfiguration from fontScale1 to2 recreates Activity with the same retained ViewModel while History selected; explicit locale switch RU→EN while History stays, then actual 720×480 Activity resize, RU selection and Chat return. The same account scope / fixture-a, exact committed conversation, multiline unsent Unicode + whitespace draft remain; one initial synthetic credential exchange and zero sends/new browser/auth actions. Actual phone320/200 explicitly chooses the route, retains exact draft and account scope across bottom navigation and RU→EN while History stays selected; zero sends. Existing M8 tablet profile/draft, M10 actual modal rail background guard, compact first use and M15 enlarged saved-answer native action test also pass. No automatic submit, new identity or permission.

## Author build and tests

Existing authorized JDK17 / Gradle8.9 / AGP8.7.3 / Kotlin2.0.21 / SDK35 min26 / Compose 2025.02.00. Actual initial targeted **6/6 PASS**, BUILD SUCCESSFUL 3m37s, log SHA-256 `40d1adc1dd49b2db01d075732fecac004859dd918266deeabbb21f2e172b363c`; source compiled and both signed debug/instrumentation APKs built. Two new actual native scenarios `NativeTabletNavigationScaleTest`, `NativePhoneNavigationScaleTest`; existing four targeted M8/M10/M15/native compact checks unchanged. No original assertion removed. Full run with fresh loopback exact original Home HTTP/SQLite and synthetic Core only (README):

```sh
LUCH_ROBOLECTRIC_DIR=/path/to/exact/frameworks LUCH_M16_VISUAL_DIR=/path/to/visuals \
LUCH_TEST_HOME_URL=http://127.0.0.1:<fixture-port>/ gradle --offline --no-daemon --console=plain \
 -Pkotlin.compiler.execution.strategy=in-process :app:assembleDebug :app:assembleDebugAndroidTest :app:testDebugUnitTest
```

Actual **BUILD SUCCESSFUL in 9m12s**, exit 0; 69 actionable tasks (1 executed, 68 up-to-date after actual initial signed compile/targeted runs). Final JUnit XML **265/265 Android, 84 suites, 0 failures/errors/skips**, 265 PASS lines (263 M1–M15 + 2 new). Full log SHA-256 `01b2c3859354374550c7b257caf289432f0007a6b3fd0f6ca0da36c72d3f74b8`; exact Home loopback log `8e2d7cbcd64d98173988c3ff771c08c70c4a2ca4b83e1a4d55bc44a9becdd193`. Final M16 actual navigation geometry/scale, scope/draft/locale and reconfiguration tests and all M1–M15 media/account/task/result/notification/voice/chooser/guest-handoff regressions rerun, including M15 RU 900/200% result actions in one row. No real provider/model task. Both final APK copies match signed built bytes exactly.

Independent exact current PR35 Home/Core **109/109** local author HTTP/SQLite log `8b47c08e23d23ebefa7d61f9c6067589de9361dbce26de7ad1e6a5b892aa1cb7`; A38 `5680a1b49a45d21a5201a20c0af100951cdb2d67` **127/127**, log `5cbff7a7b50e915340e2651f647b357558d2fc19fe017438888a2ee293ed897b`; exact existing Google browser contract **6/6**, source SHA-256 `a1c095099f2295fc67ab07de8631e47ceb67bc0fd9dc2e6365384be9258dd880`, log `6a4d9f2c6b25249592fe00cfea713afa3895c42d13f6e4c5da0d898f2705500a` (synthetic SQLite identity / issuer only, no live login).

## Native raster and signed APK receipts

All eight actual native API35 rasters regenerated in final full run, byte-identical to inspected successful targeted captures (same-answer after M16 taken by unchanged M15 native regression and copied under M16 evidence name). Actual real Activity/Compose native-graphics canvas, synthetic text only, not a mockup or physical screenshot. Exact source+8 raster tree before this acceptance document `8c6d21c6af22469c0ad593280dc31a50f1fc9b70`.

| Actual native PNG | Dimensions / bytes | SHA-256 |
|---|---:|---|
| [Same saved answer RU tablet, before/after M15](m16-native-visuals/m16-saved-answer-ru-tablet-900x1000-font200.png) | 900×1000 / 97224 | `b2e2e84e86f8989f6bdf673f29a4a999890853ca5986ef4adf0f5c411a3bb4bd` |
| [RU history tablet, after actual font change](m16-native-visuals/m16-tablet-history-ru-900x1000-font200.png) | 900×1000 / 66367 | `58f8ee2f122c74f960a3f623f8c4cb9cfbacd8c451d9c83ed3a204eff7078e70` |
| [RU chat tablet, same exact draft](m16-native-visuals/m16-tablet-chat-ru-900x1000-font200.png) | 900×1000 / 61796 | `18b2c3827563aed620e93cfddc0ef956ccadfa84c053a9f866793a0607948a62` |
| [EN history tablet, selection retained](m16-native-visuals/m16-tablet-history-en-900x1000-font200.png) | 900×1000 / 67922 | `e9bd78c91f4b814b6750fa3efe6e48242edef2ab9527bf6c2b0da6c25effb938` |
| [RU existing wide threshold / 200%](m16-native-visuals/m16-tablet-history-ru-720x480-font200.png) | 720×480 / 61902 | `04793600e48073dcd97644bd4a5d61b9efebee23f8b2139b3631a9eb6ee3f4f6` |
| [RU phone chat](m16-native-visuals/m16-phone-chat-ru-320x720-font200.png) | 320×720 / 44581 | `8f2e49ab1e8a71dfab065f51234b1886ee23bdbbee15145c50459a02db1a9ecc` |
| [RU phone history](m16-native-visuals/m16-phone-history-ru-320x720-font200.png) | 320×720 / 46742 | `b3bc7e83e8fb760ea669bdac7d69ef89c62135798568c42a28cc2a45a12192eb` |
| [EN phone history](m16-native-visuals/m16-phone-history-en-320x720-font200.png) | 320×720 / 48956 | `e9a26a0ac8b2fa17a800aff21e70d69bba930dc36d148fef9fb40cb882b3fd5a` |

| Actual local APK (binary not published in the repository) | Bytes | SHA-256 |
|---|---:|---|
| `app/build/outputs/apk/debug/app-debug.apk` | 10,660,494 | `dfff5aa7faedaed2a387b7679561b66ea86a51b25c76fb76d9cb79b9db50995a` |
| `app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk` | 1,048,667 | `cf6ea66bb443c87e94153a93bfe3107c928f8cd47215d304c23a0f09da235332` |

Both verify `apksigner` APK v2, one Android Debug signer SHA-256 `52ac679b5c1c896295bb5dd5d9828cee430f50bb340d29325801d92464bba05c`, same as independently reverified exact M15 APK `64580308affe1f193a76146fbbf20d192bf218f00bf0cef4e0a52539e6e5af29`; M11–M15 same signer, M9/M10 older mismatch. Instrumentation APK byte-identical to M15 (new M16 native-graphics tests are host unit tests). Same `com.luch.mobile.fixture`, versionCode16 / `M16-fixture`, minSdk26 targetSdk35, `com.luch.mobile.SessionActivity` launcher; same POST_NOTIFICATIONS and AndroidX application-local signature permission only, no added permission. ZIP entry comparison has exactly new contract asset; no removed entries or brand change; Inter400/550 bytes unchanged. Both APKs saved privately to Founder. Actual ADB list empty, no /dev/kvm; physical Android/device instrumentation/TalkBack/installed IME/in-place installation or upgrade, commercial release/live native auth/guest/task/result NOT CLAIMED.

## Next independent candidate (not attempted)

Actual [RU 320×720/200% phone chat raster](m16-native-visuals/m16-phone-chat-ru-320x720-font200.png) shows fixed complete bottom navigation and a committed ChatGPT route (`ChatGPT · Изменить`), yet unchanged empty-chat guidance still says “Выберите чат и отправьте.”, with the last line partly clipped by expanded composer viewport. Current `ChatPage` empty history `LazyColumn` uses centered arrangement and generic enlarged instruction regardless of committed conversation. Concrete independent next stage M17: verify current owner/admission and absence of duplicate, make existing empty-chat guidance accurate for selected vs unselected conversation and fully reachable/readable in the real remaining viewport at 320dp / 200% with multiline draft, preserving ordinary editor scroll/focus, exact draft, explicit action only, RU/EN, existing brand/phone/tablet and account/session scope. Do not mix this separate earlier empty-state behavior into M16 or alter backend/auth/iOS. Existing dispatcher may admit next stage.
