# Android M27 · Office results in Files · #4247

Parent `c8600e1723f5cc601ffb628f91e96ab67fdfe35b`. Updated HomeContinuity.js SHA-256 `15cc2c62bd4356650a892578a233fa9a2fcb00abaf1cab8d36d7a332171a2e67`.

## Behavior implemented

The Files list now projects completed Office results from the complete companion source on core:office. The existing Home artifact GET is used only for the selected ID. Ten existing Home operations map to DOCX, XLSX, PPTX, PDF or ZIP. A row without a name uses its uppercase format as a label. The legacy listing still accepts only files_read results.

A matching account scope and selected revision are required. Office selections bind the operation and original revision together locally. A substitution after listing blocks the GET even if the version string is unchanged. This selection value is never sent to Home. The worker checks the returned name and expected extension before reading the response body. Empty Office results, payloads over the existing 2 MiB limit, changes of scope, source, device, operation or revision during the transfer never reach the native share path. The app does not create, edit or convert documents in this flow.

## Reproduction and evidence

From mobile/android on Node 24 with synthetic data only:

```sh
node --check app/src/mobile/assets/HomeContinuity.js
node --test agent.cjs continuity.cjs return.cjs
git diff --cached --check
```

All 70 Android tests passed, including 33 continuity cases. The extended continuity suite passed 29 out of 33 on the parent source. That version ignored valid Office rows and never reached the download checks. Separate shared fixtures passed 54 Office cases and 52 source and ownership cases on this asset. The 33 continuity cases also passed on the corresponding iOS worker source.

This verifies the packaged worker source against fixture responses. No production document was accessed. The existing Android MIME inspection and sharing code was inspected, with no change to native code or permissions. APK compilation, actual device downloads, document rendering and the Android share chooser were outside this source check.
