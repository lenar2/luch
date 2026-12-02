# Developer Studio R1 — private app registration
Base: Home author d072e77e97d5eddd86011f0faebc2921caf3ca77; no write to that branch. Strategy #4104, Founder comment 7351033688. SDK contract #4055 head 7fc4a54f1fdd3a037c4d07aefc3f53ca77936f49: existing Python LuchCore, OAuth+PKCE, scoped files_read, no automatic retry.
R1 delivers real existing Home session, SQLite private registration/configuration, requested scope, private listing preview, no token or new OAuth client. /home/studio/ uses existing same-origin proxy and session cookie. Actual isolated HTTP test on authorized LUCH server, temporary DB, inherited owner_agent module. No browser rendering, live OAuth, SDK execution, independent QA or release claimed. Existing website links stay unchanged until acceptance. Next: attach exact existing isolated #4055 OAuth/Gateway harness, server-side binding from developer metadata to a registered client and owner consent, run SDK discovery/one actual scoped provider read and revoke, real desktop/mobile browser test. No second Core.
Test output:
```
{
  "passed": 23,
  "checks": [
    "anonymous list denied",
    "anonymous write denied",
    "csrf required",
    "wrong origin denied",
    "initial empty",
    "http rejected",
    "fragment rejected",
    "userinfo rejected",
    "unsupported scope",
    "extra grant field",
    "register",
    "private persisted",
    "no execution or grant claimed",
    "B cannot list A",
    "B cannot change A",
    "A configuration persists",
    "logout clears session",
    "metadata survives login",
    "served /studio",
    "served /studio.css",
    "served /studio.js",
    "delete owner cascades",
    "no orphaned app"
  ],
  "mode": "actual HTTP and SQLite, isolated, not browser or Core"
}


TEST_EXIT 0
SOURCE_SHA256 {"home/app/developer_studio.py": "6a1b457389f0e6e123a5e95792d9b6cfb600b3071ea9b44f083ed62760b200e4", "home/frontend/studio.html": "73af6fe023c5d42f384d2a64404ecfd8f1755f09b800c471dc92119eaa899029", "home/frontend/studio.css": "f6eb3d71b1f8b5c8a43a6e914746774063db537955a888e8aa7fef6af9ee3ecd", "home/frontend/studio.js": "0f6d8bfe9bef94bcc4d37e004b3c5878cfbf4e01ea3294bcfaaebb8e9d9fc05a", "home/app/server.py": "f154a72b3265de5f9323d26bc499685804d2b37db5c0c719fddb59e98aa66c77", "home/tests/test_studio_r1.py": "df01e075ebef860620ea16b4ce7ec3b7ff29106258099eed0b0d3d457972cf03", "home/app/owner_agent.py": "80742cf32931869de9ba35d74b8e2b524c70e91f39cb1857cf24426873287378"}

```
