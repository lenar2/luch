# M24 — native task/history/readback identity (source only)

**Status:** independent Android source candidate; no APK, install, signer, live
login, real task Send/cancel, deployment or iOS/PR37 change.

## Ownership and immutable inputs

* Accepted exact base M22:
  `0614809faf711ebd2ba6451233041ddc2ffbafda`, app tree
  `3aa8e30d7d3bbb62e20388291ce31a73ae6f1e0f`.
  [Author c7458240667](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7458240667);
  [independent HEA A15 c7458489202](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7458489202).
* M23 exact `58f0d09a7d4d9be49aa579a8ecfa23687d45d2ed`, app tree
  `b4a754f8ecd0d407f1a6a28dce82d5b07c897b2f`, remained separate.
  [Author c7459159298](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7459159298);
  [independent HEA A16 c7459425867](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7459425867)
  superseded the initially pending M23 acceptance, in source/host scope only.
* M18 `df986a9f520df04dad1d33e67d9d25253f7f1f19`,
  M20 `c23d6b28bca7c13c5d2b0f86e71509373e838e88`,
  M21 `7d8d78b4931df40a0879099ced13912b2df6c87a`, M22 and M23 are frozen.
  The original M17 signer remains the existing Supervisor/Mobile HEA owner's
  separate dependency; no signing recovery was attempted.
* [Dispatcher c7459789506](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7459789506)
  and [Supervisor c7459770137](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7459770137)
  confirmed this existing M24 Mobile Sol Max lane was running. No competing
  attachment producer or new worker. Current PR35 provider/release ownership
  remains unchanged; PR37 remains the iOS owner.

## Actual deployed Home comparison

Read-only inspection of the running existing AWS Home source under
`/opt/luch-home-aws-r1-20261206/app` showed these exact files (SHA-256):

| File | SHA-256 |
|---|---|
| server.py | 4f76e91b4b2eac7e7ebdcca88ab07d6d3c3c28b0f5dc92ff07fdce60848a7e6a |
| account_core.py | 4bd6a4c29ff6b2d49f290044bc412e7a2b5781215a34691d93affe4f725a07f6 |
| native_file_result.py | b4aa297ab019b57c6a9a047803d88049de958dfd2e9b54e78587929e5dffbb1d |
| recovery_tasks.py | aae58da85934dc9d702919c7bd0cfe106fcb3bc0990f1b8692e2b62028b37e59 |

The relevant function AST hashes (SHA-256 of AST dump without positions) match
the exact local PR35 fixture checkout
`2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24`:

| Function | Hash |
|---|---|
| read_native_jobs | e0ab46e6eecda6d412bdfa32284e94f4a2eb09570e0d628003fb87f1760bd018 |
| cancel_native_job | 6295c5fa102a39de41263e0382739c561b6a772c338f7d60d251e59224c24748 |
| _chat_row | d5e70045b7e03d6112f7ce459bedd8604cd2d6a58754517c67a2d6f6472a8451 |
| chat_history | b752547e5694b246cfbaa8c87286cebbee572606405c2b2caee73a7c5de8da64 |
| chat_send | ee9a96513d7919384d6bae1d4f95952438e483a0d1b527b50e5ce521291961b3 |
| chat_result | bb8bd24f6eb85ff32733d5de132f1e2680708045f49b96ca62675b87488d0f2d |

Whole deployed files are not asserted identical to the older fixture checkout.
A later direct read-only recheck at 22:48 Altai confirmed the same running
Home working directory, all four unchanged source hashes and all six matching
function hashes using `ast.dump(node, include_attributes=False)`.
`chat_history` is account+Core-subject scoped, queries non-revoked rows with
`ORDER BY created DESC,rowid DESC LIMIT 20`, including admitting/pending rows.
`chat_result` selects the exact existing Home request ID independently of that
window. An admitting/no-carrier row or proven terminal row is returned from
SQLite; only a known pending/unknown carrier can cause the existing
`chat_bridge_result` read. This is the existing POST read, **not** task
submission. Native status uses the existing bounded `native-jobs` endpoint.
No authenticated production HTTP operation or production database read/write
was performed by these tests.

The deployed broader `recovery_tasks.history` AST hash is
`3a830611b2f370d8ae6566bc9b7f9bae392fcd7f8968cefba5bb62d85b4e3cc0`.
It retains all `SAVED/PENDING/ACCEPTED/WAITING_INPUT` rows and the latest 20
`VERIFIED/REJECTED` rows by its distinct scope/surface. The current native
adapter does not implement that separate existing family. The Home/PR35 owner
must reconcile actual common task identity/admission/retention across surfaces;
M24 only uses the current admitted chat/status reads.

## Reproduced on otherwise untouched accepted M22

Actual SessionActivity/Compose/Robolectric native graphics and the existing
Home HTTP handlers with **real isolated SQLite** and synthetic Core. M24
fixture modes seed distinct A/B request IDs/carriers and native task UUIDs.
The identity mode adds 20 newer existing owned rows after the first real
recent-history read, not through Send. The M24 wire driver rejects Send/cancel;
the Core double also rejects either operation. The callback gate holds the
actual returned loopback HTTP body before deliberately late delivery.

