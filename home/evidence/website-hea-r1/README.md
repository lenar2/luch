# LUCH Website Experience R1

[Founder mandate](https://github.com/lenar2/ai-factory-evidence/issues/4247) and [competitive refinement](https://github.com/lenar2/ai-factory-evidence/issues/4248). Observations are from December 9, 2026, Altai time.

## Release record

| Scope | Source and state |
| --- | --- |
| Signed-in Home baseline | [`3b0fcbd`](https://github.com/lenar2/luch/commit/3b0fcbde35eafdb9d859ad4770afe9639fb3bb2e) records exact deployed frontend files from the existing AWS Home service. Public readback matched the deployed CSS, JS and recovery module. Approved Opera showed signed-in Home and the live integrations dialog. |
| Home workspace | [`7d85068`](https://github.com/lenar2/luch/commit/7d85068aa1bcfeced149615f6785ba1aecd339ad) introduced the task composer, collapsible history, result view and Files. **This checkpoint was superseded** after independent review found a hidden GitHub connection form and an iOS navigation compatibility issue. [Publisher and review history](https://github.com/lenar2/ai-factory-evidence/issues/4113#issuecomment-7540750596) |
| Server history | `c519e6f` adds cursor paging, Unicode search and exact-ID recovery to the existing session-scoped task store. Web and Extension are labeled from the stored source. The existing older client contract still returns its original feed. The archive query is opt-in and its UI activates when the Home service advertises it. |
| Connected conversations | [`7d75756`](https://github.com/lenar2/luch/commit/7d75756422733047b7c27e537b27daaca83335b8) groups the existing saved messages by device, provider and thread. Selection is read-only. Continuing resolves that same route and keeps the separate in-tab draft. |
| Corrected Home candidate | `e8f69124a06a` restores the task-scoped GitHub connection form, Home, Account and artifact navigation used by the pinned PR37 scripts, and searchable entry into the existing provider directory. The four frontend files work with the currently deployed history route. The optional server history has a separate owner review. |
| Guest composer | The readiness package stages EN, RU and the shared guest script from pinned live bytes. This is separate from Home. It preserves the approved wordmark, Inter fonts, Pearl colors, copy and layout. [Stage script](prepare_guest_readiness.py) · [Manifest](guest-readiness-manifest.json) · [Shared guest Markdown follow-up](https://github.com/lenar2/luch/issues/48#issuecomment-7540914599) |

Home production still served CSS `b54262ce…`, JS `12f29aa6…` and recovery `7a962aae…` at the last readback. The approved public root still served `5cff5f63…`. Publication and independent release readback are assigned to the existing #4113 publisher. [Corrected publisher intake](https://github.com/lenar2/ai-factory-evidence/issues/4113#issuecomment-7540950982) · [Home manifest](home-release-manifest.json) The hosted Agent still served `eb1b8f82…`. The Telegram team staged R11 with a correction for saved legacy answers and has its own release intake. [Site publisher](https://github.com/lenar2/ai-factory-evidence/issues/4113) · [Telegram #48](https://github.com/lenar2/luch/issues/48) · [Home identity and providers](https://github.com/lenar2/ai-factory-evidence/issues/4244)

## Observed results

- **Live guest task.** One submission produced a correctly numbered checklist covering published hashes, reopening the same task and keyboard navigation. At 390 px, the field was visible at 441 ms, its JavaScript was ready at 615 ms and the result arrived 38.659 s after the click through the existing status route. One live sample in Cloud Chromium. [Result screenshot](guest-live-390.png) · [Receipt](guest-live.json)
- **Guest readiness regression.** With the script deliberately held back, the exact live HTML accepted an early click, navigated and lost the draft in all four EN/RU cases at 320 and 1280 px. The staged HTML kept all four drafts and each submitted once after the handler initialized in the isolated test. [Regression receipt](guest-readiness.json)
- **Live signed-in baseline.** The authorized Opera session opened Home and the saved-task area on the existing account. The GitHub detail reported that sign-in was confirmed and access still awaited activation. Home showed credit balance unavailable. A release-checklist click in the signed-in baseline did not produce an identifiable result in the authorized view. The separately verified public guest receipt above is the live task result for this work.
- **Home browser QA.** Candidate Chromium coverage includes EN/RU at 320, 390, 768 and 1280 px, keyboard focus and Escape in the mobile drawer, draft reload, failed history refresh, cursor paging and Cyrillic search, exact Extension result recovery and revocation, per-device conversation separation, GitHub grant continuation, and account mismatch. The exact PR37 home, account and file JavaScript ran in the local browser at iPhone and iPad widths. WebKit downloads were denied by the Cloud network policy, and this session lacked access to the existing AWS Docker browser image. Native build and physical-device acceptance remain separate. [Browser receipt](home-workspace-qa.json) · [Desktop](home-desktop.png) · [Mobile drawer](home-mobile-drawer.png)
- **File integrity.** The browser Files test downloaded the exact archived two-slide deck from the #48 workflow through the fixture for the existing artifact route. All 29,724 bytes matched SHA-256 `bf62068a86f833b7eb6b1992e1c7a8ae365c6b3253fd52ffe6dc573c68538b92`. A local copy was edited, reopened and rendered to PDF in LibreOffice. The new title and both slides were verified. The native `/file` round trip requires a durable job ID and an authorized release session. [Office receipt](office-integrity.json) · [Original owner evidence](https://github.com/lenar2/luch/issues/48#issuecomment-7540051305)

## Timing

The Home comparison alternated baseline and candidate on the same local Chromium fixture, with 80 ms added to the same API reads. The interval ends when the existing Home workflow composer accepts typed input and its submit control is enabled. The baseline uses its existing Assistants entry. Six samples per build, viewport and cache state. The nearest-rank p95 is the slowest sample in each group. Model work and real network geography are measured separately. [Raw Home samples](home-workspace-qa.json)

| Viewport and cache | Baseline p50/p95 | Candidate p50/p95 |
| --- | --- | --- |
| 390 px cold | 430 / 515 ms | 372 / 463 ms |
| 390 px repeat | 370 / 423 ms | 298 / 337 ms |
| 1280 px cold | 495 / 569 ms | 391 / 450 ms |
| 1280 px repeat | 397 / 422 ms | 299 / 303 ms |

The public sample uses five cold and five repeat runs per viewport from the same Cloud Chromium instance. For these read-only runs, the readiness target is the visible landing or hosted composer and the visible Google button on the final consent page. [Raw public samples](public-baseline.json)

| Live route | 390 px cold p50/p95 | 390 px repeat p50/p95 | 1280 px cold p50/p95 | 1280 px repeat p50/p95 |
| --- | --- | --- | --- | --- |
| English landing `/` | 123 / 139 ms | 48 / 51 ms | 143 / 302 ms | 54 / 63 ms |
| Russian landing `/ru/` | 138 / 147 ms | 51 / 56 ms | 160 / 172 ms | 60 / 66 ms |
| `/home/` to `/browser-bridge-v1/oauth/consent` | 253 / 327 ms | 222 / 249 ms | 334 / 370 ms | 230 / 237 ms |
| Hosted Web Agent `/home/telegram/oauth/agent/app/` | 135 / 145 ms | 100 / 132 ms | 132 / 197 ms | 108 / 141 ms |

The approved AWS isolated Firefox route opened the Poke landing and read its Get Started and pricing links. The first run opened the Manus app document with HTTP 200 and lost the browser tab before authenticated UI was observed. The Genspark navigation closed the isolated browser again. Fresh scoped sessions then opened the public ChatGPT and Perplexity composers and confirmed that Claude redirected to `/login`. Automatic approval review rejected entering the LUCH-specific checklist into public ChatGPT because it could disclose internal project workflow details. Competitor result time and quality remain unmeasured. [Public browser observations](competitive-browser.json) · [Fresh entry readback](competitive-entry-readback.json)

## Comparable journeys and remaining coverage

| Journey | LUCH observation | Comparator evidence |
| --- | --- | --- |
| 1. First impression | Live EN/RU landing, approved visual hash and measured composer visibility | Live Poke landing, ChatGPT and Perplexity public composers, and Claude sign-in. Manus document opened, authenticated content unavailable. |
| 2. First guest task | Live three-item checklist in 38.659 s, one submission, no sign-up | Competitor task output remained unavailable. The project-specific ChatGPT test was rejected before submission. |
| 3. Returning task entry | Live signed-in Home baseline and matched candidate fixture timings | Claude documents a combined Chat and Cowork entry. ChatGPT documents cloud Work, with separate Codex history. |
| 4. Finding older work | Server cursor and Cyrillic result-text search beyond the previous twenty completed Home tasks in the isolated account store | Manus task API documents order and pagination. ChatGPT documents cross-content search. Claude documents recents and navigation. |
| 5. Separate contexts | Web and Extension from the recorded source. Connected chats separated by device, provider and thread in the browser fixture | Manus projects and agent IM main task document deliberate continuity. Claude projects and ChatGPT Projects document separate work contexts. |
| 6. Telegram → Home → Telegram | Existing native bot owner verified linked account, real answer and saved-result reopen. Exact two-way Home continuity awaits the hosted successor and native owner validation | Manus documents linked Telegram multi-step work and delivery. Authenticated comparison unavailable. |
| 7. Extension → Home exact task | Exact existing Extension task ID opened and revoked in the account-scoped store fixture. Native extension transfer remains open | Manus documents the extension and connectors. Authenticated exact-task path unavailable. |
| 8. Close and reopen while running | Existing Home execution and storage reused. Interrupted admission read back the same ID in the fixture, using one write | Genspark documents ongoing tasks and file output after tab close. Claude and ChatGPT document cloud jobs. |
| 9. Interrupted response | Public guest result recovered through status after the initial submit deadline. Fixture covers duplicate and wrong-account controls | Public materials describe persistence. Equivalent interruption behavior unobserved. |
| 10. Document creation, download and edit | Existing real deck copied byte-for-byte through the fixture download, edited and rendered locally. Native return is still pending | Manus Studio documents editable documents and slides. Genspark documents output files and preview. |
| 11. Authorized provider work | Signed-in GitHub directory status confirmed. Search and continuation of the original authorized task tested in the fixture. Real provider invocation remains an owner acceptance item | Claude, Manus and Poke document connectors or integrations. Authorized workflows were unavailable for matched tests. |
| 12. Account, billing and help | Live Home credit state was unavailable. The account is reachable through the native navigation script and mobile Home drawer in the fixture | Poke pricing entry observed. Manus documents credit rules. Equivalent balances and costs unavailable. |
| 13. Mobile and accessibility | Candidate EN/RU Chromium responsive, keyboard and focus checks. Physical iOS validation remains with PR37 | Apple sidebar and search guidance provides the design reference. Matched competitor keyboard testing unavailable. |
| 14. Speed and effort | Identical task-entry fixture measured before and after. Guest task has one result-time sample. Broad p75 Core Web Vitals and active human time across products remain unmeasured | Public entry checks establish only availability. They give no comparative latency, quality, cost or superiority result. |

The three outcome priorities remain useful search or research, an exact Telegram-to-editable-artifact round trip, and recurring work through authorized connected apps. This checkpoint addresses Home discovery and recovery. The live guest checklist and archived deck exercise parts of these journeys. The remaining cross-channel, provider and blind comparative acceptance is tracked with the current owners. [Founder refinement](https://github.com/lenar2/ai-factory-evidence/issues/4247#issuecomment-7540282994)

## References

- [Manus 2.0](https://www.manus.im/blog/introducing-manus-2-0) · [Telegram](https://manus.im/blog/manus-agents-telegram) · [Task list](https://open.manus.ai/docs/v2/task.list) · [IM agents](https://open.manus.ai/docs/v2/agents-overview) · [Projects](https://www.manus.im/features/projects) · [Extension](https://trust.manus.im/faq) · [Credits](https://help.manus.im/en/articles/11711097-what-are-the-rules-for-credits-consumption-and-how-can-i-obtain-them)
- [Claude combined Chat and Cowork](https://support.claude.com/en/articles/16761823-claude-cowork-and-chat-are-one-claude) · [Sidebar](https://support.claude.com/en/articles/18694317-get-started-with-the-new-look-in-claude) · [Cross-device Cowork](https://support.claude.com/en/articles/15520349-use-claude-cowork-on-web-desktop-and-mobile) · [Connectors](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities)
- [ChatGPT Work and Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex) · [Search](https://help.openai.com/en/articles/10056348-finding-your-chats-projects-and-files-in-chatgpt) · [Projects](https://help.openai.com/en/articles/10169521-projects-in-chatgpt)
- [Genspark Super Agent](https://www.genspark.ai/helpcenter/super-agent) · [Hub](https://www.genspark.ai/helpcenter/hub) · [Poke](https://poke.com/docs) · [Integrations](https://poke.com/docs/managing-integrations) · [Perplexity library](https://www.perplexity.ai/changelog/what-we-shipped---december-5th)
- [Apple sidebars](https://developer.apple.com/design/human-interface-guidelines/sidebars) · [Search fields](https://developer.apple.com/design/human-interface-guidelines/search-fields) · [Core Web Vitals thresholds](https://web.dev/articles/defining-core-web-vitals-thresholds)

## Reproduction

The existing Home API suite passed all 30 cases. Run `python3 home/tests/test_api.py` and `python3 home/tests/test_workspace_history.py`. For the browser suite, set `LUCH_HOME_BASELINE` to the captured source directory and `LUCH_HOME_EVIDENCE` to an output directory. Supply the `home-signed-in.html`, `home.js`, `home.css` and `recovery-tasks.js` bytes from `3b0fcbd`, plus the unchanged assets referenced by that HTML, including the public wordmark and Inter fonts. Optionally point `LUCH_HOME_ARTIFACT` at the archived deck and `LUCH_IOS_ROUTE_SOURCE` at `mobile/ios/Sources/RoutePolicy.swift` from PR37 `556a66b3`. Run `node home/tests/qa_website_workspace.cjs` with Playwright and installed Chromium. `LUCH_CHROMIUM` can specify its executable path.

For guest readiness, stage a captured public root using `python3 home/evidence/website-hea-r1/prepare_guest_readiness.py LIVE_ROOT STAGED_ROOT`, then run `node home/tests/qa_guest_readiness.cjs LIVE_ROOT STAGED_ROOT RECEIPT.json`. The fixture recognizes the same guest form and endpoint. It keeps requests on localhost.
