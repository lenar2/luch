# Android M27 · Voice questions and playback on Home

Date 2026-12-27. Baseline `5d4fb7034a5afaeabe9eca4209d8f3e1d9dbc13c` on `p029/mobile-android-m27-source-candidate-20261208`.

## User flow implemented in source

- “Вопрос вслух” / “Ask aloud” uses the existing Android recognition activity. Android may display its own recognizer. The editable transcript returns to the native Home composer. The separate microphone still provides plain dictation.
- The user reviews the exact draft, the possible credit cost and the read-aloud choice. Only explicit confirmation starts the existing Agent ask. Recognition and playback cannot initiate another ask, task, purchase, or account linking.
- A completed Agent answer can play on the same screen when requested for that turn. Manual playback on Home or in a detail card reads the original answer again and checks the signed-in user, scope, Agent subject, original ID, question, revision and displayed text digest. Partial and unavailable answers stay silent. Removed results cannot be played.
- Stop interrupts verification, voice preparation or speech. Menu, navigation, new dictation, leaving the foreground and audio focus loss interrupt playback. Audio comes from the existing installed local Android speech engine. If it is unavailable the answer remains readable. No changes to permissions, server, payments or the separate LUCH Live service.

## Observed checks

From `mobile/android` using Node 24, with local fixtures only:

```sh
node --check app/src/mobile/assets/HomeAgent.js
node --test agent.cjs continuity.cjs return.cjs
git diff --cached --check
```

All 53 Node tests passed with no skips or failures. Five added tests cover manual playback verification and reject mismatched or unavailable results. Independent source review found the profile/menu interruption and the former single-purpose primary button test. Both were corrected. The reviewer also exercised the current HomeAgent.js with 15 in-memory playback cases including changed identity, duplicates, deletion, stale IDs, versions, text and incomplete responses. No chat, account-link or checkout requests were made by the playback path.

## Remaining verification

Added Kotlin and Compose coverage in `MobileHomeTest` for opt-in, exact answer matching, interruption, stale callbacks, dictation and playback controls, including narrow-screen and enlarged-text cases. The Linux workspace lacked Android SDK, Gradle and Kotlin tooling. These native tests and APK compilation have not run here. On the existing configured Android checkout the target is:

```sh
gradle --offline --no-daemon -Pkotlin.compiler.execution.strategy=in-process :app:testMobileUnitTest --tests com.luch.mobile.MobileHomeTest :app:assembleMobile
```

Device acceptance still needs an installed local voice, audio focus interruption, a full confirmed question and playback of its authenticated answer. This change contains no evidence of real audio, device installation, server Live audio or live account activity. There were no real submissions or charges.
