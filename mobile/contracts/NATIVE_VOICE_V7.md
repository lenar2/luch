# Luch Mobile — M7 native voice: editable dictation and existing saved answers

Status: Android native source and local synthetic acceptance on the same M6 branch. No new Home/Core operation, voice provider, production grant, task queue, audio artifact, or release. iOS remains under existing PR37 owner; compatible contract, not separate source ownership.

## Actual shared boundary (06 Dec 2026, Altai)

Read-only inspection of installed `/opt/luch-home-aws-r1-20261206/app` on existing AWS LUCH Server:

| Exact installed file/function | SHA-256 |
|---|---|
| server.py | `4f76e91b4b2eac7e7ebdcca88ab07d6d3c3c28b0f5dc92ff07fdce60848a7e6a` |
| account_core.py | `4bd6a4c29ff6b2d49f290044bc412e7a2b5781215a34691d93affe4f725a07f6` |
| chat_history function | `d19399a27890d0dec636029bfbebba320864c43c3ae1ac1b12dbc9f7a45fb202` |
| chat_send function | `0c0722f3daf563d54b3f90b07b0fef7cc4c0daab403e99ed8dd68297bc3b475f` |
| chat_result function | `2e02849b0f8e85c78d088359e2506ec44bbe72f791807b264178f49f768ed8a8` |

Original PR35 `2cd4677fddf3fd82ea483b2fc57dd0d07f5d8e24` retains these exact chat handler semantics. **No admitted server transcription, speech synthesis, audio-upload or voice streaming route.** Canonical current origin remains `https://luchone.com`; exact historical PR35 loopback HTTP/SQLite fixture uses its existing /home/api edge. Native real login remains owner's M3 dependency; authentication in this APK is explicitly synthetic.

- `GET core/chats`: current subject's bounded 20 saved rows, not a local second history.
- `POST core/chats/send`: unchanged explicit Send, existing conversation (device/provider/thread), opaque Home request ID, current CSRF and same Core binding. Actual 2048-byte JSON request body limit; Home's existing idempotency/recovery, not a voice-specific dispatch. No automatic dispatch of dictation.
- `POST core/chats/result {id}`: existing exact owned row, including a terminal row older than the recent page. A stored terminal reply is returned directly from Home; pending/unknown can only consult the existing exact task status, never re-send. M7 admits read-aloud only from a currently visible proven DONE row with an exact Home request ID, Core carrier UUID, receipt SHA-256, reply body, and conversation. Re-read via this endpoint; compare exact ID/carrier/receipt and full reply including its local SHA-256; then recheck current authenticated account/Core binding and result capability after body. Missing, changed, revoked, switched, offline or stale result does not reach the engine. Never starts a new model task. No production result reads performed for M7.

Existing PR37 `7c298f26854a9cfb345f9599657580fe62acf5a1` VoiceBridge / VoiceDelivery already use system iOS speech recognition, explicit language, per-attempt ID, native editable composer insertion and explicit Send, and stop on interruption/navigation; do not overwrite. Android uses its own supported OS activity/TTS adapter. Latest PR35 owner's [R6.4 same-host native gateway candidate](https://github.com/lenar2/luch/pull/35#issuecomment-7447437096) is a separate staged gateway/Authority effort, not a speech route or actual native account admission. Native session/gateway adoption and A37/A38 artifacts remain independent; no voice backend delta requested.

## Client contract: dictation

