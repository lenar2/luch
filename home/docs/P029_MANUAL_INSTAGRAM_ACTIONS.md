# P029 — fixed manual Instagram business actions

Source-only package, 08 December 2026. Reuses the existing Instagram Login
provider binding and unified Inbox. It is not a new provider account store,
general agent registrar, workflow executor, endpoint, or release installer.

The implementation is `home/app/manual_instagram_business_actions.py`:

| Catalog | Human operation | Actual source behavior |
|---|---|---|
| F172 | Reply in selected Inbox thread | Calls the already adopted `unified_inbox.execute(..., REPLY, ...)` with its exact thread/anchor, connection and durable receipt checks. |
| F180 | First private reply to selected comment | Revalidates one explicitly selected owned post/comment, checks the supported comment window, and uses the official single private-reply mechanism. No follow-up or trigger. |
| F182 | Publish explicitly selected prepared content | Reuses the selected connection's existing content-publish permission and trusted upload receipt; checks container readiness, then performs the final official publish action. No upload service or arbitrary asset URL. |

## Host boundary

These are source handlers for a human-operated UI button. The same-account
authenticated host must supply its real `resolve`, durable `dispatch_once`, and
`verify_manual_action` implementations. The verified human click is bound to the
exact operation, target and content digest; an agent assertion or request flag
is not a substitute. The button confirmation is the operation's human action,
not an additional independent consent flow. No default mock authorizes it.

For F182, the host must also already have an actual uploaded media container and
its immutable account/connection/revision-bound `PreparedContainer` receipt.
Container creation and media hosting are not introduced here. The publish stage
accepts only that trusted receipt, never an arbitrary media URL or caller-supplied
provider container ID. The existing provider binding must already include the
required scope. No OAuth enrollment, new permission grant or account mutation.

The existing authorized release/host owner must connect these fixed handlers to
the human UI, using the existing current authority and receipt store. They must
not be inserted into the general agent tool registry, automated workflows or
cross-service dispatch. The source does not add a generic execution surface.

Provider confirmation is a receipt, not a proof of visible publication, delivery,
or read status. Unknown outcomes are not replayed. The manual source package
does not perform any provider call on import.

Official reference: [Instagram private replies](https://developers.facebook.com/documentation/instagram-platform/private-replies) and
[content publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing).

## Existing Authority adapter

`home/app/manual_instagram_authority_bridge.py` now provides a fixed human-host adapter for these three handlers. It receives the already authenticated principal from the host, calls the existing Authority's authorize/resolve/version/durable dispatch methods, and exposes separate preview/action methods for each exact action. Preview gives the exact digest for the real UI click recorder; it does not record an approval. The existing truthful click-verification callback and (for publication) scoped prepared receipt lookup must be provided by the actual host, not from operation arguments. The fixed adapter is not a route or an agent registrar.

The source also provides `review_deferred_reply_now` for F319: when a human opens one deferred draft, read the current exact thread through the existing HISTORY authority and compare its observed newest message and inbound anchor to the draft, with the standard window. An incomplete or conflicting history is not treated as fresh. It has no send path, timer or scheduling and never authorizes a send.

Repository search in this source session found no existing implementation of the required human-click recorder/verifier or producer of trusted prepared upload receipts in this branch. Those are actual remaining host prerequisites, not simulated successes.

## Status

Source handlers and Authority seam adapter staged; no host route activation, provider call, external message,
publication, OAuth scope change, runtime test, or user acceptance in this turn.
F172 reuses existing actual source. F180 and F182 add the bounded manual stages;
F182 still depends on the existing host's upload/preparation capability and
actual provider permission. None are claimed as live agent tools.
