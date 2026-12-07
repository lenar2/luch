# Private install result: trusted-writer acceptance gate

This package implements only the verifier for the existing future writer.
There is no new HTTP handler, credential, service, queue, grant store or
production result path. No code calls it from a production route yet.

The installed Home native file verifier authenticates result bytes against
a Core job, execution subject and device. It cannot establish that the job
ran with the app's client and grant, on the installed revision, for the
approved file. Those receipts must not be relabelled as private-app work.
Likewise, an install export and a Home session are not an app grant.

1. Existing adapter obtains the install export server-side for the matching
   Home account, and the subject/account mapping plus current app grant from
   the existing authority. It uses `bind_installed_grant` to match the home
   install/revision, registered app/client and existing Resource.
2. Within the real admission fence, the producer pins that tuple plus the
   grant ID, generation, device, normalized path and exact supported
   operation. The final authenticated result must carry those same immutable
   fields, marked `luch.studio.private-file-binding.v1`, with exactly one
   native job ID. An app or browser must never be allowed to submit this proof.
3. Before persisting, the trusted writer uses `verify_for_fenced_write`
   while holding the same existing Authority fence that orders the final
   write against revoke, expiry, logout and install replacement. Reread
   the exact active scope inside that fence; None means no write. A snapshot
   taken outside the fence followed by a Home write is not safe. If live
   Authority and Home cannot share safe write ordering, leave the feature
   off and implement the existing authoritative receipt without a dual
   writer. Do not copy test synchronization into production.
4. Save only bounded metadata, keyed by the existing immutable job ID, in
   the existing trusted result custody. A duplicate exact receipt is a
   readback; a conflicting one is denied. Current result custody remains
   isolated until the existing owner wires the real producer and gate.

State bound explicitly includes install ID, not merely configuration revision:
a rollback can restore the same version under a new install. A regrant can
enable the same operation/resource with a new generation; it cannot legitimize
the previous job. The existing stable result bytes verifier is reused.
Result derivation preserves exact resource path equality and never returns
file bytes, pathname, subject, bearer or grant ID to the receipt display.

Validated with the actual AWS Home source's native receipt verifier and the
existing disposable Home SQLite HTTP install/account suite; the typed grant
and Core authority ordering are fixtures. Real consent, provider execution,
the writer, fencing across real stores and live revocation are not proven.

    cd home
    PYTHONPATH=app python tests/test_studio_private_attestation.py
    PYTHONPATH=app python tests/test_studio_private_attestation_home.py

## Deriving scope from the existing Authority

`scope_from_authority` uses Core's existing `authorize_native` and the
immutable original grant operation recorded in `native_grant_origins`.
It matches the server-resolved Home recipient to the verified issuer subject
and the server-generated install handoff to the verified client. Reinvoke
inside the existing final fence with the admitted generation. The function
does not create tables, mint grants, verify a JWT, expose a route, or enforce
locks across databases. The caller must pass the server-owned handoff and
verified identity and prevent a concurrent install replacement from winning
between its final lookup and commit. Do not enable the producer if the
existing writer cannot provide that ordering or distinguish its version.
An issuer/storage failure is not an authoritative revocation; it is an
unconfirmed outcome and the writer must not persist a success.

The source-only integration test imports the pinned PR35 Authority module
and exercises its original SQLite grant/issuer checks together with the
private app receipt verifier. It uses synthetic issuer records and bytes,
not a real account or consent.

    PYTHONPATH="<PR38>/home/app:<PR35>/home/app" python3 -m unittest discover \
        -s "<PR38>/home/tests" -p test_studio_private_authority_scope.py -v

PR35 fixture inputs are the unchanged files from
`89311119b179cd9971516970d9ac27c050259bfd`: `platform_authority_binding.py`
SHA-256 `d60b82ec2884a3f97e802037de4105a40207aa0aaf1ad022e710b9a39de21f37`;
`platform_issuer_session.py` SHA-256
`c5a4e15990603f34f32580a02bf4550897429ddc25fab6a4367308e50222df96`.

## Completion inside the existing native result writer

`complete_trusted_native_read` finishes the producer/consumer seam in one
synchronous call. The native writer loads the immutable admission scope
from the exact job, resolves the current server-owned install and freshly
verifies the job's claims under the existing transaction. The completion
helper refuses already-tagged replies, constructs the binding from the
stored scope, verifies the existing native job byte receipt, and calls the
existing saver with bounded metadata only. It never calls a public API,
starts or commits a transaction, adds a ledger, or returns file contents.
Keep the hook disabled unless the actual writer guarantees that install
replacement and revoke order against its commit. If the Home source of
truth and Core cannot provide a common fence, do not infer one from this
test or call the saver over HTTP.

The test-only harness attaches the disposable Home SQLite file to an
isolated Authority fixture on the same connection. It exercises normal
transaction ordering in the fixture, not cross-database crash consistency
or any guarantee about live stores. It runs actual Home installation and
history HTTP routes. Issuer and native provider responses are controlled
fixtures.

    PYTHONPATH="<PR38>/home/app:<PR35>/home/app" python3 -m unittest discover \
        -s "<PR38>/home/tests" -p test_studio_private_native_completion.py -v

## Project the authorized result in existing Home history

The existing Home result table now accepts the bounded receipt via
`record_fenced_native`, called only as the destination of
`complete_trusted_native_read` by the current trusted writer. It rereads
the active install for the internally mapped recipient, retains an internal
binding digest, and keeps an exact repeated UUID idempotent. A different
binding or payload for that UUID is rejected, not overwritten. The caller
owns rollback, commit, and the same fence as revoke and replacement.

Home shows a saved native receipt distinctly from a staging result and
does not display binding metadata, path, file bytes, or claim that access
is still granted. The untrusted browser has no write route. No new store,
migration, service, or release flag is required. The function is inert
until the existing writer is integrated. The disposable attached-SQLite
test proves the contract within one local fixture transaction, not live
cross-store ordering, SQLite cross-file crash atomicity, or a real grant.
