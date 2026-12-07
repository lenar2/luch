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

## Marketplace calculations (six further supplied-data operations)

```sh
python3 -B home/business-workspace/marketplace_workbench.py --ru
```

The local menu covers F385, F386, F394, F400, F401 and F402: unit economics, procurement scenarios, price corridor, ABC/XYZ, inventory forecast and replenishment scenario. It reuses the owner's exact calculation source from the existing Factory repository (blob [2ef370ad…](https://github.com/lenar2/ai-factory-evidence/blob/main/ops/p029/20261207-luch-435-expansion/marketplace-calculations/marketplace_calculations.py)). No marketplace account, connection, price update, advertising or order mutation. These are modeled calculations on user-supplied data, not marketplace receipts.

## Course operations (eight further supplied-data operations)

The Node menu also includes the existing GC1–4 source contributions: funnel/mailing diagnostics (F368/F380), learning progress/inactivity (F371/F372), webinar draft/reminder review (F369/F370), and curator/assignment feedback (F373/F374). These reuse the exact original modules copied under `education/`. They process supplied evidence and return reviews or editable drafts; they do not publish, send messages, change assignments or connect to a course provider.

Total local menu entries: 127 (121 Node and six Python). The added fourteen reuse existing source; they are not fourteen newly authored global F-IDs.
