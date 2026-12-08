# Developer Studio R1.7 — isolated staging worker lifecycle

Continues existing draft PR 35, parent d30cc5eb5ba894e0726afb89ab517283d2f3d7ea. Same existing Home database and pinned SDK/Gateway/Core; no new product or issuer.

## Behavior
- The existing local sandbox worker retains one-shot invocation and adds explicit --watch to consume queued requests continuously on an authorized disposable staging host. It waits two seconds only when the queue is empty. Failed runs never automatically retry.
- All worker invocations for a database must use this R1.7 entrypoint on the same host and filesystem. Stop any previous R1.6 worker before starting R1.7. A stable exclusive flock sidecar prevents a second R1.7 worker from claiming or marking jobs; do not unlink/replace the sidecar or database while the worker is active. This is not a distributed lease or a production service.
- After acquiring exclusive ownership, previously running jobs are marked interrupted, not requeued. Previously queued jobs remain queued. Late completion cannot overwrite an interrupted job or publish a receipt. A new run requires a new explicit intent. No guarantee that an abruptly killed old child process or its disposable containers has already stopped; the isolated staging operator must reconcile abandoned fixture processes before reuse.
- The EN/RU private preview shows an interrupted run as outcome not confirmed; any older receipt is historical. Refresh never submits a duplicate launch and clears consent for a new run.
- A nonzero test runner exit (including SystemExit from the existing fixture) persists failure rather than stopping the watch loop with a permanently running row. No success claim or grant is inferred.

## Reproduce
On an authorized disposable stage, with the same explicit setting LUCH_STUDIO_ISOLATED_SANDBOX=1 as the isolated Home, use:
```
python3 home/tests/studio_sandbox_worker.py DISPOSABLE_HOME_DB PINNED_R156_STAGE PINNED_SDK_FILE --watch
```
Stop with Ctrl-C; restart uses the interrupted-state recovery above. Without --watch, consume at most one queued job as before. Default-disabled behavior preserved.

## Verified author checks
- 9/9 SQLite/worker lifecycle methods, including exclusive OS file lock contention, restart recovery, no replay, queued preservation, watch loop with injected nonzero runner exits; OP-5ad8a66275c344b7bf11c5f7f5281ab9 exit0.
- 35/35 actual Studio JS in Node DOM/fetch fixture, including interrupted status and fresh consent, OP-eb930f1662174cd9820d7e1d7bf047a0 exit0.
- 42/42 actual Home HTTP/SQLite regression, OP-a2b05fd5108a47b6a4fe029b7f491c31 exit0.
- 39/39 actual pinned isolated network and 15/15 existing local binding/custody checks, OP-47fa465784c94fce85a2059e98a5fe41 exit0; receipt a61539ad11d26805643868d0e9bd2ec8cbb54a61348fc2a2a503e8e66b40524f. Actual synthetic owner consent, read, revoke and tenant isolation. Watch loop test uses injected failures, not a continuous actual network service.
- 140 distinct author assertions/methods this candidate (9+35+42+39+15). No independent acceptance.

Actual combined authenticated HTTP launch -> running worker -> HTTP readback and browser UI verification remain unverified; prior execution/browser denials not bypassed. The existing test issuer still provisions the saved client at boot; production dynamic registration contract and actual live owner consent remain with existing issuer/Core integration. No deployment, merge, domain change, paid API, Founder Mac or Xcode. Next: use the supported combined staging workflow and genuine browser; verify exact-head independent QA, callback query semantics and supported dynamic registration with issuer owner.
