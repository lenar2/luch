# SUPERVISOR-LUCH-MOBILE-20261206-M23 — local attachments and return to the exact draft

Source-only Android candidate derived from A15-accepted M22
`0614809faf711ebd2ba6451233041ddc2ffbafda` (tree `b7ea9d659c018286ca39dfaffeb2704b87dbfba5`,
app subtree `3aa8e30d7d3bbb62e20388291ce31a73ae6f1e0f`).
Candidate ref `p029/mobile-android-m23-source-candidate-20261206`, exact
tested app source/test subtree `b4a754f8ecd0d407f1a6a28dce82d5b07c897b2f`.
Existing Mobile Sol Max; no release or new authority.

## Current ownership and exact scope

- [M22 native final](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7458240667),
  [A15 independent acceptance and precise M23 scope](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7458489202),
  and [A14 original secondary observation](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7457712864)
  read in full. Direct existing Supervisor `mobile-current.json` revision 72,
  `RUNNING / NATIVE_ADMITTED`, blob `52c0e9f177b0eedcdfb585fe2ba45268fd5c90dd`;
  exact M23 marker and unique existing native admission. No M23 ref or competing
  M23 assignment existed at start. [Supervisor actual admission c7458663363](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7458663363),
  [exact checkpoint commit](https://github.com/lenar2/ai-factory-evidence/blob/85294146c26d0f734edfdf2d8820b81d95f9aa0d/ops/factory-conveyor/solmax-continuity/mobile-current.json),
  [Dispatcher active M23 c7458878867](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7458878867)
  read before handoff.
- Actual PR35 head `2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24` and PR37 head
  `556a66b3b65e692af4ea4886add41a14b08fb22c` reconciled with current owner
  comments. This is native Android local presentation only, not the existing
  Home balance/private transport or issuer admission work. Latest
  [PR35 c7458874740](https://github.com/lenar2/luch/pull/35#issuecomment-7458874740)
  reports issuer 4/4 installed and distinct R7/F315/Calendar owner work, not an
  attachment endpoint or new M23 authority. PR37 retains all
  iOS source/release/auth/physical-device work.
- M18 `df986a9f520df04dad1d33e67d9d25253f7f1f19`, independently accepted M20
  `c23d6b28bca7c13c5d2b0f86e71509373e838e88`, M21
  `7d8d78b4931df40a0879099ced13912b2df6c87a`, and M22 are preserved.
  Original M17 signer recovery remains the separate Supervisor/Mobile HEA dependency.
  No key access/check/recovery, substitute signer, APK assemble/sign/install/release,
  actual task submission, live authentication, user media, production write,
  Founder Mac, GitHub Actions, paid resource, new worker/queue/backend.

## Actual baseline M22 reproduction

The exact, unchanged M22 app ran in a separate detached worktree with a new test-only
[baseline harness](m23-baseline-m22/NativeAttachmentReviewTest.kt),
SHA-256 `aa84a82deb87fca2b1a5d5a8014bd254c9a3bf8ff3048e48540f527fb25cfc8a`.
[Gradle log](m23-baseline-m22/gradle.log) exit 1, 2m, two actual native failures.
The new tests exercise the real SessionActivity, existing synthetic authorized account
and conversation, actual M2 controller/byte store and native Compose layout/semantics/
graphics at API 35. They stage one and six deterministic long mixed Cyrillic/Latin
file names with exact 10–15 B local streams; no provider/system picker, external
camera, actual user file, or actual Send. The previously accepted picker/capture
tests separately exercise their real application callbacks through host registries.

| Actual measured baseline | One local file | Six local files |
|---|---|---|
| RU phone 320×720 / 200% | Editor 264×**0**, Send 56×**0** | Editor 264×**0**, Send 56×**0** |
| EN tablet 900×1000 / 200% | Editor 704×136; Send 56×56; raw SHA in primary semantics | Same; only 144dp nested file list |

Both show raw SHA-256 in the primary semantics, technical route wording and an
additional 144dp scroll region; no explicit file-review entry point. On the phone
the editor and Send are actually clipped away, not merely an aesthetic concern.
Neither test is a missing-byte, upload or text-loss claim. Exact original
[phone failed JUnit](m23-baseline-m22/TEST-com.luch.mobile.NativePhoneAttachmentReviewTest.xml),
[tablet failed JUnit](m23-baseline-m22/TEST-com.luch.mobile.NativeTabletAttachmentReviewTest.xml),
[phone 1 file](m23-baseline-m22/m23-ru-320x720-font200-main-1.png),
[phone 6 files](m23-baseline-m22/m23-ru-320x720-font200-main-6.png),
[tablet 1 file](m23-baseline-m22/m23-en-900x1000-font200-main-1.png) and
[tablet 6 files](m23-baseline-m22/m23-en-900x1000-font200-main-6.png).

## Narrow source result

Only the app presentation file `MobileScreen.kt` changes app behavior (M22 blob
`eac608545703ec17f2fae9c7acd0d7e5b7016f3a` → M23
`e4c6aaf48a5b9a473866c3930561ec2a5e1ad891`).
The compact count/blocker/progress card opens a native modal with one vertical
scrollable body. Count, an actual-overflow scroll cue and the accessible
“Back to draft”/“К черновику” action remain outside the scroll body. The account's
committed rows use their existing individual IDs; no batch-delete action. Names
wrap at actual Inter text scale, Remove/Details have full named accessible
labels and at least 48dp touch targets. Exact requested EN/RU local-only
explanation is shown for READY snapshots; failures are not described as saved
bytes. Actual per-file states and sizes, known read/expected progress, unknown
size with actual copied bytes, original cancel/retry/notice dismissal and
explicitly expanded complete SHA-256 details are preserved. No fake percentage,
no upload/code route claim, no automatic export or remote operation.

The existing editor remains mounted; `MediaReviewRequest` is a local presentation
of the existing `SignedInEditorAnchor` and media scope, not a new account,
transfer or per-keystroke gate. An old dialog action cannot act on a reopened
window. Only actual settled empty media state returns automatically to the
same editor after explicit per-ID removal; cancel/Back/outside/close do not delete
files or send text. The actual existing `state.canSend && !media.blocksSend` gate,
M20 editor, M21 picker, M22 capture, M2 account/photo/video/document/permission
and six-file / 20 MiB bounds are unchanged. `FixtureActivity.kt` remains exact
M22 blob `1623acb162b8bf3c36456cc14c6dec3bc145cdd5`. No `src/main` source or
asset/token changes, no iOS/backend changes. The now-redundant filled-draft hint
is hidden only while local-file review owns the next action. See
[local-only V23 UX contract](../../contracts/ATTACHMENT_REVIEW_V23.md).

## Actual candidate targeted matrix

Same local byte-store and editor witness, expanded to the complete requested
matrix (2 sizes × 2 explicit locales × 2 text scales × 1/6 files = **16
layout combinations**). Final test-only source SHA-256
`253fa77c771bffe8a07a1d484adaf75320e8b1b9bce1b65ae7ddbca2d2e68a86`.
The original baseline harness is retained verbatim; final tests add the full
review and progress checks, measured-position scrolling, and one native
process per locale/scale scenario using the existing per-class fork.
Earlier multi-method host test attempts reused a synthetic sign-in/session root:
six later cases failed before reaching the media screen; isolating the native
suite (existing runner design) fixes the harness rather than changing auth.
An initial unknown-length animated host progress probe timed out; the final
actual unknown-length path displays copied bytes, unknown size and native
indeterminate accessibility semantics instead of a misleading percentage.
No live authentication or signing environment work.

**Final exact target 19/19 PASS, 19 suites, zero errors/failures/skips**, exit 0,
5m53s. [Raw target Gradle log](m23-target-results/gradle.log) SHA-256
`959614a49dfd52630f0bf2b622c7306628dc4a3d91d844ce05dab5d4cc080bc4`,
[individual JUnit results](m23-target-results/), [63 raw host-native PNGs](m23-native-visuals/).
Eight new layout tests plus one new actual progress/failure test; ten existing
M2/M3/M21/M22 host tests also passed. Four existing UI tests only follow the
new explicit review entry before checking their original names/bytes/ownership,
then return; prior context, provider, byte, recovery and draft assertions remain.

| Actual geometry, both 1 and 6 files | Visible editor (dp) | Visible Send (dp) | Exact result |
|---|---:|---:|---|
| RU 320×720 / 100% | 264×82 | 56×56 | PASS |
| EN 320×720 / 100% | 264×82 | 56×56 | PASS |
| RU 320×720 / 200% | 264×136 | 56×56 | PASS |
| EN 320×720 / 200% | 264×136 | 56×56 | PASS |
| RU 900×1000 / 100% | 704×82 | 126×48 | PASS |
| EN 900×1000 / 100% | 704×82 | 84×48 | PASS |
| RU 900×1000 / 200% | 698×136 | 56×56 | PASS |
| EN 900×1000 / 200% | 704×136 | 56×56 | PASS |

In all eight actual layout tests: count and review affordance fully visible,
no raw primary hash and no additional inline file scroll; each of six long
names can be reached with full actual unclipped text-layout bounds at actual
font scale and approved Inter font family, no ellipsis; each named Remove has
actual fully visible bounds, accessible name and 48dp minimum target. The
review's sole scroll region reaches the full final file and full SHA-256 only
after explicit Details. Back, close and a retained Remove from a closed prior
window preserve every byte/ref/ID. Actual per-ID removals preserve all other
refs and bytes (6→5→…→1→0); only last settled removal returns to the same
native composer and enables the existing text action. Exact Unicode multiline
draft, encrypted journal bytes and `TextRange(197,197)` caret unchanged in all
eight cases. All new scenarios sends=0.

Selected direct before/after and user-path rasters:
- [RU phone baseline 1](m23-baseline-m22/m23-ru-320x720-font200-main-1.png) →
  [M23 same phone 1](m23-native-visuals/m23-ru-320x720-font200-main-1.png);
  [baseline 6](m23-baseline-m22/m23-ru-320x720-font200-main-6.png) →
  [M23 6](m23-native-visuals/m23-ru-320x720-font200-main-6.png).
- [RU 320/200 review with exact explanation](m23-native-visuals/m23-ru-320x720-font200-review-6-top.png) →
  [last long file and its actual Remove](m23-native-visuals/m23-ru-320x720-font200-review-6-last.png) →
  [one remaining file](m23-native-visuals/m23-ru-320x720-font200-review-1.png) →
  [same draft with enabled text Send](m23-native-visuals/m23-ru-320x720-font200-return-empty.png).
- [EN tablet six files](m23-native-visuals/m23-en-900x1000-font200-main-6.png),
  [full review and exact plain copy](m23-native-visuals/m23-en-900x1000-font200-review-6-top.png),
  [sixth item](m23-native-visuals/m23-en-900x1000-font200-review-6-last.png),
  [technical details only](m23-native-visuals/m23-en-900x1000-font200-details.png).
- [RU phone normal text](m23-native-visuals/m23-ru-320x720-font100-main-6.png),
  [EN phone normal text return](m23-native-visuals/m23-en-320x720-font100-return-empty.png),
  [RU tablet enlarged](m23-native-visuals/m23-ru-900x1000-font200-main-6.png),
  [RU tablet normal](m23-native-visuals/m23-ru-900x1000-font100-review-6-top.png),
  [EN tablet normal last](m23-native-visuals/m23-en-900x1000-font100-review-6-last.png).

Actual progress/failure case (RU 320/200): first actual 4096 of 8192 B copied
shows [50% and 4.0/8.0 KB](m23-native-visuals/m23-progress-known-review.png).
Another actual copy with unknown expected size displays
[4096 B and unknown size](m23-native-visuals/m23-progress-unknown-review.png),
with indeterminate accessibility semantics. Actual native outside-window
dismissal leaves the active copy and previously saved 4 B document untouched.
Explicit existing cancellation closes the bounded synthetic stream, retains
the previous byte snapshot, creates the existing CANCELLED entry (no invented
ref), and requires its own explicit Remove. An actual denied synthetic stream
produces [PERMISSION_DENIED](m23-native-visuals/m23-progress-denied-review.png)
without a byte ref. Import failure notice dismissal alone preserves the
original file. Only explicit final removal enables text; exact draft and
journal unchanged; sends=0. [Progress JUnit](m23-target-results/TEST-com.luch.mobile.NativeAttachmentProgressReviewTest.xml).

The graphics are actual Robolectric native Android/Compose host rasters of
the Activity and real Dialog windows, not generated visual design images or
physical Android device screenshots. Test-only selected streams and account
fixtures, no actual user file or live auth; modal Back/outside are actual
host window callbacks. Existing M21/M22 retained provider/camera fixtures
and synthetic byte recovery tests passed; not physical camera/picker acceptance.

## Full exact Android regression and evidence custody

**296/296 PASS, 110 distinct JUnit suites, zero failures/errors/skips.**
The exact `(classname, name)` union contains all 287 accepted M22 test
identities and exactly nine new M23 identities, no duplication. Total XML
suite time 714.545s. Existing 12-minute Gradle test watchdog unchanged.
Three disjoint cohorts on the same tested app source/test subtree
`b4a754f8ecd0d407f1a6a28dce82d5b07c897b2f`, existing offline JDK17/
Gradle8.9/AGP8.7.3/Kotlin2.0.21/SDK35/Compose/Robolectric and exact local
Home PR35 checkout `2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24`:

| Cohort | Suites / tests | Result |
|---|---:|---|
| [Final target](m23-target-results/gradle.log) | 19 / 19 | exit0, 5m53s |
| [Remaining native suites](m23-full-regression/native-gradle.log) | 48 / 94 | exit0, 8m24s |
| [Remaining prior non-native suites](m23-full-regression/other-gradle.log) | 43 / 183 | exit0, 1m39s |

[All 110 raw XMLs](m23-full-regression/junit-110-suites.zip), archive integrity
verified, SHA-256 `e43ad76aabecf113ac013cca2ec40c3ca66d2211acb7e397a7d9fde5dcba68da`.
Native log SHA-256 `a254af55dc9c53eace3918de72d4922bdc6ab59316d6666b8318caed0cb11ea8`;
other log SHA-256 `3af0eef0378736818b564275fa0f2db41dc835da5b9d3e97e98d06348769242d`.
All six exact current Home HTTP/SQLite integration tests passed; fresh
[target](m23-target-results/home-loopback.log),
[native](m23-full-regression/native-home-loopback.log) and
[other](m23-full-regression/other-home-loopback.log) loopback logs retained.
The cohorts compile and test the same application/test subtree; adding the
documentation-only V23 Markdown (not read by any fixture) refreshed the
existing contracts-resource tasks in the remaining native run. All executable
JSON fixtures unchanged. No new capability or live Home send.

All 63 new M23 PNGs have exact [SHA-256 manifest](m23-native-visuals/SHA256SUMS)
and were integrity-checked. [Comparison of all 27 retained prior M18/M20/M21/M22
host rasters](m23-regression-visuals/comparison.json): M18 9/9 and M20 6/6
byte-identical; M21 5/6 and M22 3/6 identical. The four expected visual changes
are the positive attachment/camera review windows and the M22 route switch
with its existing document. See [new M21 three-file panel](m23-regression-visuals/m21-positive-selected-en-900x1000-font200.png),
[M22 two captures](m23-regression-visuals/m22-positive-captures-en-900x1000-font200.png),
[M22 current route before](m23-regression-visuals/m22-route-before-en-900x1000-font200.png)
and [after the late capture](m23-regression-visuals/m22-route-after-en-900x1000-font200.png).
That last before/after pair is again byte-identical:
`c78691e2eb7a2debf931007a3560e994820d59866436c3b64c1df0c9d616ca2f`.
The preserved existing document still blocks Send, and the stale old camera
does not add any row, ref or provider access. This is the intended visual
delta, not a change to the M21/M22 context invariants.

No signing/assemble/APK packaging/installation tasks appear in the final
Gradle logs; no APK output directory. `packageDebugUnitTestForUnitTest` is
the existing host-resource preparation only. M18/M20/M21/M22 source and
original signer dependency stay frozen; no new signer or upgrade claim.
This is **author-verified source/host-native candidate**, not independent
acceptance, device installation, actual Android OAuth, system-camera or
remote upload acceptance. Existing Mobile HEA scoped independent review is
the next owner action, with original signing recovery and PR37 iOS
ownership unchanged. No additional unverified engineering task proposed.
