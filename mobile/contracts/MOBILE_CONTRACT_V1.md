# Luch Mobile — shared client contract, M1

M2 continuation: [selected-media byte staging and recovery](MEDIA_STAGING_V2.md) and [shared media fixture](media-v2-fixture.json). M3 continuation: [native session continuity / existing Google login owner boundary](NATIVE_SESSION_V3.md) and [shared session fixture](session-v3-fixture.json). M4 continuation: [native task list/cancellation/recovery on exact shared Home route](NATIVE_TASKS_V4.md) and [shared task vectors](tasks-v4-fixture.json). The M1 sections below retain their exact historical acceptance scope; later stages do not invent production upload or account endpoints.

Status: **implemented client slice / fixture acceptance**, not a new server API, live release or commercial brand specification. iOS and Android are clients of the one Luch Home, Core, account, permission fabric and server-held artifacts. The phone is also a future explicitly paired device provider; it is not a second backend. The existing iOS owner retains PR37, login/physical-device work and release. Android M1 adds only `mobile/android/` and this shared `mobile/contracts/` folder.

## Reality and scope

- Whole: [Factory #931](https://github.com/lenar2/ai-factory-evidence/issues/931), one product and many permitted providers. [Platform direction #4104](https://github.com/lenar2/ai-factory-evidence/issues/4104) and [NIGHT N1](https://github.com/lenar2/ai-factory-evidence/blob/a13eec5ab02ee9bd4e81159e9ec05fd81bbe722a/P029_LUCH/LUCH_NIGHT_EVERYDAY_MOBILE_20261205.md) set the mobile priority.
- M1 branch parent: `lenar2/luch@dd28b0007c35deea46e4ce43e256b543ec9d4437`. No changes to main, Home, Core, PR35, PR37 or the ordinary and protected Companion routes.
- Exact Home adapter baseline: [PR35 b8f99b1](https://github.com/lenar2/luch/tree/b8f99b1c56fd87a897ca16a929b13b645b6a7350/home). `home/app/server.py` blob `fa2bf624a1b3177a8474fa1c161d752042c90a6f`; `account_core.py` `bcb618f3723dde0374f7526c1a1cdc653ae0944f`; `native_file_result.py` `f8fb7e2d2525acb97904f97c0d5d63870464097c`. Read the current candidate, not an invented mobile API. These are source routes, not evidence that every tool is live.
- [PR37 5bbe1b1](https://github.com/lenar2/luch/tree/5bbe1b14aee550a0d369fbb1f4eab98025d4caf7/mobile/ios) retains a single WebKit Home document, same originating account/session, explicit latest navigation through current sign-in, existing voice bridge, WKDownload/share and ordinary Companion. No automatic task/send replay. [Owner receipt](https://github.com/lenar2/luch/pull/37#issuecomment-7441842201) says actual Apple SDK build, actual native Google completion and physical handover are still open. Keep that implementation; adopt normalized semantics at the owner's appropriate boundary.
- Current Home UI entry `https://luchone.com/home/` can redirect to the legacy Home origin. Current observed API server/CSRF origin is `https://luch.lenarsalimov.ru`. Do not send cookie/CSRF values across the redirect or switch origins behind the owner. Native system auth/session callback on the canonical account is a shared dependency, not solved by exporting browser cookies or minting another account. The Android connected transport is source-tested against exact Home in isolation; executable M1 app is **offline fixture only**.

## One client state, common semantic contract

The following are normalized semantic fields shared by native clients; only the mapping table defines currently existing HTTP operations. Do not treat proposed fields as server endpoints. The server is authoritative for account ownership, admission, status, history and verified artifact identity.

| Entity | Contract |
|---|---|
| Account/session | Authenticated account principal + Core binding generation from the existing authority; local epoch increments on account change, sign-out or loss of Core binding. Native auth owner supplies one session-scoped client. Current Home exposes username/CSRF and connection status, not a stable issuer subject to the client; never derive OAuth subject from the username. M1 stores username hash only to scope an opaque local pending-ID journal. |
| Conversation | Existing selected `deviceId, provider, thread` discovered under the current account; no new agent instance merely by opening the phone. For M1 this is the Home linked-ChatBridge conversation, not arbitrary conversation creation or full provider transcript history. |
| Message/draft | User-edited text, local attachment candidates, explicit Send. Client request `id` allocated and journaled before submission, unique one per intention; no hidden request on picker, sign-in or navigation. The current text route sends exactly `id, deviceId, provider, thread, message`, 2048 UTF-8 bytes for the serialized request, not a Luch product ceiling. |
| Run/result | Home request id (32 hex) is **not** Core native carrier UUID. `admitting → pending → done/unknown` (server can return unknown at admission). Done requires nonblank reply and the server's receipt; show pending/unknown as such. Core native task view separately exposes owned `PENDING/CLAIMED/DONE` aliases and partial/unknown flags; status is not a verified file. |
| History | Existing Home server's bounded recent linked-chat history (20 rows) + existing Core job list; user can open another device and read the same authoritative rows if same successful binding. No independent mobile history database. Do not claim that absence in a bounded list means the send had no effect. |
| Artifact | Existing owned Core job alias, type/filename/byte count, verified result. Actual GET returns exact bytes only after Home validates Core receipt and current authorization. Android local SHA-256 is of those bytes, not a new server proof. OS export/share occurs only by user choice; no automatic upload or external publication. |
| Attachment | Selected URI/source (photo, video, audio, file, share, explicit camera), MIME, name, optional byte count, scope/epoch, local/reading/uploading/ready/failed state. Only after admitted existing common media handling returns an account-owned artifact reference may a task reference it. A native URI is never a Core ID or arbitrary filesystem path. For M1: selected locally, removal/review, no server media upload. |
| Capability | Core released catalogue **and** current binding **and** server's per-resource grant; plus actual OS permission for the chosen device action. Catalogue alone never conveys write or resource permission. Missing capability is exposed as unavailable, not simulated. |

### Actual wire mapping (Home PR35)

All paths have the existing `/home/api/` edge prefix; POST uses existing Home session, Origin and `X-LUCH-CSRF`. M1 session client must already be correctly authenticated and bound; native production auth is not inferred from source.

| Need | Method/path | Body / result |
|---|---|---|
| Verify account | GET `state` | `authenticated, username, csrf`; CSRF memory only. |
| Core availability | GET `core` | `session_ready, catalog.tools[].available, connection.same_account`. A reported mismatch disables the adapter. |
| List devices | POST `core/chats/options` | `{}` → owned online devices. |
| List conversations | POST `core/chats/options` | `{deviceId}` → ready provider/thread pairs; server records allowed route. |
| Admit text | POST `core/chats/send` | exact five-field request. Server reserves Home row before Core call and uses `home:<id>` idempotency key. |
| Read history | GET `core/chats` | server-owned rows. |
| Read status/result | POST `core/chats/result` | `{id}` (Home request id); server binds carrier, provider, thread, message digest and receipt. This is a result check, never submit. |
| List Core tasks | GET `core/native-jobs` | `jobs, partial, sources`; separate capability `job_list`. |
| Read owned file | GET `core/artifacts/<native UUID v4>` | `application/octet-stream` + attachment disposition; current bound verified file route up to 2 MiB. No arbitrary URL or raw filesystem access. |
| Settings/consent | Existing Home permissions surfaces | Current owner maintains login/revoke/account binding and provider grants. M1 reads capabilities; it does not mint grants. |

### Streaming and recovery

The observed Home wire is **snapshot/polling**, not model-token SSE. M1 performs explicit result reads and foreground status polling of already admitted jobs; no simulated typing or message re-submission. On screen/app exit Core owns the task. Reopen with the correct authenticated session, read authoritative history/result, reconcile the same ids. The local journal stores opaque ids only, no tokens, conversation text or provider data. On lost acknowledgement the old body is not replayed; if history has no row, outcome remains uncertain. An explicit fresh intention gets its own id. HTTP submit is one-shot (no redirect, auth follow-up or automatic 503 resend).

For a future **advertised** Core stream, both native clients consume normalized events `{accountEpoch, runId, seq, delta, phase, receipt?}`. A snapshot is `{accountEpoch, runId, cursor, text, phase, receipt?}`. Same-run sequence is increasing; ignore duplicates and foreign epochs, reconcile gaps from an authoritative snapshot, don't append out-of-order text. Terminal proven result never regresses; DONE without a valid receipt is not a result. Clear local stream and artifact state on account change. [Shared fixture](stream-v1-fixture.json) is executable against the Kotlin reducer today; iOS can consume the same data without replacing its source. A transport/cursor is not live until the common Core owner publishes an admitted resumable stream.

## Native OS actions and permissions

| User intention | Android / iOS mechanism | Actual M1 status |
|---|---|---|
| Choose photo/video | AndroidX Photo Picker with system document fallback; iOS PhotosPicker/PHPicker | Compose launcher + granted URI metadata implemented; no bulk-read permission, no upload. |
| Choose file(s) | Android `ACTION_OPEN_DOCUMENT`, iOS document picker | M1 multi-select from OS, selected URI only. |
| Speak | Android system speech recognizer activity for explicit dictation; iOS existing PR37 voice bridge | Android returns editable text if installed; no background capture or claim of real-time voice. Live voice/camera/video is next common media dependency. |
| Share in | Android `ACTION_SEND/MULTIPLE`, iOS share extension or share-sheet entry | Android offers text/content URIs for explicit draft review, no Send. Clear offer on account switch. |
| Save/share out | Android `ACTION_CREATE_DOCUMENT` / Sharesheet with scoped FileProvider read URI; iOS system file/share UI | Android exact bytes via native content resolver; only cache created by app, selected destination and explicit chooser. |
| Camera, maps, services | Explicit camera output URI, platform permission only if directly capturing; reviewed OS intent/App Link to Maps/2GIS or provider-specific authorized API; iOS equivalent supported intents | Roadmap, not unrestricted device/app control. No arbitrary schemes from model output, silent social posting, financial actions or broad Accessibility automation. |
| Notifications/deep links | Android OS notification permission + verified App Link; iOS APNs + Universal Link, existing account service | Roadmap: scoped alert for task/result id, open/reconcile only, never execute a task from a link. No new backend, push sender or entitlement in M1. |

Photo/media permissions are specific to selected items. Do not turn a temporary URI into a permanent grant or copy an entire library. In the later media stage, a user-selected stream can be read under its granted URI with displayed progress/cancel; release local staging on removal/revocation. Provider-specific operations need existing user consent and real API support. Never infer access to every app.

## Competitive product bar (official documentation checked 2026-12-06 Altai)

| Product | Documented capabilities | What Luch should match or improve |
|---|---|---|
| ChatGPT | [Voice](https://help.openai.com/en/articles/20001274-chatgpt-voice): text and supported pictures in voice conversation, eligible Advanced mobile video/screen share (not universal Live feature). [Work](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex) + [cloud browser](https://help.openai.com/en/articles/20001280-using-cloud-browser-in-chatgpt): cloud work from mobile, follow progress, review important actions, tasks can continue after leaving, cloud work syncs across surfaces. Remote desktop coding chats are separate. | One accessible composer, natural switches among text, voice, media and tasks, resumable cloud execution, truthful progress, real artifacts and account scope. Existing Luch provider/device trust fabric is the differentiator to prove, not assume. |
| Claude | [Voice](https://support.claude.com/en/articles/11101966-use-voice-mode) combines speech, text and connected tools in the same conversation. [Files](https://support.claude.com/en/articles/8241126-upload-files-to-claude) describes camera/photos/files mobile input. [Cowork across surfaces](https://support.claude.com/en/articles/15520349-use-claude-cowork-on-web-desktop-and-mobile) documents cloud sessions/files on the same account, and [Dispatch transition](https://support.claude.com/en/articles/13947068-assign-tasks-from-anywhere-in-claude-cowork) says mobile can use a chosen awake connected desktop/folder; legacy Dispatch is being retired. | Do not copy separate dispatcher or second memory. One Luch account, shared Core task and file, permission-aware real actions, explicit handover. |
| Manus | [Chat vs Agent](https://help.manus.im/en/articles/17768086-what-are-the-differences-between-chat-mode-and-agent-mode) distinguishes quick responses from autonomous workflows with deliverables. | A short chat response and long-running task should both be legible from the same mobile workspace, with verifiable result rather than another blank dashboard. |

Platform references: [Android Photo Picker](https://developer.android.com/training/data-storage/shared/photo-picker), [minimize permission requests](https://developer.android.com/privacy-and-security/minimize-permission-requests), [Storage Access Framework](https://developer.android.com/training/data-storage/shared/documents-files), [Android share](https://developer.android.com/training/sharing/send). Use supported native APIs and current common auth exchange; never bypass OS sandbox.

## Product acceptance, next bounded stage

M1 native Android Kotlin/Compose is an independent, user-visible fixture with chat, explicit send, receipt-backed snapshot, task history, exact file, import/export and account isolation. The same gateway is tested over real HTTP against the unmodified PR35 Home server/SQLite with synthetic Core and two synthetic accounts. No production auth, live model, provider or release is claimed. Native system components use platform theme in the fixture; the Founder-approved Luch wordmark/tokens must be adopted by both owners when supplied. No competing L emblem or palette.

Next independent M2: implement the common **selected-media staging and recovery** client adapter on Android against the already existing Core/Telegram media contract when its source is available: native camera/photo/video/document byte intake, selected-URI lifetime and permission loss, user-visible progress/removal, digest/length, resumable reference semantics and explicit send only once shared endpoint is admitted. Exercise permission denial, interruption, cancellation and device/account switch. No second upload store or new server. In parallel (existing owner, not a second writer): canonical system-auth callback with stable account binding; once ready, run the two-account Home↔iOS↔Android same-history/task/result/file acceptance with real authorized accounts. Apple SDK/physical testing remains with PR37 owner; Android physical and final brand/accessibility, tablet and real network timing acceptance remain distinct.