**Fault 1 — false retirement of pending identity.** Home request
`aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1` is PENDING, actual carrier
`a168b9b6-bb07-4d58-ae8a-5e378c7cc2e6`; original
`aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa2` is ADMITTING without a carrier.
Both local opaque IDs simulate an interrupted original response. On M22:

```
M24_ADMISSION_INITIAL unresolved=[] opaqueIds=[] canSend=true
M24_ROLLOVER historyRows=20 originalVisible=false admittingVisible=false opaqueIds=[] unresolved=[] canSend=true readIds=[]
M24_COLD original=null carrier=null admitting=null unresolved=[] canSend=true exactDraft=true opaqueIds=[]
```

The independently executed existing exact read still returned request 1 from
actual SQLite. No duplicate/real submission was attempted; the enabled gate
was the observed defect. The original managed Unicode multiline draft and
its encrypted journal were unchanged.

**Fault 2 — selected saved result cancels its own read.** Selecting exact
saved answer `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa4` from native History
changes the presentation to detail while the real response body is held.
M22 disposes its list's coroutine scope. Actual observation:

```
M24_SELECTED_READ id=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa4 callerCancelled=true phase=UNAVAILABLE sends=0
```

Existing explicit same-ID Retry succeeds. The native status selection under B
also initially became unavailable. The A-to-B old poll test and actual
Chat→History→Chat late-result/navigation control already correctly fenced the
old data and busy state. No cross-account leak was observed or asserted.

Raw baseline receipts under [m24-baseline-m22](m24-baseline-m22/).
An exact repeat used the final candidate's byte-identical test-only
`NativeTaskHistoryContextTest.kt` (SHA-256
`596942e950422ce836125bf6caefe1fd90de6bc8e76548ff1a548b3f63c167eb`)
and the same fixture blob on exact M22; both intended assertions fail,
and the A→B negative control passes. The baseline application source was
unchanged before/after this replay. See
[same-final-harness JUnit/Gradle/Home receipts](m24-baseline-m22/exact-final-harness/).

## Exact source change and final native witnesses

The tested M24 app tree is `70a0fba0f88792a16488f162259e058a521dd83e`;
M24 exact fixture blob is `b6f4d3b4ccb528cff004e0f4415d19b7f1f865c0`.
The change is limited to the existing Android Workspace, local opaque journal,
Home adapter, native selection/History, and synthetic test fixtures. No
attachment-layout code, provider flow, Home route, iOS or release changed.

1. Journal stores the original Home request and its **existing** carrier ID
   under the existing verified account/binding. ADMITTING or no-carrier UNKNOWN
   does not acknowledge the original request. A real admitted carrier remains
   tracked until a matching proven terminal answer.
2. Successful recent history missing a journaled ID uses the existing exact
   `chat_result` read, with a matching carrier/route and account check after the
   response. The existing per-refresh 20-row and 85-second wire budgets bound
   the batch; no ID is evicted. Failed whole-history refresh retains prior
   cached/unavailable behavior without a new observation. Timeout, conflicting
   carrier, missing result and unknown are not completion or permission to replay.
3. Missing tracked IDs have separate honest RU/EN History controls, not fake
   message rows. The original draft, conversation, M20–M22 editor/media fences
   and attachment/send semantics are untouched.
4. Explicit History detail selection now runs in the existing SessionViewModel,
   fenced by observed M20 context, live verified binding/page/locale and the
   exact current terminal observation. The list/detail replacement cannot
   cancel its own read. Close/navigation cancels only the local read coroutine,
   not the Home task. The existing epoch/identity checks reject late replies.

Actual final native identity witness:

```
M24_ADMISSION_INITIAL unresolved=[aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa2] opaqueIds=[aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa2, aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1] canSend=false
M24_ROLLOVER historyRows=21 originalVisible=false admittingVisible=true opaqueIds=[aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa2, aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1] unresolved=[aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa2] canSend=false
M24_COLD original=PENDING carrier=a168b9b6-bb07-4d58-ae8a-5e378c7cc2e6 admitting=ADMITTING unresolved=[aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa2] canSend=false exactDraft=true
```

The real History recovery control at RU 900×1000/200% checks the original
missing ID, preserves both opaque IDs on interruption, and leaves the exact
text and encrypted draft bytes intact. Cold native reopen recovers request
1 with its original carrier. Explicit exact read then returns its proven
original reply; request 1's in-flight marker retires, request 2 remains
unconfirmed and Send remains disabled. No dispatch.

Actual final native selected-result witness:

