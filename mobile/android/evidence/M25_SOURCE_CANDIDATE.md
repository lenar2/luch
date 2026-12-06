# M25 — bounded exact chat recovery fairness (Android source only)

## Scope and ownership

Exact base [M24 e409813b02dd995a39c06ea275f865a443e44e4b](https://github.com/lenar2/luch/commit/e409813b02dd995a39c06ea275f865a443e44e4b),
app tree `70a0fba0f88792a16488f162259e058a521dd83e`,
[Factory c7460278579](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7460278579)
and [M24 evidence](M24_SOURCE_CANDIDATE.md). M24 independent HEA review is
separate. M23 exact
`58f0d09a7d4d9be49aa579a8ecfa23687d45d2ed` / independently accepted
[A16 c7459425867](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7459425867)
remains its own candidate. Current HEA
[A17 c7460197141](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7460197141)
concerns iOS, not this Android seam. Current
[PR35 M24 handoff c7460269511](https://github.com/lenar2/luch/pull/35#issuecomment-7460269511)
addresses existing common task identity/admission; no competing Android
fairness owner was found in the current Factory/HEA/PR35 discussions.

No signing recovery, APK, installation, production call or mutation, iOS/PR37,
real Send/cancel, provider reauthentication, new worker, polling or API.
Existing original M17 signer remains the Supervisor/Mobile HEA owner's
separate dependency. No M24 fix is reimplemented.

## Actual existing Home fixture and timing

The exact previously compared PR35 checkout
`2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24` supplies unchanged real Home
HTTP/SQLite handlers. See M24 evidence for the prior actual deployed source
comparison. This turn changes no Home source. The opt-in loopback
`--m24-mode fairness` fixture seeds 26 older original rows and 20 newer
terminal rows **per distinct own account A/B**, directly into isolated SQLite.
First twenty remain nonterminal; odd IDs are ADMITTING without carrier,
even IDs have exact admitted PENDING carrier; originals 22 and 26 are already
proven terminal SQLite rows. Synthetic Core only supplies persistent pending
status. Both the HTTP test transport and synthetic Core prohibit Send/cancel.

The native driver uses the actual loopback Home transport from M24.
Losses and stalls occur **after** the real owned response body. Main-looper
virtual time reaches the actual existing 85s Workspace deadline and cancels
the held coroutine. There is no real 85s wall-time wait or fake status.

The initial deliberately compressed native run also encountered the unchanged
Home's actual **24 POSTs per IP/path per 60 seconds** limiter (HTTP 429).
The far-tail button was reachable, but immediate reread did not produce
a terminal result in that exhausted window. This is not a claim that the
button is intrinsically inaccessible or that a native client may bypass the
server limit. To isolate the scheduling defect, the final synthetic fixture
uses a loopback-only monotonic clock that models 61 seconds of elapsed user
time between recent-History refreshes. Existing Home limiter logic, keys,
thresholds, counters, session expiry, SQLite and POST handlers are unchanged.
No clock or limit change is made to production. Raw initial rapid receipts
are kept separately from the spaced final exact harness.

## Actual defects reproduced on unchanged M24

The three deterministic tests and the tablet native test below fail their
intended assertions on exact M24 with all application sources unchanged.
The same native controls and actual fixture pass on M25.

1. Both eligible recent-history refreshes read exactly original IDs 1–20,
   even though all remain unresolved/admitted and original 22 is terminal.
   The tail is never attempted.
2. The actual first returned body is held until the aggregate 85s deadline.
   M24 restarts from that same first ID on cold reopen. All original markers
   and encrypted draft survive, but the first request can monopolize every
   future recovery window.
3. In the deterministic case, the first exact read returns a matching
   terminal answer and a subsequent read consumes the full aggregate budget.
   M24 discards the entire prefix and retains the terminal marker without
   showing that returned answer.

The **positive manual control already works on M24**: the native tablet
History scroll reaches the last ID 26, Details exposes its actual identity,
first exact read loses its body without removing a marker, retry reads the
same owned ID/UUID and returns its terminal answer; opening the saved detail
reuses the same ID. The separate RU 320×720/200% phone test also passes on
unchanged M24: actual scroll, Details semantics and enabled individual
status action, exact B original 26 and carrier, one read and no replay.
No attachment or history layout change is justified.

### Baseline → candidate actual native observations

| Observation | Exact M24 | M25 |
|---|---|---|
| Initial two eligible batch selections | 1–20, 1–20 | 1–20, 21–23 (23 held to actual shared deadline) |
| Original 22 returned and proven | Not requested | Matching carrier/reply visible despite later timeout |
| Forced next batch first-read deadline | ID 1 | ID 24 |
| Marker of attempted ID before Activity destruction | Absent | Exact 24 |
| Native cold reopen actual Home first attempt | ID 1 again | ID 19, successor of actual restored cursor 18 |
| Exact draft and encrypted record | Unchanged | Unchanged |
| Manual last ID 26 after eligible window | Exact same ID; positive | Exact same ID; positive |
| B actual first batch | B's own 1–20 | B's own 1–20; A markers unchanged |

The native cold witness recreates the actual SessionActivity and vault/session
controller without a new exchange (count remains one), then injects the actual
Home gateway through the existing M24 test attachment seam. Its built-in
offline fixture restoration may attempt local not-found IDs first; hence
cursor 24 becomes 18 before the real Home attachment in the candidate.
The exact next read is the successor of this actual cursor, not the failed
head. The separate deterministic new-Workspace test isolates a cold sequence
without intermediate fixture attempts: M24 reads 1,1; M25 reads 1,2.

The baseline, candidate and phone final harness files are identical:

| Test-only source | SHA-256 |
|---|---|
| ChatRecoveryFairnessTest.kt | 7df91ab63c5d7a4b30526eb25cf413282c20d827f651728c4be3b1d322b0a4df |
| NativeM25RecoveryFairnessTest.kt | b18e5435f3829ad8222cebe7655fa797500e25132e71a5127b832fcfe14be6a7 |
| NativeM25PhoneReachabilityTest.kt | a9762c6e51be6e9ee3e1a32e81592e35e1016abe171f9010a5566e3af4232e4c |

See [baseline raw before/positive receipts](m25-baseline-m24/),
[target XMLs](m25-target-results/) and [actual host-native rasters](m25-native-visuals/).

## Narrow source change

Tested final app tree `e15dbe611eee7432df07e5867b1aa11cc24943e9`,
fixture blob `9b9d7e83d20b9532347db5821fdd0a1c340e02e2`. Exact application
logic changes only Workspace automatic missing-ID readback and the existing
Android opaque journal. `MobileScreen.kt`, `HomeApi.kt`, the shared Home
source, canonical browser handoff and all media/editor/notification/result
flows are untouched.

* One optional opaque per-scope `recovery-cursor:$scope` field in the same
  private preferences stores the last attempted ID before the existing exact
  read. A circular sorted successor walks the missing IDs without eviction,
  even if a cursor ID becomes terminal/visible or its response times out.
  Existing 20 unique read/85s aggregate limits stay unchanged.
* Each valid returned row passes the existing post-body account/scope and
  capability check before the next possibly slow call. Already verified
  prefix survives a later aggregate timeout; changed epoch, definitive loss
  or failed verification still withholds the batch. No new authentication,
  result identity, provider call or polling. More existing account-state
  reads are inside the same aggregate budget, not an extra time allowance.
* Cursor write failure uses an in-process hint and does not change original
  markers or Send admission. Manual exact-ID read does not advance this
  cursor. An unavailable whole recent list still has the existing M24
  cached/unavailable behavior without an automatic batch.

The native M25 target readback retains exact PENDING carrier and ADMITTING
uncertainty, keeps Send disabled with actual selected route and exact Unicode
draft, and retires only the two matching proven terminal original markers
22/26. Same-ID retry and native saved-answer open use exactly original 26
and no Send. B's distinct original requests never inherit A's cursor or data.
The two extra deterministic positive controls verify a previously checked
prefix cannot commit into B after replacement and a failing cursor write
still rotates in the current process without removing an original ID.

## Reproduction

Use the existing authorized JDK17/SDK35/Gradle8.9/Robolectric cache on a
detached worktree, no APK or connected tests. For baseline copy the final
test-only fixture and three sources above to exact M24 without editing
application sources. Start the existing fixture with `--m24-mode fairness`
against exact PR35 and set matching `LUCH_M24_FIXTURE_MODE=fairness` and
`LUCH_TEST_HOME_URL` using printed loopback URL. Run
`:app:testDebugUnitTest` for `ChatRecoveryFairnessTest`,
`NativeM25RecoveryFairnessTest`, and `NativeM25PhoneReachabilityTest`;
candidate additionally runs `ChatRecoveryCursorFenceTest`.
`LUCH_M18_VISUAL_DIR` captures the actual Compose/native host rasters.
Other regression cohorts use the prior fixture modes or unchanged default.

## Verification and compatibility

The first candidate run passed 6/6 new targets; the final fairness cohort
passes **7/7**, including the separate native phone case. The exact M24
identity and both delayed/account-control tests also pass (3/3).
The phone M24/M25 two native screenshots are byte-identical.

Final directed regression: **266/266**, 72 unique JUnit suites, zero
failures, errors or skips. This is a scoped regression, not a claim that the
entire earlier 296-test M24 author run was repeated (37 previously run native
cases outside this seam were not rerun here).

| Actual `:app:testDebugUnitTest` cohort | Tests passed | Suites |
|---|---:|---:|
| M25 fairness / exact read controls and account fence | 7/7 | 4 |
| Exact M24 identity / interrupted admission | 1/1 | 1 |
| Exact M24 out-of-order callback / account fence | 2/2 | 2 |
| Existing contract/state/identity and 21 directed native suites | 256/256 | 65 |
| Total | 266/266 | 72 |

The final cohort includes all 189 previous non-native tests and 67 existing
host-native cases for retained-task recovery, same-result notifications,
session and account separation, M20 editor guards, M21/M22 picker/camera
guards, and speech controls. No APK, install or connected test was invoked.
See [raw regression logs and 72 JUnit suites](m25-regression/), JUnit archive
SHA-256 `0eeb8c553360b3191553fa9e8e3b66463ddf786f8fb623f34b87d7b65e3d5511`.

Separate compatibility worktree: original M23 plus only the exact existing
M24 app/test/fixture delta and M25 delta, without modifying either frozen ref.
Combined app tree `69ca518c2d672e33c76522a8535088f84d52ba50`.
**16/16** passed, 13 JUnit suites: nine native M23 attachment tests and seven
new M25 tests. The 63/63 M23 raster hashes match the original independently
accepted M23; all 5/5 M25 rasters match standalone M25. See
[compatibility JUnit/logs and exact raster manifests](m25-compat-m23/).

No physical-device, actual IME/TalkBack, live session or installed upgrade
claim. Existing server rate window and wider Home task identity/unfinished
retention remain with the existing PR35 owner.
