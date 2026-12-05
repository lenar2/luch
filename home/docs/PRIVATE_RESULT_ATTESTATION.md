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
