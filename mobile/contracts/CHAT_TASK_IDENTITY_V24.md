# M24 — native chat/task identity and explicit saved result read (source candidate)

This is an independent Android source candidate based directly on independently
accepted M22 (`0614809faf711ebd2ba6451233041ddc2ffbafda`). M23 remains a
separate attachment-layout candidate; neither its source/ref nor M18/M20/M21/M22
is rewritten. No APK, signer, deployment, iOS change or new backend is involved.

## Already existing Home contract

* `GET /home/api/core/chats`: current verified Home user + Core subject, excluding
  revoked rows, **latest 20 across all states**; the list is not proof of absence.
* `POST /home/api/core/chats/result` with exactly `{"id":"<Home request id>"}`:
  the owned exact request independent of recent-list retention. An admitting or
  no-carrier row and a terminal row are returned from the existing SQLite record.
  A pending/unknown row with its existing carrier may use only the admitted
  `chat_bridge_result` status read. The Home request ID and Core carrier UUID
  are distinct and never replaced. A terminal chat result requires the existing
  execution proof, matching request/carrier and receipt.
* `GET /home/api/core/native-jobs`: existing bounded/partial task status snapshot
  and existing M4 journal. No new polling daemon, task cancellation or replay.

The Android adapter's `recoverChat(id)` is a local method for the existing
`chat_result` route, not a new server route. Workspace permits exact recovery
only for an already journaled request in the current verified account/binding.
No send, cancel, model call, new task ID, or local transcript is created by
recovery.

## Durable identity and truthful status

The existing private account-scoped opaque-request journal (`opaque-pending-ids`)
retains its legacy request-ID set. A second field **in the same preferences file**
atomically associates a confirmed request ID with its existing carrier UUID.
There is no prompt, reply, credential, provider token or result bytes in either
field. The native scope is the existing issuer/subject/Home user/binding generation;
account/session replacement invalidates pending UI callbacks. Older still-present
ID sets are readable without migration or fabricated receipts.

| What the actual server proves | Native behavior |
|---|---|
| Local submit marker; no row, admitting, or unknown without carrier | Keep the original marker unresolved. No automatic replay. Existing explicit new-message escape remains an intentional local abandonment, not a retry or server cancel. |
| Pending/unknown with matching carrier | Retain original request and carrier durably. Admission is known, outcome is not. Independent new text is not blocked solely by an admitted task. |
| Matching proven terminal reply | Merge that exact saved reply; retire the in-flight marker only after proof. Home remains the history/result authority. |
| Tracked ID outside a successful recent list, read timeout/404/conflict | Preserve all original opaque IDs. Show an honest unavailable recovery row for missing requests; Details contains the ID, and Check saved status reads that same request. Never make a fake history/result row. |
| Whole history unavailable | Existing cached-history/unavailable behavior. No automatic exact-read batch or fresh observation from an offline snapshot. |

After a successful recent-list read, missing tracked IDs can be recovered using
the exact existing endpoint. The automatic batch uses the existing 20-row window
and single-call 85-second Home wire budget, not twenty sequential full timeouts.
No ID is evicted by either bound; every missing ID remains individually checkable.
Recovered rows are verified against the durable carrier and, when available, the
previous row's route/message. A same-account post-body check precedes committing
recovered rows. Generic failures preserve uncertainty; access loss hides the
verified workspace. Ordinary draft, selection, media and voice state are unchanged.

## Actual selected result

The History list's Compose scope is disposed when the selected result becomes a
detail screen. It must not also own the existing asynchronous task/result read.
M24 routes an explicit exact history selection to the existing SessionViewModel.
Its verified binding, rendered M20 context anchor, live page/locale, exact current
terminal observation (or remembered owned-file UUID), and singleflight state are
checked at action time and launch. The list-to-detail transition no longer
cancels its own read; the owner is the retained ViewModel rather than the
transient list composition. Closing/navigating away cancels only that local read
coroutine; this does not cancel the underlying task. Logout/binding replacement
and Workspace's existing epoch + selected result identity prevent an old response
or finally block from clearing another account's busy state or opening its detail.
Existing same-ID explicit retry remains available for an actual read timeout.

## Existing owner boundary

The deployed Home chat history above is distinct from the existing broader
`recovery_tasks.py` / `/api/core/tasks/history` and agent history surfaces, which
retain all unfinished states and only limit the terminal tail by scope/surface.
M24 does not repurpose that interface or infer any shared task-to-chat identity.
Home/PR35 should reconcile the existing cross-surface task identity/admission and
unfinished retention; Android can recover only IDs it has actually observed or
durably journaled. It cannot rediscover an unknown old task ID omitted by Home,
or recover IDs already erased by earlier candidates.

Native production authentication, actual task access on a physical Android
device, independent HEA acceptance and the frozen M17 signing dependency remain
separate. M24 is a host-tested source candidate, not an installed upgrade/release.
