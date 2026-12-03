# Companion A3 saved artifact

This candidate adds an explicit saved-file download by native Core job UUID to the existing shared Companion panel. The control appears when the current account's BrowserAgent status advertises `artifact_readback`. It uses the existing session and generation fence for every read and forwards only the entered UUID. A returned file is downloaded as a binary browser Blob. Signing out clears the input, invalidates the outstanding read and suppresses late file delivery. [A3 account-scope source](https://github.com/lenar2/luch/commit/84bf2f802c750057c78b9913f993008ee7ea855e)

Verification on Node v24.22.3 passed 26/26, including the three focused cases that fail on the original panel. The existing build produced all seven browser candidates. The Chromium packaged-panel test confirmed actual downloaded binary bytes for A and B, no download from A's delayed response after B signs in, and no bytes on B's request for A's file. Opening the panel still calls only status and history. The browser test uses controlled HTTP responses, and the BrowserAgent route has separate server-side receipt and authorization verification.

A4 extends the same packaged test to the exact 2 MiB fixture from the [staged Core and three-surface readback](https://github.com/lenar2/ai-factory-evidence/commit/b5c71962ae8f694f67d381b2cc3668f17cbce551). Chromium accepts the existing maximum and downloads the full file with SHA-256 `a524a483c70e1065ab549927ea272f7870b444c4b1a05141dac763ae974cd4f0`. The other session still cannot open it or receive a delayed file from A.

```bash
node --test tests/panel-account-readback.test.mjs tests/extension-contract.test.mjs tests/popup-runtime-vm.test.mjs
python3 -B build-chat-variants.py /path/to/temporary-candidates
node tests/chromium-panel-artifact-recovery.cjs \
  /path/to/temporary-candidates/LUCH-Browser-Companion-chrome-v0.8.16-AGENT-CHAT-candidate.zip
```

The Chromium test uses the installed Playwright module and `/usr/bin/chromium`. Tested Chrome candidate ZIP SHA-256 `91469f58ef47524aea177ff0c9a62f82c7abee5f37c65a1a90d6ff8f1ac4aa81`. The existing BrowserAgent `/artifact` release and the signed-in Core bearer remain required to read a real artifact. The input is a native carrier UUID from the existing result. [BrowserAgent integration](https://github.com/lenar2/ai-factory-evidence/commit/2b7bf33b2789fc66483a3daa77a84bf352fc9fd2)
