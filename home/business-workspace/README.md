# LUCH Business Workspace

An independent, offline workspace for human-operated, supplied-data business operations in LUCH. It reuses the already prepared read-only modules; it does not change the LUCH agent, Core admission, tools, grants, ports or Telegram runtime.

## Open

From the repository root with Node.js:

```sh
node home/business-workspace/workbench.mjs
# Russian menu
node home/business-workspace/workbench.mjs --ru
```

Choose a business section and operation, then provide one JSON object in the displayed schema. The existing operation processes only the supplied data, returning its structured result to the terminal. Nothing is sent to an external provider, executed as a command, scheduled, or saved to a file. There is no network listener, agent/API dispatch endpoint or automatic chaining.

Initial scope: 113 fixed business operation names in 20 prepared source packages, corresponding to 106 partially implemented catalog positions. These are the supplied-data parts of those positions, not complete live integrations or additional F-IDs. The menu deliberately does not discover or register the other exports of the existing modules.

The workspace is a separate local interface. Its addition to the repository does not establish a deployed service or live availability on Core or Telegram.
