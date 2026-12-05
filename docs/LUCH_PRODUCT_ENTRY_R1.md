# LUCH product entry R1 — Founder direction, 2026-12-05

One public product identity and account. The front door at luchone.com has one search/address field, direct Browser and Decision links and a compact product menu. Preserve existing cases, developer and extension links beneath the first screen or in Products. EN default, RU supported. Search and Decision are distinct user destinations under the same origin. Do not create a second Core or another private Decision Team.

## Current real state
Public /search and /decision returned HTTP 404. Home redirects to legacy origin. Current live P002 team controller has a read-only HTTP interface (POST 405); do not expose that controller, internal peer bus or Factory history to guests. P028 historical P024→P028 source gate has narrow evidence; general web retrieval/ranking is not yet a production API. Existing canonical Home/Browser/Google auth candidate is under PR35 and #4104; integrate this source delta with that lineage rather than replace it. Candidate new home/EN/RU roots, shared CSS/JS and two product pages are independent of this activation.

## Integration contracts (proposed, not deployed)
* POST /api/luch/search/v1 {query_text, locale, required_evidence_use_class}. Return application/json with schema:"luch.search.v1", ordering:"BASELINE_RETRIEVAL_ORDER" or actual P028 evidence grouping, results:[{url,title,snippet,uncertainty}]. P028 owns retrieval/ranking/provenance; P024 can retrieve source pages. Guest read-only search must work without creating a personal browser session. Return 503 or explicit service error when unavailable; no fabricated results, no external search relabeled LUCH.
* Existing P024/Home direct browser intent: /home/?lang=en&url=<encoded-public-HTTP(S)-URL>#browser. Preserve input through origin/auth transition and existing session; actually consume URL, not merely display it. Guest browser needs its own isolated temporary session, authenticated sessions must not be shared. Integrate same omnibox URL-vs-query routing with existing Browser toolbar. Google sign-in should use the existing shared OAuth/account flow, not second auth.
* POST /api/luch/decision/v1 {question, options, constraints, sources, locale}. Public-facing authenticated adapter must bind requesting account, decision trajectory and actual existing P002 execution pipeline (V7/V8/V9 where applicable). Return schema:"luch.decision.v1", status, run_id, and result on completion; pending runs need status/readback and account-scoped history, never expose internal team state. Source URLs are candidates, not evidence already admitted. No automatic replay after ambiguous write outcome.
* Search→Decision transfers only user-selected URLs and query. User can revise inputs. Keep product entry fast; no model call or cloud browser allocation on initial page.
* Preserve all existing public/private Core ports and grants. Do not use private factory roles for arbitrary external visitors without tenant isolation.

## Release acceptance
1. Real guest query from canonical root → actual search results → select source → actual public page in Browser → back to results.
2. Enter bybit.com → actual Browser URL loaded; guest and signed-in path separately; plus new tab, back, forward, continuation. Existing owner Google flow visible and functioning.
3. Decision from root and Search → submit real bounded question with selected source → actual P002 task receipt → source-backed output saved and reread by same user; independent second account cannot access it. No fake completed result.
4. Mobile 390px/desktop, EN/RU and locale continuity, canonical paths without legacy redirects; preserve existing site cases and navigation. Verify real release SHA and endpoints, not just HTTP200/fixture.
5. Native service unavailable state is truthful and does not erase the user's question. Explicit external Google link is separate fallback, not LUCH Search output.
Current source is a UI candidate and service contract, not native Search/Decision activation. References: https://github.com/lenar2/ai-factory-evidence/issues/852 ; https://github.com/lenar2/ai-factory-evidence/issues/3539 ; https://github.com/lenar2/ai-factory-evidence/issues/4180 ; https://github.com/lenar2/ai-factory-evidence/issues/4104 ; https://github.com/lenar2/luch/pull/35 .

## Personal cases

Search and Decision can save to a named case in the existing Home account. Home lists past work and opens the saved entry by case and entry IDs. The question, selected sources, the person's choice and the condition for revisiting it survive across sessions. A saved decision may contain a draft, a user-entered choice, or an actual provider result. Reopening never submits the question again.

The public UI uses the existing Home session at `/home/api/state`, CSRF header and owner-scoped case routes under `/home/api/cases`. A guest can keep the draft in the current tab during sign-in. The public search provider distinguishes general web retrieval from an explicitly requested Wikipedia search. Sending a question to the existing P002 execution engine still requires a tenant-bound adapter. Future domain-specific products may have their own entry points while sharing the same case history.
