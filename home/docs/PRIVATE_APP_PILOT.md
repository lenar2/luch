# Private install pilot: Studio → independent Home account
Base: existing Developer Platform PR35; the isolated fresh-owner fixture is carried forward from d22c0a2e6b5d584060c858d929f8a665a8d6130d. This change uses the same Home HTTP server, login/CSRF, SQLite, saved draft and existing issuer registration. It is not a second catalog, issuer, Core, deployment or task queue.

## Turn on in isolated alpha/beta only
Default disabled. On the existing authorized isolated Home set `LUCH_STUDIO_PRIVATE_PILOT=1`. Serve through its ordinary HTTPS ingress and protect real Core/Gateway separately. Do not copy fixture credentials or source into production. Changing this flag alone cannot authorize an app or a resource.

1. Customer signs in to the independent existing Home account and opens `/home/install?lang=ru`; **Получить мой код**. They voluntarily give the one-use code to the developer. It identifies exactly the authenticated recipient; it neither creates an account nor authorizes a file.
2. Developer signs in separately; Studio → app with a current OAuth client → **Создать частную ссылку**. Send it only to the consenting test customer. Its token is in the fragment (cleared in the install UI), and only a hash is stored server-side. Both values expire in one hour.
3. Customer verifies the author, description and requested scope, then explicitly installs. Reload: the private list shows **Installed**. The Home row separates installation, resource consent and the result of the last verified run; that result is not proof of present access. A different signed-in account must see neither the preview nor the app. A lost install response is safe to reconcile by the private list and cannot create another row for the same invite.
4. Remove it from the list; the old invite cannot reinstall. This is a Home metadata removal, **not OAuth grant revocation**. Private installation deliberately neither runs the app nor grants files, even if the developer is connected to Core.

## Reproduce from Home checkout
```sh
python3 home/tests/test_studio_private_install.py
python3 home/tests/test_studio_r1.py
node home/tests/test_studio_r11_ui.cjs
CHROMIUM_PATH=/path/to/chromium python3 home/tests/test_studio_private_install_browser.py
```
New HTTP/browser fixtures use real Home + disposable SQLite, seed an issuer registration solely as a precondition. Do not combine that proof with [the pinned existing isolated DCR → OAuth/PKCE → SDK/Core proof](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7414025706) and call it a live full path.

## Still open
Connect this exact private install/version identity to the existing per-app Gateway/Authority grant, through the real issuer/consent. Ordinary Home account access must not stand in for app consent. Then run the Release Notes SDK reference app, prove a useful result and durable receipt in Home, check same-account file scope and in-flight/past result after revoke, publish v2 and roll back without rerunning or overwriting saved work. Keep customer alpha consent and independent acceptance separate; no Claude tests have been run in this slice.

## Recipient-bound OAuth setup handoff
An installed, still-active recipient can download `luch-install-handoff.json` from Home. It contains only the public configs for the exact saved app revision and issuer client linked to that installation. A changed registered client or a changed SDK/OAuth configuration blocks retrieval; so does a removed installation or a different account. A compatible edit such as draft description does not disrupt a pinned active installation or switch its revision. Legacy installations without a pin still require the original exact draft. It is not consent, a credential, runtime authorization or an execution receipt.

The recipient can now start the SDK check with just this single public setup file and the pinned SDK (`python3 studio-sdk-check.py --install-handoff luch-install-handoff.json --sdk-file luch_core_sdk.py`). There is no need to obtain two duplicate config files from the developer. If they are supplied, they must match the Home download exactly. Strict issuer, SDK and OAuth parameters are validated before consent; the actual OAuth exchange and Core grant checks still run separately. No local comparison attests account identity, an authorized file read or a receipt. The browser test checks the actual private Home download.

## One composed isolated rehearsal
On a test host with the existing pinned R15.6 images and fixture directory, run:
```sh
python3 home/tests/platform_dcr_stage.py /path/to/pinned-r15-6-stage /path/to/pinned/luch_core_sdk.py --private-install
```
The sequence creates separate Home developer and recipient accounts, uses actual Home registration against the staging issuer's dynamic client registration, installs from the recipient account, then uses that exact exported config for the fresh fixture resource owner’s consent, SDK result and revoke. The fixture test operator drives both of the customer roles; it does not assert production identity linking between the Home session and the issuer subject. It also does not provision a live app or grant. No public ports, production tokens or user files belong in this runner.

### Readback in the existing Home private list
The opt-in composed rehearsal keeps its disposable Home SQLite across the two
isolated stages. The trusted in-process Core runner keeps one bounded result
summary (byte count and SHA-256, no file body, token, or path) for the exact
recipient install and configuration. It is read back through the normal Home
session after a new login. A retry of that receipt cannot change it; only the
recipient can see it. There is deliberately no public result-upload route.
Home labels it as a test result, not present access. Production writing needs
the real app-granted Core adapter and a verified Home-to-issuer subject
binding. The fixture still calls the issuer for revoke; removal from Home is
not revocation, and no live grant-management control is implied.

