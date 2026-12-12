# Private pilot composition on the current AWS Home

An isolated source release candidate, not an installer. Use only a verified
source export and a disposable output directory. No production DB/credentials,
environment files, or administrator access are needed.

    python3 compose.py AWS_SOURCE PR38_HOME NEW_TEST_OUTPUT
    python3 verify.py AWS_SOURCE NEW_TEST_OUTPUT
    python3 edge_preview.py ISOLATED_CADDY_SOURCE EDGE_CANDIDATE

The manifest pins 41 active Home source paths read from AWS, matched before and
after retrieval. The unchanged narrow private backend patch and seven explicit
private-pilot files yield 45 paths. Any changed preimage, pre-existing pilot
path, extra output file, or symlink aborts. Verified rejection on changed
server.py before output is published. Only the pinned source is copied.

The edge candidate adds three exact install-page/asset paths to the existing
canonical Home matcher. Existing /home/api/* and same-origin trust behavior are
unchanged. Real AWS Caddy successfully adapted the candidate in memory;
configuration was not written. Do not copy the full edge file to GitHub. Verify
the active digest and keep the feature off under the existing operator until
the recipient, shared issuer consent, and trusted result path are ready.

Local HTTP checks preserved canonical and legacy Google PKCE, a synthetic
existing Home account across restarts, signed-in catalog, and recovery access
behavior. Private routes are off by default and the install list requires
authentication when enabled. The isolated Chromium three-account journey passed
private invite, buyer-only binding, pinned SDK test file read and durable receipt,
v2/rollback/removal, old invite rejection and outsider denial. 25 tests passed
in the existing HTTP, DCR, recipient CLI and lifecycle suites. No real user,
provider consent or production task was run. Existing Core audience remains
unchanged; canonical production issuer acceptance and old-session revocation
after renewed permission still need verification.

## Successor after canonical Google consent / Guest Browser release

This manifest supersedes the earlier snapshot that predated the live guest
and Google consent changes. Four pinned Home files changed. The new edge
preview is pinned to the current guest-enabled Caddy source. Adapted Caddy
JSON for the base and candidate was exactly equal after removing only the
three added install paths from the candidate's existing path matcher.

On the isolated Home witness, stub only the first issuer HTTP transport
because current Home pre-fetches the canonical authorize hop server-side.
Validate the real request callback and PKCE in that fixture, preserve the
installed canonical consent rewrite and check that a foreign issuer Location
fails closed without an OAuth cookie. This is not real Google account
acceptance, issuer consent or an enabled production pilot.

After the R33 / canonical Agent release, the 41 Home program hashes were
still byte-identical. Only Caddy needed a new pin. For the new ingress the
same three-path preview passed Caddy adaptation with an exact data-structure
comparison. R33, Guest Browser, Agent and issuer consent matchers are retained.
Older edge digests are intentionally refused.

## Check the active public release without accounts or a rollout

    python3 public_probe.py --live
    python3 test_public_probe.py COMPOSED_HOME

The public verifier uses anonymous GET only and never follows redirects. It
compares the two install entry URLs, JavaScript, checker and pinned SDK to
this candidate, and requires the exact unauthenticated denial on the private
list. It prints no response bodies, redirect URLs or cookies. A 200 on the
checker alone is not success: older versions serve 200 as well. A passing
public check is not an authenticated install, authoritative Core result, or
revocation receipt. Validate those separately with the existing authorized
operator and test accounts; don't turn the pilot on merely to make the probe
pass.

## 06 Dec: latest deployed Home composition and invitation continuity

The current manifest replaces the earlier snapshot, not the current release.
Eleven of the 41 AWS source hashes changed. The new Studio HTML overlay is
exactly the live branded Studio HTML plus the existing private invitation
section. The remaining incumbent assets are retained byte-for-byte, including
the Home, sign-in and Guest Browser changes. The edge source hash did not
change. The private backend patch, API and default-off flag are unchanged.

A late response for an older invitation may not replace the status, code,
or review screen of a newer invitation opened in the same tab. If an older
install already committed, the list may refresh without replaying the POST
or disturbing the newer review. The Chromium test delays delivery of actual
local HTTP responses, checks both a stale preview failure and a committed
install, and retains the three-account lifecycle and isolated SDK receipt.

The pinned source builds 45 paths. Verification compares 16 incumbent
responses, then checks the existing persisted fixture account, OAuth start
and default-off route gates. The authenticated production task, its durable
Core/Authority result and revocation still require independent acceptance.

## 06 Dec: return from the wrong Home account

A private invite still reveals no app to a different account. The same
recipient tab can now point back to the existing Home sign-in and let the
buyer explicitly recheck after switching accounts; it does not sign out an
account, transfer the invite to the other tab or install anything. An
outdated configuration asks for a new invitation instead of an indefinite
retry. The real Chromium test exercises the existing Home sign-out, a
separate test account sign-in, same-tab preview and zero install POSTs.
This snapshot also preserves the two updated, unmodified live Home scripts.

## Keep a confirmed change visible when the app list is unavailable

The private install page now separates its installation/version confirmation
from the read of the app list. A failed list read does not conceal successful
reconciliation after a lost response. The list shows a separate bilingual
warning and a GET-only refresh, with no automatic resubmission. The browser
fixture uses real Home and injects one failed list response after a committed
install and another after a confirmed version switch. Only the two frontend
overlay hashes changed; existing pilots, Core grants, and ingress are unchanged.

Acknowledgement of a completed change and review of an invitation no longer
wait for the app-list response. After a confirmed change, the old controls
are cleared while the list loads; a stalled list read times out independently
after eight seconds and can be refreshed without another change. No deadline
or retry behavior was added to mutations.
