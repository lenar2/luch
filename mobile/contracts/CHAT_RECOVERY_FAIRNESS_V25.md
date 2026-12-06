# M25 retained chat readback fairness (Android source candidate)

The existing M24 opaque, account-bound request/carrier journal remains the
authority for retained request identities. M25 changes only the scheduling of
the existing exact `chat_result` reads after a successful recent History read.
Neither Home nor Core has a new endpoint, action, background queue or login.

## Automatic recovery

* Preserve the same maximum 20 exact request reads per refresh and the same
  aggregate 85-second timeout (including account verification).
* Record one opaque **last attempted ID** per verified journal scope in the
  existing private preferences. Select the lexicographic successor among the
  currently missing IDs, wrap at the end, and visit at most twenty distinct IDs.
  The cursor is an attempt position, not admission, completion, consent or a
  result receipt. It persists across a cold reopen, including when the last
  attempted response timed out or its ID was subsequently proved/retired.
* Record the attempt position before the existing exact read. If that optional
  cursor write fails, rotate in the current Workspace with a local hint; never
  remove, acknowledge or rewrite any request/carrier because of cursor failure.
  Cold durability of this scheduling hint requires its ordinary successful
  preferences write.
* Confirm each valid returned row with the existing post-body account/scope and
  capability check before proceeding to another possibly slow read. If a later
  read consumes the aggregate budget, keep the already independently verified
  prefix. A changed epoch, definitive access loss or failed account check
  still withholds the batch; no old scope output or busy-state replacement.
* ADMITTING/UNKNOWN without a carrier remain unconfirmed. PENDING retains the
  exact admitted carrier. Only the existing matching proven terminal rule can
  retire a marker. A successful empty recent window is distinct from a failed
  list read: unavailable whole history triggers no recovery attempts or cursor
  progress. No unresolved ID is ever evicted by sorting, wrapping or timing out.

## Individual control

M24's existing History recovery row remains unchanged for every absent retained
ID, including those outside the current twenty attempts. Details exposes the
opaque identity; Check saved status reads that exact ID. It does not advance the
automatic cursor, generate another request, replay an original message or
perform reauthentication. The phone and tablet native witnesses exercise a
26-ID journal, real scroll/Details/check actions and the actual same saved reply.

The Home handler's existing per-IP/per-path rate window still applies. Source
tests distinguish genuinely rapid local 429 responses from eligible refreshes
spaced across the unchanged limiter's window. M25 does not bypass, alter or
promise immediate service during that server-side window.

M24 and independently scoped M23 remain separate immutable refs. This is a
host-tested Android source candidate, not an installed APK, upgrade, production
task/authentication acceptance or iOS change.
