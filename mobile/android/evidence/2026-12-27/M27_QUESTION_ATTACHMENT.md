# Android M27 · One file with an Agent question

2026-12-27. Parent `bed642ff3b34db7254e84cd2f9a615d23df6205d`. HomeAgent.js SHA-256 `284c766e9581e21863844a0963e89bc47bd628af0182a61f822e5d8002e60a41`.

## Source behavior

- “Выбрать фото” opens Android's single-image picker. The client decodes a bounded image, applies orientation, and writes a new Photo.jpg without the original metadata. “Прикрепить файл” uses the system single-document chooser and preserves the original selected bytes. It accepts JPEG, PNG, GIF, WebP, PDF, DOC(X), XLS(X), PPT(X), TXT, MD, CSV, TSV, RTF and ODT. An empty file or one above 20 MiB is rejected.
- The composer shows one removable item, name and size. Its caption is optional. Review shows the signed-in user, file, text, possible credit usage and read-aloud choice. Only explicit confirmation can start an ask. While the file is attached the separate task flow is unavailable.
- The app keeps the selection in RAM and requests no additional permission. No file bytes, base64 or picker URI enter the draft journal. Account checks cover the picker result, review, staging, Agent and restoration. When a question has an ID, only the original ID, owner key, text, filename and existing result state are retained in the per-scope record. The matching label is the trimmed caption followed by a newline if present, then the filename in square brackets.
- To avoid a multi-megabyte WebView expression, native code passes sequential 48 KiB pages as at most 65,536 base64 characters per evaluated statement plus fixed syntax. Only the private Home document accepts pages. Each acknowledgement checks the expected count. The worker consumes the staged object once and produces one existing Agent chat body with attachment.name and attachment.base64. No separate upload or new endpoint.
- An uncertain response reserves the ID. Recovery checks history without the file, another send, or session linking. Losing the renderer invalidates outstanding callbacks and retains a pending ID. A changed owner invalidates the selection. Failed and partial replies explain that a fresh send requires reattaching the original.

## Observed offline evidence

From mobile/android:

```sh
node --check app/src/mobile/assets/HomeAgent.js
node --test agent.cjs continuity.cjs return.cjs
git diff --cached --check
```

All 60 Node tests passed with no skips or failures. Seven new cases exercise the actual Android worker with simulated fetch, including a 20 MiB byte-for-byte comparison across 427 pages and a JSON body below 29 MiB, rejection at 20 MiB plus one byte, mismatched name or title, absent or malformed pages, lost receipt, missing budget, account switch, file-only playback and passive recovery.

Independent review reported 30 simulated attachment scenarios and eight additional session checks. The reviewer rechecked all four changes in the source. Cross-platform verification reported 20 matching Android and iOS fixture cases. Review prompted four corrections covering cancellation while refresh is running, explaining reattachment on partial and unavailable results, preventing passive relinking, and checking the journal owner before restoring text.

## Unverified

Added Robolectric and Kotlin assertions for memory pages, empty and oversized files, filenames, owner changes, durable question identity, voice matching and the removable item. No Android SDK, Gradle or Kotlin compiler was available here. Native compilation, device picker, image conversion, physical WebView memory limits, process interruption, audio and live account behavior still require Android execution. No device, production API, payment, real send, signing or store upload was used.
