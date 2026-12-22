# P029 · iPhone and iPad

[22 December 2026 build, native screens and acceptance boundaries](evidence/2026-12-22/README.md)

Open LUCH.xcodeproj and build the LUCH target with its LUCHShare dependency. The app starts in NativeHome. Run `node Tests/continuity.cjs` for the shared journal tests. The earlier milestones below document the original WebKit integration.

# LUCH native iPhone/iPad — existing product, first source slice

Founder: https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7413583111; existing #4187 iPhone work. Native app source only, not Safari extension, no second service or SDK. Reuses Home PR35 exact 8156a132dbee0674e704f686f13d3ab79abcc460 and the ordinary PWA launch entry. One persistent WKWebsiteDataStore in the app, separate retained Home and Companion WKWebViews, Home’s own login/OAuth/CSRF/history; user signs in normally. No transfer of Safari/PWA cookies, pairings, device credentials or owner tokens. Session is shared across the native workspace surfaces according to existing server auth, not across unrelated browser origins or devices by copying tokens.

- Assistants & Core and Activity & results navigate existing Home surfaces. On the exact loaded Home workspace, native section selection clicks the existing visible fixed navigation button rather than just changing a hash that Home only reads at startup. Fallback URL retains only supported language state. Actual available operations are determined by Home/Core, not declared by this app.
- Saved file accepts an existing job UUID, invokes the visible existing Home artifact form only when enabled, and leaves Home's existing account epoch, receipt validation and download state in charge. The existing Home blob download uses WKDownload and the system share/save sheet where supported. Switching to Companion retains the Home document and pending task state. Website check and Permissions use the existing Home sections. No task or download is automatically replayed.
- Companion uses the still working legacy ordinary entry, transparently following the canonical 307 after common release. Protected Public160 stays separate.
- Current native app does not implement a separate cloud browser transport, arbitrary task creation, upload, voice capture or push. Actual cloud browser/provider, task operations and file permissions follow admitted existing Home/Core capabilities. No claim that these unfinished operations are live.
- On 2026-12-04 Zagon probe OP-82491afa239247d1bda1fff29d7120b1: Home200, Home health service=luch-home-r7 ai_connected=false, ordinary legacy200, canonical404, protected /luch/core/iphone/200. Existing COO-B/Core owner must activate common route and assets together, preserve Public160; no competing cutover.
- Local Linux Swift source parsing and 30/30 executable Foundation policy checks completed (initial 25 plus 5 new checks, one initially failed because URL.path normalized away the trailing slash; exact URLComponents.path correction passed). Full Apple SDK typecheck, Xcode build, simulator, native WKDownload, OAuth/session persistence, physical iPhone/iPad and real user file/task/voice verification remain open. No paid CI, no Founder Mac. Bundle identifier is a proposed standalone identifier; existing owner must check signing/registration before distribution.

## Build and test

On existing authorized Apple build host (no new infrastructure):
```sh
cd mobile/ios
xcodebuild -project LUCH.xcodeproj -target LUCH -sdk iphonesimulator -configuration Debug CODE_SIGNING_ALLOWED=NO build
```

On Linux or macOS:
```sh
cd mobile/ios
swiftc Sources/RoutePolicy.swift Tests/main.swift -o /tmp/luch-route-tests
/tmp/luch-route-tests
swiftc -frontend -parse Sources/LUCHApp.swift Sources/RoutePolicy.swift
```

After successful simulator build, use a test account and verify Home sign in, Core OAuth, navigate activity, receive actual owned job result, export exact file bytes to Files, foreign/missing/revoked job fails, network interruption does not re-submit, companion old/new URL, iPad layout. Physical Safari PWA/push and actual native shared-session/device test stay separate. No credentials in the repository.