### Recipient controls sign-in authorization at the issuer
```sh
python3 home/deploy/issuer-permissions/assemble.py consent.before.js consent.candidate.js
CHROMIUM_PATH=/path/to/chromium python3 home/deploy/issuer-permissions/test_browser.py consent.html consent.before.js
```
The generator accepts only the pinned shared Google-first consent asset and writes a new file.
Set `LUCH_STUDIO_ISSUER_PERMISSIONS=1` in the existing Home configuration **only after**
the current auth release owner has installed and verified the companion consent asset
using the existing release plumbing, preserved Google sign-in and verified the exact
OAuth return path and provider configuration. Both pilot flags default off.
The Home link binds the installed issuer client ID, not a mutable draft. It remains
visible after removal because removal isn't revocation. No account session or token
is passed from Home. At the issuer screen the owner reuses the normal first-party
sign-in, sees their account and target application, and confirms only that grant.
The screen does one DELETE with the exact captured first-party token and checks the
grant list readback; it does not automatically retry on ambiguous loss. It never
reports that Core access ended on the basis of OAuth API success alone.
The Chrome suite uses a disposable provider HTTP fixture. Before enabling for a
pilot customer, verify production same-bearer denial at the actual scoped Core,
another grant unaffected, and an in-flight authorized operation reconciled after revoke.

### Private version switch and rollback

For a compatible revision of the same app, the developer saves the new draft and sends a fresh private invitation. The signed-in recipient compares the revision and explicitly switches; the invitation is bound to the exact previous installation. The replacement and previous deactivation are atomic. A competing invitation cannot overwrite the new choice. Only the same registered client ID and scope can be switched in place; this does not create, transfer or revoke OAuth rights. Download consent setup is available only for the current installation.

To roll back, restore the exact previous draft and issue a new invitation. Accepting it creates a fresh installation of the earlier revision, not a revival of a consumed link. Previous test results remain attached to their own installations; the restored version does not inherit a prior run. This is a private distribution/configuration switch, not production executable artifact rollout or a live OAuth test.

#### Executable release-notes rehearsal

From the repository root run `python3 home/tests/test_studio_release_notes_lifecycle.py`.
This uses real Home HTTP/SQLite and the pinned SDK over a loopback provider double,
with an exact isolated registry mapping the two draft revisions to the existing
first-app code. The recipient gets three fresh useful reads (v1 count, v2 count plus
latest heading, v1 again after rollback); the version switch itself never triggers
a read. Home stores bounded result summaries against their original installations
and rejects a foreign account. The rehearsal is not a public release registry,
customer consent issuance, production Core call or live deployment.
The Chromium rehearsal also downloads the buyer's only public setup artifact,
validates it, uses the pinned SDK over the loopback provider's typed file
response, commits the isolated receipt, then shows the useful result after
reloading Home. Its two timings start at the accept click and are local fixture
measurements only, not a real buyer's consent time or intervention count.


## Composed platform candidate (5 December)

This private pilot is composed on the exact current PR35 source
`09dcd97a980426322427acec23d6a076f229c2f7` with its existing issuer
and public SDK checker changes. It does not replace the incumbent deployment
or migrate the issuer. The browser test checks that the Studio language is
remembered across navigation, the client setup link follows it, and the same
private install/version/rollback/tenant checks still work. The release-notes
HTTP/SQLite test also completes an SDK read for v2, rolls back before the
result is recorded, and verifies that the late v2 result is not recorded on
either install. Historical accepted results are unchanged.

Run on the composed checkout with test Home bound to loopback:
`python3 -B home/tests/test_studio_release_notes_lifecycle.py`,
`python3 -B home/tests/test_studio_private_install.py`,
`python3 -B home/tests/test_studio_private_dcr_composition.py`,
`python3 -B home/tests/test_platform_live_compose.py --home home`, and
`CHROMIUM_PATH=/path/to/chromium python3 -B home/tests/test_studio_private_install_browser.py`.
Use the already pinned SDK for the checker's fixture, as documented above.
These are staging checks; old-bearer denial against the live issuer/Authority
and independent client acceptance are separate release gates.

## Operator-assisted revoke and reauthorization witness

Use this on the designated non-sensitive Release Notes file only, with an
approved independent recipient and the existing registered private app. The
checker does not create accounts or grants. Download the recipient's exact install handoff through Home. Configure the approved
fixture file/device as described above; use its known SHA-256, not a result read
back after the fact:

```sh
python3 studio-sdk-check.py --sdk-file luch_core_sdk.py \
  --install-handoff install-handoff.json \
  --read --expected-sha256 "$EXPECTED_FILE_SHA256" --verify-reauthorize
```

With a positive initial read, leave the checker open. The recipient revokes
that app's exact grant in LUCH, confirms the first direct denial, then explicitly
authorizes the same app to the same file again. A new accepted OAuth exchange
must get the same verified file, and the original bearer (still unexpired) must
remain denied. Outage, expiry, an unmatched account/client/resource, an unchanged
bearer or an unexpected response are not a pass. None of the bearer, token claims,
callback or file content is printed in receipts. The local JWT claim read is
only a timing and consistency check, not signature or grant verification; the
pinned SDK calls the actual protected Core endpoint for the effect.

To finish operator acceptance, separately read the recipient Home's saved result
and confirm that none of the denied reads added a result; verify the unrelated
approved grant still works and an outsider has no result. Observe the actual
Authority-side in-flight revoke barrier separately; rollback's isolated late
receipt check is not a substitute. Keep the token and fixture accesses out of
GitHub. The loopback test proves client handling, not that any live issuer,
customer or release passed this procedure.
