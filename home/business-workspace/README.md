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

This separate manual local menu uses the exact F219 and F224 typed workbook/presentation compilers: create and edit rows/slides. The operator supplies the typed source and may explicitly save a new XLSX/PPTX in the local `office/exports` subdirectory. Existing files are never overwritten; no arbitrary input path, cloud storage, provider calls or external document execution.

## Seller evidence and support (seven additional menu entries)

The marketplace menu now also includes new offline partial source logic for F389 (SKU mapping), F403 (fulfillment cost comparison), F406 (packing-list draft), F407 (shipment deadline review), F411 (settlement and bank evidence reconciliation) and F412 (fee discrepancy review). No marketplace account, price change, booking, shipment, bank operation or claim is executed. All calculations rely on the operator's supplied records and distinguish missing evidence from established amounts.

```sh
python3 -B home/business-workspace/support/answer_workbench.py --ru
```

The support menu reuses the existing exact F232 supplied-policy response draft. Existing retrieval is not exposed, and the draft is not sent to any customer.

## Seller analytics (seven additional menu entries)

The local marketplace menu also implements F381 (same-period seller summary), F392 (supplied visibility comparison), F393 (supplied experiment evidence), F396 (promotion profit scenario using F385), F397 (advertising ratios), F410 (exact supplied product-issue reasons), and F415 (shared-stock evidence). Their data is never fetched, monitored, published or used to change campaigns, prices, orders or inventory.

## Seller catalog and demand (six additional menu entries)

The local marketplace menu also implements F382 (supplied niche-period observations), F383 (comparable product metrics), F384 (explicit keyword clusters), F387 (supplied listing attributes and rule review), F390 (rejection evidence and exact duplicate identifiers), and F391 (literal keyword and approved-claim text drafts). These do not search the internet, inspect competitor accounts, publish, mutate listings, invent marketplace policies, or claim unobserved metrics.

## Seller policy and receipt reviews (eight additional menu entries)

The local marketplace menu also includes new source-only partial F395/F398/F399 (supplied price/ad proposals and observed spend exceptions), F404/F405/F408 (supply/slot, order-state and seller return evidence), F413 (quality snapshot) and F414 (exact supplied traffic/sale associations). These are manual reviews; no prices, bids, budgets, shipments, orders, returns, notifications or account records are changed, and no new tracking or automatic action is created.

## Typed office and calendar evidence (six additional menu entries)

The local document menu now adds new partial F217 typed editable DOCX creation and block replacement, F218 typed spreadsheet analysis (numeric values only; formulas are not executed), F212 supplied calendar snapshot, F213 common availability under complete supplied coverage, and F214 local editable ICS meeting draft. The calendar provider or any real meeting/task is not accessed or changed; no invitation is sent. DOCX and ICS exports, like the existing XLSX/PPTX exports, are explicit new local files only.

Additional offline drafts: F388 static product infographic, F269 supplied consent history review (no permission decision or messaging), and F234 editable handoff note (no transfer or assignment).

Additional document/media operations: F248 Unicode PDF export from retained typed document data (optional local ReportLab 4.4.9 and a trusted system TrueType font; no automatic installation), F225 editable SVG business chart and F227 local SRT/WebVTT export from explicit caption timing. No provider, ASR, recording or video publishing.

The three A75 F221–223 research-evidence steps now reuse the supplied-data normalization, grouping and comparison logic as an offline derivative. External search/read callbacks and file-delivery route handoffs were removed: only operator-provided records are processed. F220 external search is not included.

Additional human-only evidence operations: F315 exact quote from a supplied message revision, F318 chronology of supplied attempt/receipt states, F289 manual multi-account publication queue evidence (no scheduler), F193 same-period school commerce/learning/retention scorecard, and F324 separate policy-answer drafts for explicitly provided inbound cases. No provider lookup, delivery decision, retry, publication or sending.

Explicitly supplied binary documents and media: F174 format/size/content fingerprint (not an attachment receipt), F248 selectable PDF text and new fillable PDF forms, F217 DOCX body paragraph/table text, F218 read-only XLSX cells without formula evaluation, F224 ordinary PPTX slide text in deck order, F225 static raster crop/resize, F226 explicit PCM WAV interval editing. Binary input is base64 supplied by the operator. PDF reading, raster editing and XLSX reading use optional locally installed pypdf, Pillow and openpyxl respectively; fillable PDF creation uses ReportLab. No automatic installation, provider retrieval, OCR, transcription, audio synthesis, external link retrieval or document action is included. Only newly generated files are optionally saved.