2026-12-04 follow-up: Home/Studio d210c6d9e74ce3f748033c7d00a910e12f1fdeb5 deployed; OP-b37c9116448d4aaea4f3fe93d4261568 confirmed new Home app.js 19d43b89…, legacy ordinary iPhone HTTP200, canonical slash HTTP404, protected Public160 HTTP200. Persistent P024 cloud profile launch/handover is not yet available (existing #3539 c7411903711); the Companion view is not a cloud session. Native source remains unbuilt on Apple SDK.

## Native task/results follow-up (2026-12-04)

The native Workspace menu now invokes the exact existing Home `Read my devices` and `Check recent Core jobs` controls once per explicit user selection. It opens the visible Assistants section in the retained Home document, requires the existing control to be present, visible and enabled, and leaves submission identity, consent, request handling, busy state, account ownership, saved result and cancellation to Home. An uncertain WebKit result is explicitly unknown; it is not replayed. A separate Companion WKDownload export sheet is wired to the existing Companion session, rather than only Home's download sheet. Actual native share/download runtime still needs iOS verification.

Run the additional generated-script cases with Swift and Node:
```sh
swiftc Sources/RoutePolicy.swift Tests/ActionScripts/main.swift -o /tmp/luch-actions
/tmp/luch-actions | node Tests/core-actions.cjs
```
Exact source revision 7d58b5892f85473a14adb03b0ce6f3f105955e14: 43/43 compiled Foundation tests and complete Swift frontend parse on an existing non-Founder Mac (Apple Swift 5.7.2, CLT only, no simulator SDK); 16/16 generated JavaScript control cases on Zagon, SHA256 ffe7830d59ba14e21760a6510e14392b43293f72867674829e090cb8522231fc, and matched two exact control/handler pairs in Home candidate 152ce541c57150f38738dbe72e2b8fdd3755c0bc. These are isolated source/contract tests, not an iOS binary or production account task. No separate cloud session backend or invented launch URL: persistent P024 profile/launch/handover contract is still unverified in #3539. Common ordinary release is still owned by the existing Core operator; its reconciled SSM 70248379-cc4b-49d1-909d-4f544f5fdeda failed before changes (active lease/job or unhealthy router), #4187 c7416601620. Preserve Public160 and do not replay this activation while the dependency persists.


## Common release and native media/saved-file continuation (2026-12-04)

The ordinary common release is now installed by the existing authorized operator, SSM 652eea42-fdc8-4395-8d81-2b5095ec18b2 Success, #4187 c7417423556, Core 4bee79ddf1c7f8ffe62322c4b954988fbd4f2960f0242a897f47e18e5c3f61ff. Public registration 166 is a separate successful activation #4187 c7417985031; authenticated tool acceptance is not established. Zagon OP-43b238e3cba04372bea443312d32c350 verified legacy 307 to canonical ordinary iPhone route and canonical HTML, JS, service worker, manifest, icon, shortcut all HTTP200; Home HTML/JS/health HTTP200 and actual task/file form controls present. Home health ai_connected=false. This supersedes the earlier blocked deployment observations above.

Native source aad5a45e05aaac4f2d9357e4fdb3f9908a9f89e9 now uses the deployed canonical route directly, retaining legacy callback recognition. The Photos & video menu opens the existing companion page and reveals its real media picker when visible/enabled. The person chooses the file and presses the existing PWA sync button. This is metadata/preview sync only, not original file upload. Existing pairing/auth remain required; no copied credentials, new endpoint, auto-upload or automatic retry. Saved file now reveals the existing Assistants pane and invokes its exact contained artifact form in one explicit action, preserving Home's account/busy/receipt behavior, rather than a separate navigation race. Unknown WebKit callback outcome is reported separately.

Exact five source/test Git blobs matched tested bytes on the non-Founder Mac: 50/50 Foundation cases, Swift frontend parse, generated script compilation (0efe27df-71d3-4571-ab0c-21d640ef828a); Zagon OP-9eb2078d90c54c9da88300ae5fd029a1: 30/30 generated JS cases, JSON SHA256 2d1ad40c2694572ce58eb64298a05c2cbb71431c55bac5d3580e384e1659b669. Four iPhone entries offline; Apple SDK build, native runtime and actual owner-account task/download/sync still unverified. Arbitrary task attachments and voice recording/upload are not present in the deployed PWA/Home controls. P024 persistent same-subject profile launch/handover contract is still unverified in #3539 c7411903711, and no fabricated route or second backend was added. Existing native pairing uses one-time code; email magic link across Safari and native WebKit has not been verified. No new spend or Safari extension changes.


## Direct Home browser and connected AI navigation (2026-12-05)

The existing P024/Home owner installed the direct personal browser in Home (canonical #4104 c7419363111, #3539 c7419364000, deployment source 323af1d8330597f6fa183bb2d26a2a3a7f4255d1). The browser route is now `https://luch.lenarsalimov.ru/home/#browser`; the browser canvas, mobile input and human/AI control UI are present. The production provider currently remains manual-site-only, and real authenticated WAN WebSocket/account attachment has not been verified. This supersedes the older "no Home browser entry" observation, not the remaining hand-over obligation.

Native source e28de2908188480592985592de28bb46ea5dcc67 adds first-level Browser and AI buttons in the existing retained Home WebView; the latter scrolls to the actual account-owned conversation panel. Native section changes use the existing Home navigation, including the collapsed mobile sidebar, retain the document and don't auto-click browser open, transfer control or send a message. The callback no longer drops the result solely because Home updates its URL fragment. Existing account and permission requirements, Core task/results/file controls, and companion remain unchanged. No extra backend or credentials. Existing mobile keyboard can be used for normal text input; dedicated microphone/voice capture/upload is not implemented or verified.

Exact tested source: 57/57 compiled Foundation tests and complete Swift frontend parse on the non-Founder Mac (Apple Swift 5.7.2, CLT only, receipt 4bc14a34-5ae7-49c5-9d37-6b4a0cd6517d), 41/41 generated JavaScript cases (OP-b58c006c570042a4952b8a3d19966cd0). New `Tests/live-home-navigation.cjs` executed OP-ab256fcec1e2411eb79958d51f0f93a2 (3/3 real WebKit scenarios, 390x844 RU, 768x1024 EN, 390x844 signed-out EN). Eight actual deployed assets were downloaded (OP-5e42359f788642fbb0ab879847eb8b1a), then used in the existing disposable P024 image with `--network none`, synthetic state/Core/agent API responses, no writes, one document for browser→AI→browser, and no page errors. Home app.js SHA256 e7c8ed8347ca6e93c17ec66b7d6f1187d05ac9beea394649e5810edc968652a9, direct-browser.js 85455d7facd48392161743430b7b6efe3e4bc9a1acde88b23622a12b0ba0f2ac. Reproduce by generating `actions.json` with the Swift action executable, saving the eight live files (index.html, app.js, app.css, core-settings-panel.js/css, direct-browser.js/css, mark.svg) and this test in one directory and mounting it read-only at /work in the existing P024 browser image with NODE_PATH=/app/node_modules and --network none. Test uses playwright-core, not playwright.

This is exact deployed-asset navigation evidence and source compilation, not a native iOS binary or a physical device test. Actual authenticated cloud WSS, scoped AI hand-over, owner Core task/result/file, arbitrary upload and microphone capture remain open. No common deployment replay or Safari extension change.

## Founder correction: local Xcode first (2026-12-06)

Do not select or run GitHub Actions for LUCH mobile builds. The automatically triggered PR37 workflow was removed. The historical successful simulator run 47550191586 remains build evidence only, not a financial receipt. Use the already-installed authorized Apple Xcode first, specifying its developer directory for this command without changing the machine-wide developer selection:

```sh
cd mobile/ios
DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer bash build-local.sh
```

This produces an unsigned local simulator app; no signing, upload, hosted CI or automatic build. If the local SDK is unavailable, check the existing Apple Developer team's included Xcode Cloud allowance before starting a cloud build; use only the verified included allocation. Compare other lower-cost Mac build providers only if necessary, with no new spending without authorization. Keep simulator and physical device evidence separate. Existing PR37 and product architecture are unchanged.

Local Xcode verification, 2026-12-06: installed Xcode 26.6 (17F113), simulator SDK 26.5, macOS 26.7.1 on the already-running Founder Mac. The default xcode-select path remains CommandLineTools. SDK-listing probes timed out; passing the absolute simulator SDK to the installed xcodebuild succeeded. First dual-architecture compilation was interrupted by the tool's 50-second timeout, not a source error. Reusing the scratch checkout and compiling only the host architecture x86_64 succeeded in 38.6 seconds (terminal receipt 62ba6ee8-6208-4087-be50-bda752b4ca90, BUILD_EXIT=0, Mach-O 64-bit executable x86_64, LOCAL_BINARY_VERIFIED). Exact source c2c56d1bc432e1b52b9fd59ba12d47d83f43755f. The local script now reproduces that successful command without the blocking xcrun probe. No global developer selection change, signing, upload or hosted CI. Local simulator launch and physical device acceptance remain separate; Xcode Cloud quota not verified because App Store Connect is signed out.
