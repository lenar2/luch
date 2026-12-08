# M26 · Earlier recovered answers in Android History

## 1. Reconciliation

[Founder boot recovery R1](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7469921570) and
the current same-owner resume authorized continuation. The nine visible
calls from M26 ended with detached checkouts after the source and ownership
reconciliation. The original interaction contains those calls and the
interruption receipt. No M26 application edit or executed test appeared in
that trace. Workspace maintenance later removed the transient checkouts
and cached toolchain. Git restored the exact [M25 base](https://github.com/lenar2/luch/commit/e885129df3f9cfa275d60673726e23c182cd4eea)
with app tree `e15dbe611eee7432df07e5867b1aa11cc24943e9` and unchanged fixture
blob `9b9d7e83d20b9532347db5821fdd0a1c340e02e2`. Exact Home checkout
`2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24` supplies the original HTTP and
SQLite handlers. [Interruption receipt](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7462480398) ·
[Four-stage checkpoint](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7517863201)

Mobile HEA A18 scoped acceptance supplied the specific M26 scenario.
The later Mobile HEA A17 evidence concerns native artifact lifecycle.
PR35's existing owner proposed retaining unfinished rows alongside the
newest 20 terminal rows. On 8 December, the PR35 source head
`f6a2d407d96e916b1356953fb132e0193dd29f37` still has the same
`account_core.py` blob `bcb618f3723dde0374f7526c1a1cdc653ae0944f`
as the pinned fixture. Its ordinary chat History returns the latest 20 and
its exact result read accepts one original owned request ID.
[A18](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7461086804) ·
[Current HEA supplement](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7517537900) ·
[PR35 retention owner](https://github.com/lenar2/luch/pull/35#issuecomment-7460464363) ·
[Core retention receipt](https://github.com/lenar2/ai-factory-evidence/issues/4187#issuecomment-7460471530)

## 2. Original behaviour

The original Kotlin Workspace and HomeApi ran against the existing
`--m24-mode fairness` loopback Home server. Each synthetic account has 20
newer terminal entries and older originals 22 and 26 still present in
SQLite. Workspace started with a known carrier for 22 and a lost admission
response marker for 26. The original read returned both actual replies
and retired both pending markers. Both opened from History before refresh.
The same 20 newer responses appeared after refresh and when opening a
fresh Workspace, with 0/2 of the older originals. The independent exact
read controls returned both originals with their original carrier from
Home. B's read of A returned 404. Revoking A in the synthetic SQLite
fixture produced 403 for the old A result and B could still read its own.
The test transport forbids Send and cancel. [M25 JVM before log](m26-verification/m25-baseline-jvm.log) ·
[M25 Home fixture log](m26-verification/m25-baseline-home.log)

Both native controls on exact M25 reproduce the same failure on the
unchanged fixture. EN tablet at 100% and RU 320×720 at 200% each open
both originals before refresh, return through native Back and report
0/2 after refresh and cold Activity reopen. The 20 newer rows, managed
draft and ready composer remain present. Both cases fail the intended
History discoverability assertion and execute the same native harness as
the candidate. [M25 native baseline XML and logs](m26-verification/baseline-native/)

## 3. Android candidate

Retiring a proven pending ID writes its reference and clears the pending
and admission entries in the same journal edit. The bounded list keeps
the last 20 recoveries under the verified account scope. A reference holds
the original request ID, exact carrier, Home receipt, creation time and
body fingerprint. The journal stores no message or reply text. It
retains the most recently recovered receipt even when the original
request is older than its other 20 receipts. A definitive account loss or
native logout discards that scope's references.

History fills unused slots in the existing 20-read/85-second batch with
exact Home reads for earlier recovered results. Pending rotation takes
priority. The exact reply, route, original time, carrier and receipt must
match, followed by the existing account/capability verification after
the body. History merges returned originals with all 20 newer rows.
When the pending batch is full, an earlier answer appears as a dated
reference with the existing open action. The action reads the same
original and presents the existing unavailable state if Home can no
longer verify it. This path does not require notifications.

The scoped JVM run passes 23/23, including the same two-account actual
Home/SQLite scenario, three reference tests and the selected M24/M25
and Workspace regressions. Both originals reappear after ordinary
refresh and fresh Workspace in the same History rows. The exact draft
and available composer survive, and there are zero submits.
[M26 JVM log](m26-verification/m26-candidate-jvm.log) ·
[M26 Home fixture log](m26-verification/m26-candidate-home.log)

The checked-in Kotlin sources and actual SessionActivity/Compose
tests pass **4/4** on the host using Gradle 8.9, AGP 8.7.3, SDK 35,
Build Tools 34.0.0, Kotlin 2.0.21 and Robolectric 4.14.1. The JVM target
is 17 and the restored host ran JDK 21. Android host assertions cover
EN 900×1000 and RU 320×720 at 200% text. Both original rows are reached
by their visible message and open button after refresh and Activity
replacement, with the same 20 newer rows, answer, carrier and saved
session. The managed draft and encrypted record remain exact, and
the composer is ready after terminal retirement. Native notifications
are denied in both M26 scenarios. The EN test holds the actual result
body for account B, revokes B's synthetic session and confirms the
late body stays hidden. The other two cases exercise the existing
M25 fairness/timeout path and RU 200% manual check.
[Native test reports](m26-verification/candidate-native/) ·
[Four host rasters and SHA-256 manifest](m26-verification/rasters/)

The independent M23 worktree plus M24/M25 source reproduces the earlier
tested app tree `69ca518c2d672e33c76522a8535088f84d52ba50`. The current M26
application and test delta applies cleanly there to
`c083d6d5bab8016fda66ba06494bd8da00363cae`. This is a source composition
check. The candidate itself has app tree
`8d0e0267f32ba600b9ee8b63c37f575995ed3391`.

The same `ChatHistoryContinuityTest.kt` and
`NativeM26HistoryContinuityTest.kt` serve as before/after harnesses.
Their SHA-256 values are
`818ccec51cd8334c8fe8631eb6ed870bb867a7e6c29160e3a1f001714e140b17`
and `f6959392786edd48b5f4b47400dd0ee5229587136493e147ecca1d6ccdbb15bf`.
Run the existing exact loopback fixture in fairness mode and pass its
URL as `LUCH_TEST_HOME_URL` and `fairness` as `LUCH_M24_FIXTURE_MODE`.
Use `:app:testDebugUnitTest` with the two `NativeM26*HistoryTest` suites.
Use a fresh fixture for the JVM continuity case because it revokes
synthetic account A at the end. `LUCH_M18_VISUAL_DIR` captures the host
rasters and receipt trace.

## 4. Owner handoff

Previously recovered originals can be read through the current exact
contract. Older terminal records that this device never tracked or that
M25 already discarded cannot be enumerated through the latest-20 list.
The existing Home owner remains responsible for account-scoped
discoverability of those records through the common History contract.
An original pruned by Home cannot be reconstructed by this candidate.
Independent Mobile HEA and QA retain acceptance.