Meeting, goal and case reviews: F237 reuses A78's supplied transcript decision/proposal/action/conflict grouping, with a new editable DOCX output and no verified-result resolver or external delivery route. F228 reviews explicitly dated observations against a supplied goal and milestones without monitoring or forecasting. F302 sorts known case events from one explicit workspace and case reference, preserving source evidence and conflicting observations without identity inference or provider access.

F420 single digital-sale evidence chain review: join a supplied question, accepted offer, exact order terms, reconciled payment ledger, required entitlement observations and CRM record. Contradictions or missing references remain separate gaps; there is no sale, payment, access, CRM or message mutation. F244 informational page authoring produces actual responsive standalone HTML from explicit typed business text; it has no scripts, forms, external assets, hosting or publication.

F425 compares supplied independent business receipt observations for an exact invoice-payment, digital-access or physical-delivery subject/revision; mismatched, reused-source, conflicting and pre-receipt evidence remain distinguishable. F432 builds a real editable DOCX provenance journal for supplied business records, fixed business event categories and the explicitly linked result receipts. Neither inspects live agents or providers, executes, replays or recommends automatically repeating an action.

Editable local CRM snapshots: F194 company card creation/replacement (no contact directory), F195 deal records with explicit company/stage links, F196 dated task records, F197 editable stage definitions and currency-separated deal totals, F198 append-only observed interaction notes, F199 recording an already confirmed case/contact/deal linkage. These return a new revision of a typed JSON snapshot; the operator may explicitly save it to a new local file and reuse its contents for another manual operation. No contact search, inference, merge, external CRM write, provider confirmation, notification or automatic execution.

Local case workspace: F303 revision-bound named ownership handoff with retained history, F308 editable snooze time and a manual due-case view, F325 selecting/exporting one explicit personal or business case snapshot without merging records. No shared lock, provider case mutation, scheduled wake-up or automatic return. F338 evaluates explicitly supplied business service qualifications and complete calendar evidence, then creates a local ICS only for a human-selected manager/time. F409 makes an editable DOCX product-question answer from one exact supplied SKU/catalog revision and requested attributes, keeping conflicting or missing facts separate. F216 builds a portable ZIP of explicitly supplied supported business documents with internal folder names and a byte/hash manifest; no arbitrary file paths, extraction, cloud storage or sharing.

Local school catalog authoring: F188 edits explicit program/lesson/product structures, F189 edits offer price/currency/access-term definitions, and F190 edits a single coupon/promotion draft with exact nonstacked example-price arithmetic. All output a new revision of a local JSON catalog; no provider product, offer, coupon, checkout or access is created or modified. F203 creates an editable DOCX response to one supplied inbound opportunity with requirement/deliverable links, exact amount calculation, stated terms and separate supplied negotiation history; no submission or contact. F252 reconciles supplied retail return decisions and distinct posted-credit observations, preserving pending, conflicting and incomplete evidence in an editable DOCX summary. No payment, refund, complaint filing, legal determination or provider verification; the separate F252 owner branch and existing GetCourse refund modules are unchanged.

Supplied conversation archives: F167 lists exact thread references from explicitly provided exports, F168 retains all supplied message revisions and conflicts, F171 creates/appends editable local draft versions including an optional already supplied voice transcript and style note, and F175 edits local thread status/category/priority/unread metadata. No connected-channel inventory, remote message/history retrieval, contact search, voice recognition, style generation, delivery or provider read-state mutation. Existing Inbox provider owner is unchanged. F176 reviews explicitly supplied professional profile observations, F177 reconciles a supplied media inventory by exact media ID and revision, and F178 reconstructs supplied comments/replies on one known owned publication with missing/cyclic parent links and conflicting observations kept visible. No Meta access, account search, commenter identity resolution, reply, moderation or publication.

F169 literal message search is limited to one explicitly selected supplied thread, returning exact quotes, offsets and source references (no contact search). F170 compares two supplied observations of that thread, separating new inbound records, revised/older observations and conflicts without subscribing, polling or notifying. F179 produces a local explicit reply draft bound to one supplied comment observation. F181 records human moderation choices and proposed states, never applies them. F183 exports an editable account period report from separately supplied profile, unique-audience aggregate and content-by-format counts; unique reach is never inferred by summing posts. Existing actual Inbox/Meta provider and notification owners are unchanged.

