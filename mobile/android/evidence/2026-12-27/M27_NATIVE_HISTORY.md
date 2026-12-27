# M27 · Android native history · 27 December 2026

This change builds on Android source `fe8b6803ea670aea4058ee748dc0267f02c9ebf0`. The user can filter loaded tasks and replies, find words across a title and an answer in either order, read a result and return to the same list position. The Agent action adds the original question to an editable draft. It does not claim server-side thread continuation. Dictation fills that draft. A separate confirmation sends the question.

## Reproduction

Run these commands from `mobile/android` with Node.js 24.24.0.

```sh
node --check app/src/mobile/assets/HomeAgent.js
node --check app/src/mobile/assets/HomeContinuity.js
node --test agent.cjs continuity.cjs return.cjs
git diff --check
```

All 48 tests passed locally, including 8 added cases. Independent review repeated all 48 tests. The final regression case checks that only explicit, verified browser tombstones retire closed cards. Missing items on a partial page do not imply deletion. The harness executes the packaged JS against simulated responses. It checks passive Agent reads without chat, task submission or relinking. It covers mixed subjects, a Home account change, duplicate IDs, revision_id conflicts, tombstones, placeholders, partial answers and a 52-answer page. No production session or paid service was used.

| Executed asset | Git blob |
| --- | --- |
| HomeAgent.js | `60f4b2f8fedfb4270bae9880a031a66210f29eb3` |
| HomeContinuity.js | `935c2006162f8447de834d85fa945fe9bc40dc7a` |

## Native checks still required

The local workspace lacks Android SDK, Gradle and Kotlin. Compose tests were extended for filters, search, result accessibility at 320 dp and 200% font scale, and return to draft. Run `gradle :app:testMobileUnitTest --tests com.luch.mobile.MobileHomeTest :app:assembleMobile` with the existing Android SDK 35 and Gradle 8.9 environment. No APK, device render, real sign-in, voice or end-to-end account sync was verified in this iteration.

## Android composer and history follow-up

The primary action now asks LUCH after typing or opens dictation with an empty draft. A disabled task gate cannot block either action. The plus menu opens task review. The pending-answer check, delivery check and same-ID retry are separate actions. The task review guard rejects a pending question with only surrounding whitespace changed. History groups use the device timezone and prioritize requests for input. The compact card excludes explicit removals.

The final source review checked the two confirmation paths, the single pending-answer action and the full-width action layout above 130% font scale. Updated Robolectric assertions cover the 320 dp / 200% layout, button separation and the distinction between restoring a completed answer and checking a pending one. The 48 JS tests still pass. They do not execute Compose. The native verification boundary above remains in effect.
