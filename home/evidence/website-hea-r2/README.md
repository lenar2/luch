# WEBSITE-HEA-R2 · Home release and acceptance

The four-file Home candidate `de465ca559e462f070578982f45da66955f64ab4` replaces `e8f69124`. The AWS publisher stage verified all four live preimages and all four candidate postimages. The archive is `home-website-hea-r2-de465ca.tar.gz`, SHA-256 `b404c210a4783632b6436ee9836d621d0b30208560cbc6007b6f6aed425e25a3`. [Source commit](https://github.com/lenar2/luch/commit/de465ca559e462f070578982f45da66955f64ab4) · [Manifest](home-release-manifest.json) · [Publisher intake](https://github.com/lenar2/ai-factory-evidence/issues/4113#issuecomment-7544689893)

At 15:14 Altai on 9 December, the Home assets served the previous SHA-256 values with and without the new query string. The signed-in page referenced `workspace-pearl-20261207`. The approved EN/RU landing hashes matched their preimages. The existing publisher lane has the bundle and awaits independent QA, installation and the production receipt. [HTTPS and signed-in readback](live-readback.json)

## What changed

- Saved conversations show the composer only when the exact device, provider and thread are verified for the visible conversation. Drafts follow that route. An ambiguous send can be checked using its original request ID. Account switches and revocation clear the visible history and drafts for that account. [Wrong-device report](https://github.com/lenar2/ai-factory-evidence/issues/4247#issuecomment-7542949830) · [RU phone screenshot](saved-conversation-ru-390.png)
- A saved task outside Recent reads its exact ID while work is pending and immediately after GitHub connection. A later receipt can replace a stale read, and a temporary read failure exposes a retry in the task. The existing visible GitHub form and PR37 navigation pass with the correction. The optional history projection at `c519e6f` is ready for existing Home/Core review and activation. [Older task report](https://github.com/lenar2/ai-factory-evidence/issues/4247#issuecomment-7541758156) · [EN desktop screenshot](verified-older-task-en-1280.png) · [Home/Core intake](https://github.com/lenar2/ai-factory-evidence/issues/4244#issuecomment-7540973684)

## Verification

The same EN/RU phone and desktop fixtures reproduced eight regressions on `e8f69124`. Four runs dispatched the wrong device and four kept showing the archived task before connection. On `de465ca`, the four wrong-device attempts made zero sends, and all four archived results refreshed on the original ID. The broader suite passed 33 Chromium scenarios, five SQLite workspace history tests and 30 Home API tests. It includes route drafts, delayed replies after revocation or account change, recovery from pending to verified, four runs of the exact PR37 routing script and a byte-for-byte download of the archived 29,724-byte PPTX through the existing artifact route fixture. [Matched browser observations](matched-regressions.json) · [Browser suite](../../tests/qa_website_workspace.cjs) · [Browser report](home-workspace-qa.json) · [Mobile history drawer](home-history-drawer.png)

Six samples per build, viewport and cache state used the same authenticated fixture. Times are composer readiness in milliseconds.

| Viewport and cache | Live-preimage fixture p50 / p95 | R2 fixture p50 / p95 |
| --- | ---: | ---: |
| 390 px cold | 399 / 534 | 390 / 417 |
| 390 px repeat | 377 / 446 | 297 / 298 |
| 1280 px cold | 453 / 577 | 397 / 433 |
| 1280 px repeat | 401 / 441 | 296 / 297 |

## Authorized live outcome

- The existing RU Home session showed a linked Core account and the saved GitHub result with Telegram delivery `#542`. GitHub confirmed the linked issue exists and is open. The separately pending README task still needs a response. The existing Web Agent displayed `74.1601 / 300` credits. These are existing receipts and a displayed balance. [GitHub issue #4238](https://github.com/lenar2/ai-factory-evidence/issues/4238) · [Original owner witness](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7543309409) · [Provider checkpoint](https://github.com/lenar2/ai-factory-evidence/issues/4104#issuecomment-7543429389)
- The signed-in production build had no Files page and the existing recent-job and artifact controls were hidden in that session. The native Office MIME helper is installed. A live editable-file round trip still needs a durable same-account `files_read` job. Exact Telegram and Extension reopening of the same Home ID remains open. [Native Office evidence](https://github.com/lenar2/luch/issues/48#issuecomment-7541028222) · [Office install receipt](https://github.com/lenar2/ai-factory-evidence/pull/4209#issuecomment-7543057940)
- The native #48 cumulative bot was installed at 05:55 UTC. Hosted R11 and its independently tested 12/12 attachment change have a separate existing intake. The combined Guest release already has its independent 16/16 review. [Native install receipt](https://github.com/lenar2/ai-factory-evidence/pull/4209#issuecomment-7541171468) · [Hosted attachment QA](https://github.com/lenar2/luch/issues/48#issuecomment-7543640696) · [Guest QA](https://github.com/lenar2/ai-factory-evidence/issues/4113#issuecomment-7542437262)

## Matched public task

LUCH and ChatGPT each returned the same three correct short numbered instructions for a neutral craft-table task. The first verified output was observed by 25.5 s in LUCH and 30.2 s in ChatGPT, measured from the visible submit through tool-mediated readback. A Perplexity browser tab ended after dispatch and its result is unknown. The earlier Claude login wall, Manus app entry, Poke marketing page and Genspark browser failure establish public access constraints. Published documentation supplies the wider capability references. [Neutral prompt, outputs and timings](neutral-public-match.json) · [Prior access and documentation](../website-hea-r1/README.md)

## Next acceptance check

The existing #4113 publisher has the candidate for independent QA and installation. After the receipt, check the signed-in HTML and three versioned assets, the saved conversation guard, original task/result readback and authorized Files. Coordinate the optional history flag and exact native Telegram/Extension return under the existing #4244/PR35 and #48 lanes. [Publisher intake](https://github.com/lenar2/ai-factory-evidence/issues/4113#issuecomment-7544689893) · [Founder checkpoint](https://github.com/lenar2/ai-factory-evidence/issues/4247)