F185 views or edits exact local school order records with internally reconciled line totals and revision-bound JSON output; F186 exports a cross-order XLSX of supplied posted charge/refund observations, exact minor-unit amounts, conflicts and incomplete evidence. No provider order, customer, payment or access changes. F204 builds a finite local recurring calendar reminder for a human (optional display alarm on manual calendar import, no agent schedule or execution). F207 compares explicitly supplied ordinary retail variant attributes, quantities and unit discounts separately by currency, without merchant lookup or purchase. F215 performs literal filename lookup in a supplied F216 bundle manifest, never opening files or querying cloud storage. F229 edits a manually saved local project notebook with inert text, known file references and append-only notes; the existing A79 project/agent context owner is not modified and no task resumption, cross-surface binding or automatic execution is added.

F426 narrowly repairs a stale declared total in one supplied local order record only when exact separately supplied line/fee/currency terms establish the arithmetic discrepancy; retains before/after evidence and returns a new reconciled local JSON revision. Terms conflicts stay unresolved, and no external action or generic workflow is run.

F173 correlates supplied action/attempt receipts to independently identified, explicitly supplied outbound-message observations in the exact workspace/channel/thread, with text SHA-256, conflicts and possible distinct duplicate messages preserved. It reuses the F318 chronology computation and never sends or retries. F268 records the hash/identity of a supplied resource revision, matching delivery receipts and separate F269 consent evidence without delivery, URL retrieval or follow-up. F184 reads one explicitly known supplied school customer card and timeline; no name or contact search. F187 edits a local access-expectation notebook and compares exact supplied entitlement observations; the existing real provider verifier is unchanged and no entitlement is granted/revoked.

F273 implements real optional offline PCM WAV recognition with a local multilingual CTranslate2 Whisper model, segment timestamps, source hash and an optional explicitly supplied reply draft. Deferred runtime prerequisites: `office/requirements-speech.txt` (faster-whisper 1.2.1) and a complete trusted deployment-owned model at `office/speech-models/whisper-small-ct2` (`model.bin`, `config.json`, `tokenizer.json`, `preprocessor_config.json`). The implementation never downloads dependencies/models or invokes external audio processing; runtime configuration and transcription are not verified in this source-only session. F250 searches literal text across exact explicitly selected supplied document/note/dialog revisions in one named workspace/project, retaining exact evidence offsets, conflicts and source refs. The separate F250 provider owner is unchanged; no provider retrieval or corporate crawl. F427 compares supplied measurements for a fixed ordinary business task, including provider/other charges, queue and machine time, human review/rework labor, explicit quality/success/cost/time criteria and a Pareto comparison. No model execution, route choice mutation or automatic dispatch; F434's existing measurement module remains unchanged.

Separate source package outside this offline menu: F172 reuses the actual existing unified Inbox reply; F180 adds a fixed human-selected private reply to an owned comment; F182 adds the fixed final manual publication of an already uploaded account-bound prepared container. See [the manual host contract](../docs/P029_MANUAL_INSTAGRAM_ACTIONS.md). These are not added to the general agent registry or declared live; host human action verification, the existing provider authority/receipt boundary, and any prepared upload receipt are required. No runtime, grant or provider mutation in this source-only session.

F233 records one explicitly supplied inbound business inquiry and its open qualification fields in an editable local revision. F327 compares supplied inquiry terms to supported services, budget, deliverable dates and explicit term-completeness weights, reporting unresolved evidence independently of the score. F328 filters an explicitly supplied organization inventory by industry, business market, size and stated needs, with conflicting observations separate. F329 appends dated source-bound organization facts to a local notebook and reports competing values without inventing evidence. No contact discovery, external lookup, personal scoring, outreach or provider CRM mutation.

F300 compares explicitly supplied professional portfolios to a collaboration brief, required topics, formats, content language, fee and supplied media examples; aggregate engagement events per reported view are calculated from examples with both reported metrics, without inferring unique reach or missing counts. No creator/contact search or messaging. F330 reviews exact duplicate organization identifiers and can consolidate one explicitly chosen company pair in a local snapshot, preserving before records, affected deal/case references and all contact identifiers. F301 removes one explicitly identified erroneous known case/contact association only, with its source-bound correction receipt and unchanged business deal. No person/contact matching or merging. All are supplied-data portions, not full provider implementation or deployment.

