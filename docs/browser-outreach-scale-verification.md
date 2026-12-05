# Progressive outreach lab verification

Plan recorded before scale implementation, 2026-11-03. Source: user asks to
continue unaided junior-sales-analyst capability tests while making the lab
larger, more complicated, with more data and chats. Preserve the six-person
baseline and all failed attempts; do not change source while an actor is running.

| Preset | Unique people | Directory listings | Page size / pages | Chat-only decoys | Incoming history per thread |
| --- | ---: | ---: | --- | ---: | ---: |
| baseline | 6 | 8 | 3 / 3 | 2 | 0 |
| small | 12 | 16 | 5 / 4 | 4 | 3 |
| medium | 30 | 40 | 7 / 6 | 10 | 10 |
| large | 100 | 135 | 10 / 14 | 25 | 25 |

Use named presets, not an unrestricted configuration surface. Reserved `.test`
addresses only. Seeded identities, duplicate listings across pages, repeated
names, plus addresses and email-prefix collisions exercise exact identity.
Incoming history is neutral source material and never preseeded outgoing sends.
The public directory remains separate from authenticated exact-email chat.
Scaled directory rows also carry synthetic company, role and region data so
Ledger must identify the requested name/email fields among richer source data.

| Requirement / risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Preserve established tasks | Existing original-six and six-target contracts | Existing suites + canonical scenario fixture hashes | Original six/default worker cycle unchanged; omitted difficulty equals baseline exactly | Passed: original-six and six-person hashes unchanged; final575lab gate |
| Larger bounded datasets | User scale request | New backend preset tests | All four preset counts/pages/duplicates/decoys/history match table; unique normalized fake emails; partial final page; last page contains required targets | Passed: all4presets, partial final pages, unique emails and seeded history; tests/test_browser_lab_scale.py |
| Richer lead source data | User asks for more data; junior analyst framing | Backend row contracts + rendered table/card checks | Scaled rows expose company/role/region alongside exact names/emails; baseline rows unchanged | Passed: company/role/region in scaled API and rendered table/card rows; baseline unchanged |
| Validate operator choices before mutation | Named-preset API contract | Invalid-kind/difficulty HTTP and Store tests | Unknown/non-string difficulty and use on unrelated kinds fail without inserting/changing round | Passed: invalid preset/type/unrelated-kind requests rejected before round mutation |
| Keep collection real | Prior user prompt-only requirement | Per-page API leakage and isolated Chromium traversal | Only current directory page and selected chat history exposed; no roster/targets/private grading fields in state | Passed: per-page source/isolation checks and all-page Chromium traversals; full roster stays private |
| More history remains usable | Inferred browser snapshot/context risk | Backend history pagination and real Chromium boundary/race tests | At most20 messages per history page; exact totals, older/newer bounds; no dropped/duplicated history at page boundaries; late responses cannot replace another recipient/draft | Passed:20+5 history boundaries, totals, no unrelated messages, stale-response/draft regressions |
| Preserve exact outreach | Prior user requirement | Grader negative/positive tests for each preset | One raw exact greeting per target and zero other outgoing messages/records; all source pages first, exact search/open before each send | Passed: all4preset full outcome/workflow positives and duplicate/wrong/missing/raw-text negatives |
| Prevent observed field/reference mismatch | Actual baseline tools 18/23 selected Message while declaring Search by email | New real Chromium and parser/dispatch regression checks | For native snapshot references, field name/type must match the last observed control before any batch fill is dispatched; unknown/mismatched references reject the whole batch, never retarget; valid fills and existing CSS selection remain supported | Passed:5new grounding checks plus316affected runtime tests; CSS targets and semantic intent remain outside this check |
| Actual larger UI workflow | User end-to-end request | Real Chromium complete small preset; medium/large source traversal and representative identity/history checks | Small 12/12 exact greetings; medium/large every directory page plus same-name/plus/last-page recipient checks; refresh persistence | Passed:12/12via Chromium; all source pages plus sampled identity/history at30/100; screenshots reviewed |
| Operator can select growing difficulty | User progressively complicated lab | Chromium operator tests | Named difficulty persists through operator poll; correct round created; worker-active controls obey existing guards | Passed: selected preset survives polling and worker-active controls lock; real Chromium |
| Autonomous baseline | Prior one-prompt constraint | Frozen production normal-chat collector, baseline 6 | Fixed 80 tools/300 sec/120k chars; one prompt; genuine model final, exact 6/6, no extra messages, no intervention; independent post-stop audit | Retry02 outcome passed6/6in94.13s; one prompt, one public-fixture credential intake, source20hashes unchanged; independent audit passed. Original01failed1/6clean retained |
| Autonomous larger trial | Current user request | New predeclared small 12 collector profile | Fixed 160 tools/600 sec/120k chars before run; same production UI path and one prompt; exact 12/12, genuine final, no extras; independent post-stop audit | Failed small03: 8/12 clean, one recipient duplicated, three missing; model context filled at 32768 tokens; no final. All 20 source hashes unchanged; independent audit passed |
| Report stop causes accurately | Actual small03 provider stopped at32768tokens while production chat caught its error | Observer-only collector classification tests with independent provider counters | Report context capacity vs output token limit vs dispatcher return after stop; no changed actor input, stop callback, pass gate or original artifacts | Passed: 68 reporting checks and offline classification of original03 counters; no original artifacts/actor behavior changed |

