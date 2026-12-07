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

## Content and CRM (nineteen further supplied-data operations)

Reuses the existing E1–E6 business source contributions: editorial content plans, drafts and metadata (F278–F287), revenue forecast and target-gap review (F335–F336), deal-health and feedback evidence (F333/F334/F345), quote calculations and drafts (F339–F341), observed retention/repeat-sales/cohort analytics (F346–F348), allocation recommendations and explicit source reconciliation (F349–F350). The supplied business data and outputs remain local. No contact search, unsolicited outreach, customer or lead action, price change, assignment, provider call, publication or CRM mutation occurs.

## Forms, project reviews and editable documents (seven additional menu entries)

The Node menu includes the existing F247 form definition/response analysis and F251 review of supplied project tasks/dependencies. These do not publish forms, assign tasks, change projects or create persistent workflows.

```sh
python3 -B home/business-workspace/office/documents_workbench.py --ru
```

This separate manual local menu uses the exact F219 and F224 typed workbook/presentation compilers: create and edit rows/slides. The operator supplies the typed source and may explicitly save a new XLSX/PPTX in the local `office/exports` subdirectory. Existing files are never overwritten; no arbitrary file input, cloud storage, provider calls or external document execution.

Total local menu entries: 153 (143 Node, six marketplace and four document menu entries), covering supplied-data portions of 147 distinct catalog positions. Added entries reuse existing source, not additional globally authored F-IDs.
