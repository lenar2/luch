# F315 on the existing AWS Inbox

The shared provider handler and the two gateway registrations are the only three runtime changes. This release works with the current Instagram and Avito connections. The existing authorization, provider reads and account isolation remain active on both routes.

Run `build.py ORDINARY PROTECTED WORKER PRODUCT_HOME NEW_OUTPUT_DIR` with the installed sources and the `home` directory from this PR. The builder pins both original gateway hashes, the worker and the product source inputs. It emits forward and reverse archives with the manifest format understood by the common AWS installer. The reverse archive can restore the prior version after a completed release. Production gateway source is held on the AWS host. See `receipt.json` for artifact hashes.

The canonical installer is the two-gateway `activate_app.py` from [R7 PR 4222](https://github.com/lenar2/ai-factory-evidence/pull/4222), with preimage digest in the receipt. Apply `patch --fuzz=0 -p1 < transaction.patch` in its directory. `--f315` accepts exactly the two gateways and the shared handler. It uses the common lock, journal, active socket checks, process restarts, rollback and receipts of the existing installer. Both directions require the full preimage of every target. The R6.4 and 15-file R7 entry points keep their original file scopes.

The release administrator can promote the tested input from the AWS build directory in the receipt. Copy the installer and chosen archive into an administrator-owned private directory, verify the installer digest against the receipt, then invoke:

```sh
/usr/bin/python3 -I "$RELEASE/activate_app.py" --f315 "$RELEASE/forward.tar.gz" "$FORWARD_ARCHIVE_SHA" "$FORWARD_MANIFEST_SHA"
```

To restore the previous version after a completed release, use this same command with the reverse archive and its two hashes. Retry an interrupted operation with the original command so the shared journal can complete recovery.

The signed-in acceptance is a read on a current user's previously authorized Instagram or Avito thread, followed by reopening the returned source call under that account. The candidate has passed the two gateway registrations with their installed Zod and the shared worker tests with fixture provider data. The root publisher remains responsible for performing the production transaction and verifying both active sockets and actual account results.