| Event | Admission and state |
|---|---|
| User taps Dictate | Only current chat composer with verified account/capability. Capture local random ID; exact workspace epoch, verified M3 binding (issuer/subject/Home user/Core generation and session hash), selected conversation, explicit `ru-RU` / `en-US`, composer revision. Pre-existing editor retained. |
| Android | Non-exported private trampoline launches `ACTION_RECOGNIZE_SPEECH`, free-form, explicit language, `EXTRA_PARTIAL_RESULTS=false`, one final candidate, `EXTRA_PREFER_OFFLINE=true`. No app audio/mic permission, data/draft/account/context extra, or audio output URI. Android's installed recognizer owns its permission dialog and audio processing; offline request is **a hint**, not a guarantee or provider policy. |
| Result | The private trampoline tags the returned final candidate with its own local ID, discards alternatives, handles empty/failed/cancel/no-engine, never fabricates transcript. Explicit OS security denial maps denied; an undifferentiated system cancelled result remains cancelled, not a claimed permission cause. Read only once after current same verified session recheck; stale, partial, duplicated, wrong account/session/language/route/edit or old dialog cannot append. Existing typed content remains; one final candidate added as editable text. |
| Edit/Send | The normal editable text field owns recognized and typed content together. No submit on recognition, restore or resume. User explicitly chooses the conversation and taps normal Send; existing body-size and media/uncertainty gates remain. Local recognized text + existing draft bounded 64 KiB UTF-8 for recovery (never silently truncated); wire limit unchanged. |
| Recovery | In the native verified-session flow only, one encrypted app-private unsent voice-managed draft (pre-existing text + actual final and any subsequent edits, or an interrupted-dialog marker), AES-256-GCM / non-exportable AndroidKeyStore separate purpose key, atomic envelope in noBackupFilesDir. Exact binding, explicit locale of recognition; never a transcript/audio log or new queue. Verified same-session restart restores text only, not a selection/relaunch/send; user reselects conversation and reviews. Interrupted dialog restores only pre-existing unsent text, marks interruption, rejects old callback. Wrong/replaced/revoked/logout binding never restores old text; definitive loss purges it. Storage failure leaves the editor and an explicit recovery-unconfirmed status; no plaintext fallback. The prior draft envelope is durably removed **after** committing existing Home request ID and **before** dispatch; a lost Send receipt cannot resurrect/replay the text. |
| Stop | Cancel, navigation, locale/route/editor change, definitive account/session loss invalidate the ID before any later callback; best-effort close the external OS activity. Rotation does not launch a second recognizer. No LUCH microphone, recorder, service, daemon or automatic audio export. |

## Client contract: read aloud

User taps Read aloud on a proven history row or existing saved-result detail. After verified `chat_result` read above, use Android `TextToSpeech` only. Discover the installed TTS service (Android 11+ package visibility query), select installed non-network voice matching explicit language, prefer locale exact then same-language installed fallback. No `setLanguage` download or network voice fallback, no purchased voice service; unavailable engine/language/focus is shown truthfully. Installed provider voice metadata is the OS boundary; not a claim about a real device's engine inventory.

Use actual engine maximum UTF-16 input size; split exact answer preserving every code unit/whitespace and surrogate pairs. Exactly one admitted utterance at a time (QUEUE_FLUSH, matching run + utterance ID, next only on matching done). Start and finish labels follow engine callbacks, error/timeout no fake playback receipt. The open answer can be explicitly read again, never implicitly. No `synthesizeToFile`, audio sharing, export, persistence, execution or new Core status poll. Stop/shutdown and release audio focus on explicit Stop, another read, navigation/detail close, route/language change, loss of account/session, expiry, Activity pause/background/interruption or destruction. Never restore playback on restart.

Android official boundaries: [RecognizerIntent](https://developer.android.com/reference/android/speech/RecognizerIntent) (offline hint may be ignored; final list), [TextToSpeech](https://developer.android.com/reference/android/speech/tts/TextToSpeech) (visibility, max length, speak/stop/shutdown), [Voice](https://developer.android.com/reference/android/speech/tts/Voice) and [Engine features](https://developer.android.com/reference/android/speech/tts/TextToSpeech.Engine) (installed/local vs downloadable/network), [UtteranceProgressListener](https://developer.android.com/reference/android/speech/tts/UtteranceProgressListener).

## Owner adoption / physical checks

No new Home route required. Existing owner must admit real native M3 session first; only use the exact same Home/Core account, result read-CSRF and same-session binding. An existing iOS voice result should follow the same editable/explicit-send/visibility and no-rerun invariants; no shared raw audio, session token, or extra backend. Keep canonical origin and explicit language. Actual installed recognition provider may be missing, denied or online per its own settings; exact acoustic recognition quality, physical permissions dialog, audible installed voice/focus/stop and actual AndroidKeyStore on a device remain **device acceptance**, not JVM fixture assertions.
