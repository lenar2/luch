# Android M27 · Waiting for an Agent answer

28 December 2026. Parent bf33e58531e2e0655f3b6a43accca1b52680de5b. Existing mobile application and Agent routes.

## Reproduction

An offline test of the parent worker returned PROCESSING on the first history request, then a completed answer for the same ID on the next read. The first call stopped at PENDING. It made no result-ready request. The completed answer required tapping Check answer. The Activity returned to a saved unfinished question after backgrounding without checking for an answer.

## Changes

- If the first history response has no row or has an exact PROCESSING match, wait once through result-ready for that ID. Ignore notification content. Recheck the Home user, then read the original history by ID. A timeout or a missing notification endpoint still allows the history check. Immediate and partial answers, manual playback and list browsing do not wait.
- Accept an answer only after checking account, scope, Agent subject, channel, ID and question including the selected filename. Preserve revision and stop speech on interruption. A preflight budget refusal leaves the draft intact. Already admitted answers can be read when remaining credits show zero.
- An uncertain ask can trigger one read without another chat, file upload, permission, purchase or account-link attempt. A read cannot recurse. If the result is still unresolved, keep the ID for Check answer. Foreground restoration uses a fresh Home feed and checks an unfinished question silently.
- A budget change after preflight releases the draft only if this chat explicitly reports beta_budget and admitted=false. An ambiguous admission or history error keeps the original ID. A 401 or 403 during the wait, including an empty or HTML response, stops automatic recovery.
- Existing dictation and spoken-question controls stay separate. No additional permission or provider.

## Checks

Executed from mobile/android against in-memory server responses only.

    node --check app/src/mobile/assets/HomeAgent.js
    node --test agent.cjs continuity.cjs return.cjs
    git diff --cached --check

78 tests passed. Seven of the new test groups failed when run against the parent worker. Cases include empty and processing history, late text and attachment answers, a stale hint, notification expiry, changed account, changed question, revoked result, empty credit counter during recovery, denial after preflight and no duplicate chat.

Independent review covered 66 waiting scenarios and 9 budget scenarios. All eight empty or HTML denial cases were rechecked after fixing HTTP status handling. The final HomeAgent.js SHA-256 is 54e6d9732af29a091337767437c3221c2dea133b27cfaae5df4ffb5769c9d2c1.

If history stays empty indefinitely, Check answer still retains the original pending turn and blocks another submission. It does not assume a lost request is safe to repeat. The Android journal and one-read policy have additional Kotlin test cases in MobileHomeTest.

This workspace has a Java runtime but no Android SDK, Gradle, Kotlin compiler or javac. APK compilation, Robolectric, WebView, audio focus, speech recognition and audible output still need native execution. No live inference, real upload, billing, CI or store publication was performed.