```
M24_SELECTED_READ id=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa4 callerCancelled=false phase=CHAT sends=0
M24_ACCOUNT_FENCE oldCallerCancelled=false oldReleased=true oldIds=[a968b9b6-bb07-4d58-ae8a-5e378c7cc2e6, a868b9b6-bb07-4d58-ae8a-5e378c7cc2e6] currentIds=[b868b9b6-bb07-4d58-ae8a-5e378c7cc2e6, b968b9b6-bb07-4d58-ae8a-5e378c7cc2e6] currentTarget=b868b9b6-bb07-4d58-ae8a-5e378c7cc2e6 phase=STATUS sends=0
```

The actual old body returns while the new account's exact task read still owns
busy; it does not display A or clear B. Late returned detail and retained old
row action across the Chat→History→Chat round trip leave current Chat intact.
A distinct held lost-read response genuinely shows UNAVAILABLE, then existing
explicit Retry reads the same original saved request — no rerun. Host tests use
the Android test environment's reduced-motion setting so deliberately held
progress indicators do not block the frame driver; native UI is still real,
and no app animation/brand asset changes.

Raw target XMLs under [m24-target-results](m24-target-results/); actual before
and after rasters under [m24-baseline-m22](m24-baseline-m22/) and
[m24-native-visuals](m24-native-visuals/). The screenshot
`m24-selected-slow-read-en-tablet.png` is unavailable on baseline and displays
the exact saved answer on candidate. `m24-bounded-history-timeout.png` shows
the incorrectly enabled baseline Send versus candidate uncertainty banner
and disabled Send, with identical local text. These are native host rasters,
not physical-device or production authentication acceptance.

## Reproduction

Use the existing authorized JDK17/SDK35/Gradle8.9/Robolectric cache on a
detached worktree, no assemble, connected tests, signing or install. Actual
unchanged Home source is the exact PR35 checkout above. Start fresh loopback
fixture per mode:

```sh
python3 -B tools/exact_home_fixture.py --home-checkout /path/to/exact-PR35 --m24-mode identity
# In the test shell, use the actual printed loopback URL
LUCH_M24_FIXTURE_MODE=identity LUCH_TEST_HOME_URL=http://127.0.0.1:<port>/ \
  gradle --offline --no-daemon --console=plain -Pkotlin.compiler.execution.strategy=in-process \
  :app:testDebugUnitTest --tests 'com.luch.mobile.NativeM24PendingIdentityTest'
```

Restart fixture with `--m24-mode callbacks` and matching environment; run
`NativeM24ResultSelectionTest` and `NativeM24AccountTaskFenceTest`. Set
`LUCH_M18_VISUAL_DIR` to an output folder to retain actual rasters.
For baseline, copy the M24 **test-only** test/fixture sources to a detached
exact M22 checkout; leave all M22 app sources unedited. Other regression
cohorts run the fixture in its unchanged default mode.

## Regression and compatibility receipts

Final exact candidate: **296/296**, 105 disjoint JUnit suites, zero failures,
errors or skips. This is every prior M22 test (287) plus nine new M24 tests.

| Cohort | Suites | Passed |
|---|---:|---:|
| Existing Native M22 regressions | 58 | 104/104 |
| Existing other + new identity/wire cases | 44 | 189/189 |
| M24 exact delayed callback controls | 2 | 2/2 |
| M24 exact cold identity/recovery | 1 | 1/1 |
| **Total** | **105** | **296/296** |

[All exact final JUnit XMLs](m24-regression/junit-105-suites.zip)
(archive SHA-256 `f4510a1aad8241844ee692c18908c16317650981e51dae641691cf96a677e99e`) and
[native Gradle log](m24-regression/m24-final-native.log) /
[other Gradle log](m24-regression/m24-final-other.log).
The native Gradle task completed successfully (104/104, 12m08s); an
outer local script read-offset error after Gradle success skipped its
copy step, so the actual complete Gradle JUnit outputs were copied
directly and parsed (58 suites, no failures/errors/skips). No product
test was rerun or counted twice. The new aggregate timeout case uses
virtual coroutine time; real held returned bodies are in the native
tests. The initial candidate exposed an offline-observation regression;
after correcting the distinction between an unavailable list and a
successful bounded list, the original offline test and all former
Home/SQLite, task, session, artifact, voice, notification, editor, picker
and camera regressions pass on the final exact app tree.

The independent M23 compatibility check used a **third detached source tree**:
exact M23 with only the exact M24 app/test/fixture delta applied, without
touching the M23 commit/ref. Combined app tree
`fe481a4138854e591a2d3471fe8250afae3cbed9`. All 12/12 passed:
the nine M23 attachment review/progress cases (EN/RU 320×720 and 900×1000,
100/200% font, 1/6 local files) and all three M24 delayed/reopen cases.
All **63/63** resulting M23 native raster files have identical SHA-256 to
the original independently accepted M23 files, and **10/10** M24 rasters are
byte-identical to standalone M24. This is actual native compatibility, not
just a textual merge or a new candidate for M23. See
[compatibility XMLs, logs and both raster hash manifests](m24-compat-m23/).

The app/evidence scope remains separate from physical and live acceptance.
