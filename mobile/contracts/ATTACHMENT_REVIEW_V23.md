# Mobile V23 — truthful local-file review and return to text

This is the Android-only presentation of the existing M2 selected-byte contract, using
the A15-accepted M22 source. It adds no Home/Core capability, account store, transfer
route, upload, or task operation. iOS PR37 remains separately owned.

- Chat's compact, accessible file-review button shows the actual entry count and
  why text Send is blocked (or the current local preparation/recovery/failure state).
  File names, rows and technical values do not compete for the editor's viewport.
- The native review window has one vertical scroll body for the explanation, every
  local entry, its actual state, local-copy progress, and explicitly opened details.
  The count, conditional scrolling cue and “Back to draft” remain outside that
  scroll body. Long names wrap at the user's actual text scale; no ellipsis or
  reduced text scale. Every individual Remove has the file's name in its accessible
  label and uses the existing per-ID controller action.
- For ready local files the explanation in EN is exactly “Files are saved on this
  device. Sending attachments isn’t available yet. Remove them to send text.”
  In RU it is exactly “Файлы сохранены на устройстве. Отправка вложений пока
  недоступна. Уберите их, чтобы отправить текст.” Failed/unverified file entries
  are not described as saved bytes. READY sizes are actual local snapshot sizes;
  SHA-256 and MIME are in technical details only.
- An active selected-byte copy reports its actual read/expected amount. For unknown
  length it shows actual copied bytes and unknown size, not a computed completion
  percentage. Cancel delegates to the existing bounded M2 copy cancellation, not
  to a remote upload or a destructive batch clear. A failed/interrupted/cancelled
  row keeps its actual M2 state and has no invented byte ref.
- Dismissing the window, Back or an outside dismissal changes no draft, files,
  grants, receipts or copy state. Removing an entry is explicit; while the controller
  is busy the existing removal fence remains. Only after the last actual entry and
  blocking operation/notice are gone does the window return to the still-mounted
  editor. The existing text Send gate, including conversation/account/session and
  unresolved task checks, remains authoritative. Nothing is sent by this transition.
- The review request uses the existing signed-in editor context stamp and media scope.
  A disposed window or earlier opening cannot use a cached action in a new context.
  Existing M20 editor, M21 picker, M22 capture, M2 account-bound snapshots, and six-file /
  20 MiB local bounds are unchanged. The inactive M1 local-only entry presentation
  also remains available without asserting that those entries are verified M2 bytes.

The source-only acceptance fixture uses actual Android SessionActivity/Compose
layout and M2 local controller/store with synthetic selected bytes. It is not a
physical Android device, live OAuth, real camera/picker or remote-attachment
acceptance. No signing, APK packaging, installation, release or production change.
