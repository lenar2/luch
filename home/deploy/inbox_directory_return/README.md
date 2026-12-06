# Canonical Home integration directory release

The self-contained publisher reproduces the four canonical file postimages from PR 45. Its embedded patch matches `../home-inbox-directory-return-live.patch`. Run `/usr/bin/python3 -I publish.py inspect` for read-only verification against the running AWS Home and the canonical site. The publisher accepts `apply` and `rollback` under the normal administrative AWS release identity.

Before executing an administrative copy, compare its SHA-256 to `44f277f405d96ec52d18671e29c39e75c8c23ef09b925899936525d4d2755ed6` in a root-owned private staging directory. It acquires the existing Home ingress and migration locks, verifies both generations, updates the two Python modules, restarts the existing service and verifies health before updating the two frontend assets. The existing Home sign-in is stored in SQLite. The restart clears the process-local CORE binding and in-flight OAuth state. The native connection flow can restore a binding.

The transaction records its phase in `/var/lib/luch-home-inbox-return-pr45` and can resume after interruption. It checks the untouched counterpart of each input and verifies both public JavaScript files, Home health and the anonymous access response. An existing authenticated user can reopen Permissions and inspect the integration directory after release.

On the canonical host, eight release tests passed in isolated temporary directories with service operations replaced by a fixture. Ten Inbox tests also passed using the exact candidate application source, an isolated Home HTTP listener, SQLite accounts and fixture provider responses. Run `python3 -m unittest -q test_publish` from this directory for the transaction suite.