F245 produces actual standalone interactive HTML application source for an ordinary line-item quote/estimate calculator: editable quantities, exact integer minor-unit arithmetic, reset and manual print, with escaped supplied labels and no remote dependencies. F246 produces a ZIP containing a fixed native SwiftUI quote-calculator source, Xcode project, editable supplied JSON specification and source-use README. The template calculates amounts locally and uses native quantity controls. Both are restricted to ordinary typed business quote specifications, not arbitrary supplied code, terminal commands, generic build automation, account access, signing or deployment. Generation, browser execution, compilation, simulator and release are not run or verified in this source-only session.

F205 implements a concrete local event workflow for inventory review. It applies explicitly supplied inventory-count events to a revision-bound snapshot, keeps immutable event IDs and replay dispositions, separates conflicting or missing counts, evaluates per-item configurable low/excess-stock thresholds on available units, and derives one editable review-queue entry per item. Identical event replay is idempotent and newer observations can close or reopen the local review need. No event listener, arbitrary rule expression, timer, purchase, notification, provider operation or external workflow is invoked. This is a fixed business workflow source, not a general automation engine or a live deployment.

F230 adds a reusable revisioned typed local calculation skill for quote totals or inventory availability, with exact card digests, example evaluation and application of the fixed calculation. It never loads an executable skill, arbitrary prompt, code or agent registry. F231 decomposes an explicitly supplied quote batch into independent fixed calculations, runs the local arithmetic in a bounded thread pool, validates a prior plan-bound checkpoint and combines exact completed totals by currency/scale, keeping incomplete results visible.

F265 records account-specific supplied Follow-to-DM beta eligibility evidence and a welcome draft; no new-follower event, activation or send API is assumed. F270 evaluates one explicitly selected inbound business case's fixed service-state branches, terminal events and internal review times. F319 compares an exact selected deferred reply revision against supplied thread observation/latest inbound and standard-window timing, never granting send authority. F337 tracks explicitly customer-requested internal check-ins with recorded completions and stop after reply, decline, purchase, consent withdrawal or resolution. No recipient discovery, segmentation by person, timer, outbound campaign or automatic messages.

F417 recognizes a fixed supported quote-and-proposal text/voice-transcript request, normalizes typed input through existing office builders and creates an executable local three-stage document plan. F429 advances the actual fixed stages, calculates exact quote totals, prepares editable XLSX/DOCX specifications and generates a ZIP of the actual local documents with manifest and hashes; it supports revision-bound checkpoints. F435 exports/imports the exact local plan/checkpoint as portable data with workspace/project/task scope, digest and descriptive surface labels. None delivers a generic cross-service executor, transfer of sessions/credentials or live continuity between app surfaces.

The three separately recorded manual Instagram handlers (F172/F180/F182) now have a fixed [Authority adapter](../app/manual_instagram_authority_bridge.py) using the existing authorize/resolve/version/durable dispatch seam, with exact UI preview digests; no host verification or upload receipt is manufactured. The adapter also provides a read-only F319 live preflight intended for a human opening one deferred draft, still separate from the verified send. Actual host connection, granted operation permissions, trusted click verifier and F182 prepared upload receipt remain prerequisites. Neither the host route nor general agent registry is changed.

F220 has a separate [public research workbench](public-research/README.md) with a real fixed manual World Bank WDI data/metadata request and dated source provenance. It is not part of this offline office menu, a general web search engine, browser workflow or agent registry. No external API request or runtime execution occurred in this source-only session.

Total local menu entries: 278, covering supplied-data portions of 265 distinct catalog positions. 113 positions have newly authored local source without an existing-source menu entry; 152 positions reuse existing source. The 4 positions outside this offline menu have separate bounded manual source (three Instagram handlers and one public research workbench). Thus all 269 pinned expansion positions have a scoped source representation, not full implementations or verified runtime coverage. CORE-166 is accounted separately. No claim is made about shared Core, production deployment or full F-ID closure.

See [COVERAGE.json](COVERAGE.json) for the exact menu entries, catalog position mapping and provenance. This is documentation for the local workspace, not a Core/agent registry.
