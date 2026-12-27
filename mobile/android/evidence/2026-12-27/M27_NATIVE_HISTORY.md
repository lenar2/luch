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

All 47 tests passed locally, including 7 added cases. Independent review repeated the 47 tests. The harness executes the packaged JS against simulated responses. It checks passive Agent reads without chat, task submission or relinking. It covers mixed subjects, a Home account change, duplicate IDs, revision_id conflicts, tombstones, placeholders, partial answers and a 52-answer page. No production session or paid service was used.

| Executed asset | Git blob |
| --- | --- |
| HomeAgent.js | `391ea24755159b5de779ca0f3e87ff5ef004a3a0` |
| HomeContinuity.js | `cdba6b1867de0389c46f7fd7b7e5531f0e9c7d3d` |

## Native checks still required

The local workspace lacks Android SDK, Gradle and Kotlin. Compose tests were extended for filters, search, result accessibility at 320 dp and 200% font scale, and return to draft. Run `gradle :app:testMobileUnitTest --tests com.luch.mobile.MobileHomeTest :app:assembleMobile` with the existing Android SDK 35 and Gradle 8.9 environment. No APK, device render, real sign-in, voice or end-to-end account sync was verified in this iteration.