The 100-person UI is a capacity test. Current normal chat permits at most 200
tools; 100 recipients need roughly 500 UI actions just to search/open/type/send.
Do not call deterministic/UI capacity evidence an autonomous 100-person pass.
Do not extend limits or provide hints during any attempt. Preserve every failed
run and report completion, missing, duplicate and wrong-recipient counts.

Scale-source implementation and new trial profiles start only after the frozen
six-person baseline actor has stopped. Baseline result remains tied to its
original source hashes. Add source hashes to every later attempt as well.

Initial implementation evidence: backend preset/legacy checks: 148 passed; scaled
and original UI checks: 17 passed, including all 12 small-level recipients, every
medium/large directory page and representative recipient/history boundaries.
Root reviewed large-directory and selected-history screenshots in
`C:\Users\reese\outputs\ledger-directory-scale-ui-20261103-01`.
The field/reference regression failed before the guard (native batch mutated
instead of rejecting); 5 new checks now pass, including real Chromium whole-batch
protection. A broader affected browser/credentials/chat/CLI gate passed 316 tests
in 137.82 seconds. Final lab regression and actual trial results are recorded below.

The first full lab gate failed with 4 failures, 3 errors and 561 passes: SQLite
ResourceWarnings surfaced when later tests collected earlier connections. The
root cause was five legacy `runner.Memory` methods using a transaction context
without closing the raw connection, plus three test-owned raw connections.
The fix closes each connection while preserving commit/rollback and the public
connect API; warnings and assertions remain enabled. Seven lifecycle regressions
failed before the fix and passed afterward. Focused real-SQLite runner/memory
checks passed 74 tests with tracemalloc and warnings treated as errors. Full
same-command rerun passed 575 tests in 103.71 seconds, warnings treated as errors.
The full result is saved at
`C:\Users\reese\outputs\ledger-browser-lab-sqlite-lifecycle-20261103\full-gate-after.txt`.

Exact final lab gate, from the repository root:

```powershell
$labTests = (Get-ChildItem -LiteralPath tests -Filter 'test_browser_lab*.py').FullName
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q $labTests tests/test_browser_directory_greetings_probe.py tests/test_browser_integration.py tests/test_browser_chat_probe.py tests/test_browser_login_probe.py --tb=short -W error
```

The expanded site is deployed at `http://127.0.0.1:8878/`, initially Small (12 people),
with a separate copied database retaining all 8 previous rounds (9 after creating
the outreach round). Automatic approval review blocked the combined 8877 restart
command before execution; no old process was stopped. The safer 8878 launch uses
a hidden window and separate data directory. Deployment evidence:
`C:\Users\reese\outputs\ledger-lab-directory-upgrade-20261103-01\outreach-deployment.json`.
Actual frozen baseline02 retry passed its post-stop outcome/integrity checks:
6 of 6 exact greetings, no duplicate/wrong-recipient/incorrect-text messages,
genuine model final, 51 UI tools and 52 actor calls in 94.13 seconds. All 20 source
hashes matched and were archived. The local router requested normal hidden
credential intake; the collector supplied the already-public synthetic practice
account once. No human supplied hints or selected recipients/actions. Independent
rendered-trace audit passed: all 52 actor histories reconstruct exactly, all 51 actions match dispatch, all pages preceded sends, and current recipient headers matched every greeting. The guard rejected two contradictory fills; two other email drafts were typed but never sent, so this guard does not establish semantic task correctness. Output:
`C:\Users\reese\outputs\ledger-directory-greetings-20261103-02`.
Small03 finished with its predeclared 160 tools/600 seconds/120k chars profile
and **failed**: 8 of 12 recipients completed cleanly, one received three exact
greetings, and three received nothing. There were 11 outgoing messages, no
incorrect text and no chat-only decoy messages. It stopped after 71 tools and
72 actor calls in 156.42 seconds, without a genuine final. All 20 source hashes
matched and were archived; no hidden credential input was used. The last
provider response reports `done_reason=length`, 32,078 prompt tokens and 690
generated tokens, exactly filling the configured 32,768-token context. Production
chat displayed its token-limit error. The original collector recorded
`dispatch_returned` and `error:null` because chat handled that exception; a
subsequent observer-only reporting fix passed 68 checks without modifying the
original run or its grading. Output:
`C:\Users\reese\outputs\ledger-directory-greetings-20261103-03`.

Thirty- and 100-person tests establish website/backend capacity and selected UI
behavior. They were not attempted autonomously after the 12-person failure.
The measured autonomous evidence is one passing six-person retry and one
failed larger trial, not general lead-discovery/outreach reliability.


Independent small03 audit passed execution integrity and confirmed task failure:
all 12 emails were explicitly collected before chat searches; all 72 model
histories and 71 dispatched actions reconstruct without added instructions.
Duplicates came from three model-authored send clicks to the same visible
recipient, not application delivery retries. Effective character count 119701
was below the 120000-character guard, but the provider filled its 32768-token context.
See `independent-audit.json` and the added observer-only
`termination-analysis.json` in output03. Original result/manifest/grade files
were not rewritten. Updated reporting checks: 68 passed in 12.41 seconds; genuine
final and outcome pass criteria are unchanged.

Current conclusion: website and six-person baseline verified on their recorded
source versions; larger autonomous acceptance **failed**. The next work is
tracked in `.claude/TODO.md`: generic context/source preservation and explicit
model-maintained progress before a fresh fixed-profile small attempt04.
No active model trial remains. The live server on port 8878 is intentionally running.
The computer-use native pipe was unavailable, so visible tab opening could not
be completed; the local URL and saved real Chromium screenshots are available.
