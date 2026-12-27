# Android M27 · Companion files in partially available Home summaries

2026-12-27. Parent `e63e84fbff43ab78844a93d645983dea7a6509ed`. The updated HomeContinuity.js has SHA-256 `06db8e774bd4e4585456fb86ccfd05bef8c9ec6be52405e4e567bcfb093ffe95`.

## Observed failure and correction

A fixture with one completed file at a known revision reproduced the original issue. With overall partial set to true, a complete companion source still produced a visible file row, a false files indicator and a missing result with zero download requests. All five new regression tests failed against the exact parent asset (23 of 28 passed).

The updated worker distinguishes a complete companion source from a partial transport router or direct agent relay. An unexplained partial, incomplete companion or missing artifact scope in a modern summary hides file rows and prevents download. A selected modern row needs an original ID, the companion source and a matching revision. The response header X-LUCH-Artifact-Scope must match the Home session. After reading, any change to the owner, source, device, selected version or eligibility withholds the bytes. Legacy compatibility applies only when both the session and listing lack modern ownership markers.

## Checks

From mobile/android on Node 24, using deterministic in-memory responses:

```sh
node --check app/src/mobile/assets/HomeContinuity.js
node --test agent.cjs continuity.cjs return.cjs
git diff --cached --check
```

All 65 Android checks passed, including all 28 continuity tests. The shared cross-platform fixture passed 52 cases on this asset. The independent reviewer also reported 26 matching pairs of refresh and artifact scenarios across Android and iOS. No live account data, service operations, device installation, APK compilation or physical file sharing was involved. This validates the client behavior for the tested responses. A single false files indicator cannot establish which source failed on an actual device.
