# M27 · Android saved-answer readability and earlier History

Exact base [M26 689ae507](https://github.com/lenar2/luch/commit/689ae50720ad45ec9aac06213556fed1bf3bc126).
The scope follows [Mobile HEA A22](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7519176398)
and the [Supervisor reconciliation](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7519382101).
The [three-stage Factory checkpoint](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7520284348)
records owner reconciliation before each stage. The first read found
M23–M26 at their pinned origin refs and the exact A22 RU raster at
blob `27f73793c7817ec76cd6a1e563cd3c720d97d1f4`. Its EN control is
blob `d23d02ace9e7b415380f8f20507acb4fd75fa04d`.

## 1. Saved answer at large text

The native host rendered the same original 22 from the exact Home HTTP/SQLite
fixture through ordinary History on M26. RU 320×720 at 200% split
«Сохранённый» at character offset 10. The Share and Read aloud action
buttons had 5 and 4 px of width left after their labels, respectively.
The [baseline XML and raster](m27-verification/stage1/before/) show the
intended failure. The [exact published A22 subject](m26-verification/rasters/m26-ru-cold-exact-answer.png)
shows the same defect.

The candidate measures the words in the heading against the actual row
width beside the 48 dp named close control. It uses «Результат» at the
affected width. The full title fits on the tablet. The shared action
layout now reserves 8 dp padding on each side before it pairs buttons.
At 320×720/200% the labels fit in three compact rows with the existing
icons, palette, 48 dp targets and action names. Each measured 42 px
of spare button width including icon space. RU exact copy, local chooser
payload, exact local speech and Stop were exercised. EN phone 100%,
RU tablet 200% and the compact RU/EN action suite passed. The native
cohort passed 4/4 after isolating each new locale scenario in its own
test class. The initial combined-class run hit the test fixture's
session lifecycle, before measuring the second locale.
[Candidate XML and rasters](m27-verification/stage1/after/)

## 2. Earlier answers at the same timestamp

The fixture's `coincident` mode assigns the same creation timestamp to
the two older original terminal records 22 and 26 in SQLite for each
test owner. The Home handlers, authorization and exact result
contract come from the same pinned checkout used by M26. The baseline
refresh spends all 20 exact-read slots on unfinished rows, then shows
the two dated references with identical Open saved answer buttons.
The host reproduces the ambiguity before any older read from that screen.
[Baseline XML, fixture log and raster](m27-verification/stage2/before/)

The candidate groups references only when their creation timestamps
coincide. An explicit Read 2 saved answers control starts the owned
exact reads for the displayed group. The shared per-batch limit and
deadline, post-body account verification, original carrier, receipt
and reply fingerprint checks apply. The verified titles and replies
enter the ordinary in-memory History snapshot. The receipt journal
entries stay byte-for-byte identical during these reads. An incomplete
group shows an unavailable notice while keeping any verified result
selectable. The title for an unread result becomes visible after a later
successful authorized read of that original.

The first candidate run verified these data and ownership assertions.
The post-read raster then exposed a stale list anchor beneath the new
cards. The final scroll request waits for the History snapshot containing
the verified row. The tightened native test measures the two actual
Open saved answer targets inside the viewport after the grouped action.
The final controls were at y174–214 and y402–442. Both distinct titles
were visible and opened the corresponding answer and carrier, with two
explicit exact reads and zero sends. A separate pass within the scenario
confirms that a revoked account cannot show either its previously checked
prefix or the late response.
[Intermediate stale anchor raster](m27-verification/stage2/viewport-before/stale-list-anchor.png) ·
[Final group read XML and rasters](m27-verification/stage2/after/)

## 3. Continuity and owner handoff

The final app tree is `8241281d629307631fb7f107e81d53674d754007`.
The fixture-only blob is `78fd5e6e5a3c7be7ff8a8232ba69f5ade0986501`.
The restored host toolchain ran Kotlin JVM and native Robolectric Activity
and Compose tests. The final result is **32/32** across 23 directed JVM,
8 native fairness-mode regressions and 1 native coincident group/viewport
scenario. The results include EN and RU at the targeted widths and the
tablet controls. Both original old replies and carriers reopen after refresh
and cold Activity replacement with the same 20 newer rows, the original
session, exact managed draft and enabled composer after pending retirement.
The A/B and late revocation checks withhold unauthorized output. Actual
Home-fixture History paths make zero sends or cancels. The legacy action
test seeds its response in the in-memory synthetic fixture.
[JVM and Home logs](m27-verification/stage3/jvm/) ·
[Final native reports](m27-verification/stage3/native/) ·
[Host raster hashes](m27-verification/rasters.sha256)

The source re-composition of M23 with M24–M26 reproduced app tree
`c083d6d5bab8016fda66ba06494bd8da00363cae`. M27 applies cleanly there
to app tree `d9c44a1e409319ed8bdb11545dbad3b96a4eea2f`.
M23–M26 retain their exact origin refs. The existing Home owner
retains discovery of older rows whose IDs are unknown to the device.
This Android change uses the already known receipts and exact reads.
[Existing PR35 dependency](https://github.com/lenar2/luch/pull/35#issuecomment-7518528018)

The source package is for Mobile HEA A22, PR35 and independent QA review.
The current Factory receipt links the exact branch and the two owner
handoffs. The verification scope is host and source.
