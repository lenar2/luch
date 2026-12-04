# LUCH native iPhone/iPad — existing product, first source slice

Founder: https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7413583111; existing #4187 iPhone work. Native app source only, not Safari extension, no second service or SDK. Reuses Home PR35 exact 8156a132dbee0674e704f686f13d3ab79abcc460 and the ordinary PWA launch entry. One persistent WKWebsiteDataStore in the app, one WKWebView, Home’s own login/OAuth/CSRF/history; user signs in normally. No transfer of Safari/PWA cookies, pairings, device credentials or owner tokens. Session is shared across the native workspace surfaces according to existing server auth, not across unrelated browser origins or devices by copying tokens.

- Assistants & Core and Activity & results navigate existing Home surfaces. On the exact loaded Home workspace, native section selection clicks the existing visible fixed navigation button rather than just changing a hash that Home only reads at startup. Fallback URL retains only supported language state. Actual available operations are determined by Home/Core, not declared by this app.
- Saved file accepts the existing native job UUID, loads the exact Home verified-artifact GET with its own cookie, requires HTTP200 attachment, uses WKDownload and the system share/save sheet; original Home blob download path is also handled where WebKit supports it. Temporary file removed after export or failure; no automatic task replay.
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
