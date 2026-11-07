# JSON assistant replay verification

This matrix precedes the runtime change and its independent tests. The source
requirement is `.claude/HANDOFF.md`, next steps 1–3: preserve known JSON-origin
assistant decisions in JSON wire history without changing native history,
action selection, tool data, task prompts or provider-owned reasoning.
The completed codec diagnostic compared one frozen transition under seeds
7/17/41: JSON history selected the next tool 3/3 times, while native-form history
returned progress answers 3/3 times. This supports testing the representation
boundary; it is not evidence of autonomous task completion.

| Requirement or risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Actual JSON tool → dispatch → tool result → next JSON request retains original model JSON. | Observed codec mismatch and HANDOFF step 2. | `test_json_action_replays_exact_provider_content_through_agent` | Outgoing assistant content equals original JSON byte-for-byte, including Unicode, whitespace and escapes; no native `tool_calls` or internal fields on the JSON wire. | Pass |
| Preserve model-owned thinking and the existing detected Jinja compatibility prefix. | Prior render-only proof and installed template compatibility contract. | Same parametrized test with/without thinking and with/without Jinja compatibility. | Exact original thinking remains; prefix applied once, before original JSON. | Pass |
| Preserve one user task, tool result role/data and stored history. | User's no-live-help requirement and native transcript contract. | Same agent test. | Exactly one unchanged user prompt; exact tool result; no mutation of retained canonical history while building requests. | Pass |
| Do not infer JSON provenance from arbitrary native, mixed or batched records. | HANDOFF step 2 and existing native tool API. | Native/mixed/batched history tests. | Native messages, IDs and batched calls remain unchanged in both transports; only known JSON messages use raw JSON in JSON mode. | Pass |
| Internal provenance never reaches provider; native mode keeps canonical dispatch representation. | Internal/wire separation invariant. | Known JSON replay in native mode and mixed-history tests. | Provider sees only canonical native message fields, with original native calls; no implementation metadata. | Pass |
| Final answers retain their original JSON representation on subsequent JSON turns without changing returned answer text. | Root's planned adapter contract. | Final replay test. | User receives answer text; subsequent provider history contains original final JSON. | Pass |
| Retaining raw and canonical forms must not double-charge the context limit. | HANDOFF step 3 resource-accounting risk. | Large JSON action context test. | A request within effective history budget reaches its second inference; over-budget history stops before inference. | Pass |
| A changed canonical action must not silently replay different raw action semantics. | Independent review: provenance/data-integrity invariant. | Generated message modified in arguments, name or batch. | Replay fails before any additional provider request. | Pass |
| Restoring raw content must retain the existing Jinja delimiter safeguard. | Existing `_message_history` contract and independent review. | JSON action value includes `</think>` with model-owned reasoning. | Initial decoded action remains exact; replay rejects ambiguity before a second inference. | Pass |

Run from `C:\Users\reese\gats-coder`:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_json_replay.py --tb=short
```

Tests replace only provider requests and the browser primitive implementation;
they exercise real `LocalOllama` decoding/history construction and `BrowserAgent`
dispatch. They do not call a model, operate a browser, grade tasks or establish
end-to-end acceptance. Root owns core implementation and broader gates.

Initial unchanged-runtime evidence: **6 failed, 5 passed in 0.28s**. Four failures
reproduced native-call replay instead of raw JSON across reasoning/template
variants; mixed-history JSON replay and final-envelope replay also failed.
Native/batched history and budget baseline checks passed. The two additional
review obligations above were added before the corresponding core safeguards.
Expanded unchanged-runtime result: **10 failed, 5 passed in 0.34s**; the three
canonical-action mutations and delimiter safeguard each reproduced their
expected failure.

Final independent CPU check after the core implementation and its finite/type
safeguards: **103 passed in 1.04s**, exit 0, no skips. This includes all 15 replay
cases plus existing transport, JSON contract and diagnostic checks:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_json_replay.py tests/test_browser_transport.py tests/test_browser_json_contract.py tests/test_browser_json_history_diagnostic.py --tb=short
```

The scoped software contract is verified. No inference or real browser task was
run by this verifier; broader gates and the fresh strict intake remain separate
acceptance obligations.

## Compatibility reasoning budget follow-up

This matrix was added after cohort 17 ended and before the budget fix. Completed
cohort 15 stopped at a 120,816-character proxy, while removing only the installed
template's ignored API `thinking` duplicate gives 88,319 characters. The last
actual prompt and generation used 22,919 + 256 tokens within the 32,768-token
context. These are evidence of double-counting in the character proxy, not an
exact conversion between characters and tokens. All prior failed attempts stay
failed. Cohort 17 saved its record/reply but reached an output token limit rather
than a clean final; that separate failure is not addressed by this budget fix.

| Requirement or risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Count compatibility-replayed reasoning once in the effective history estimate. | Completed cohort 15 accounting and render-only proof that this template ignores API `thinking`. | `test_reasoning_budget_counts_effective_history_once` with compatibility enabled and 8k budget. | A 5k reasoning string plus a small action/result reaches the second inference. | Pass |
| Keep the actual provider payload and canonical state unchanged. | Transport-only scope; prior reasoning replay contract. | Same loop plus `test_effective_context_omits_only_template_ignored_reasoning_duplicate`. | Outbound API thinking and exact content prefix remain present; canonical input unchanged; only context view omits the ignored duplicate. | Pass |
| Do not discard real reasoning from the budget. | Native-template contract and existing hard context bound. | Loop under compatibility on/off and 4k budget; native 8k case. | Both 4k cases stop after one inference; native 8k reaches two; native API reasoning still appears in its effective context. | Pass |

These CPU-only tests use the real JSON adapter and `BrowserAgent`, with stubbed
provider responses and one stub browser primitive. No model calls, token-budget
increase, automatic retries, action feedback or task grading is introduced.

Unchanged-runtime baseline: **2 failed, 19 passed in 0.48s**. Compatibility plus
an 8k budget incorrectly stopped after one inference; the effective-history
check confirmed the ignored API field was still duplicated. Both 4k stopping
checks, native reasoning counting, and the prior 15 replay regressions passed.

After the budget-only fix: **21 passed in 0.50s**, exit 0, no skips, using the
focused command above. The accounting correction is verified by CPU tests;
actual wire payloads and canonical histories remain unchanged. Fresh task
acceptance and the unrelated cohort 17 output-limit failure remain separate.

## Final scoped gate and actual trials

The full scoped command recorded in HANDOFF passed **671 tests in71.04s**,
exit0, no skips. Before the reasoning-budget correction, the corresponding
665-test gate passed in64.31s. No fixture, private grader or expected field
value was changed. Context accounting remains a character heuristic: it counts
effective history and declared tools, not the entire request or exact tokens.

Known validated JSON tool and final decisions retain their exact raw model
content privately. JSON wire construction restores it, checks it against the
canonical decision, removes native tool calls/private metadata, then applies
the existing thinking compatibility prefix. Native/mixed/batched records are
preserved. Nested action-looking answer strings are never executed.

Four new strict original-intake attempts under `C:\Users\reese\outputs`:

| Output | Actual result |
| --- | --- |
| ledger-browser-lab-json-history-20261103-14 |1decision/0tools/6.39s; final announces navigation; browser stays blank, replay path unexercised |
| ledger-browser-lab-json-history-20261103-15 |41tools/142.23s; one correct request/no reply, then form-control loop; character proxy stop |
| ledger-browser-lab-json-history-20261103-16 |47tools/94.71s; one request/reply, formal field grade failed,24 unsupported receipt-fact proposals, proxy stop |
| ledger-browser-lab-json-history-20261103-17 |38tools/147.27s; correct request/reply and2 exact incoming facts,10 unsupported receipt proposals; next response reaches8192output cap, no final |

15/16/17 were declared together before any of those three started in
`ledger-browser-json-replay-cohort-20261103-01.json`. Every result is retained.
Independent audits verify exact replay, action authorship, one post-run grade,
fixed profiles and20 frozen hashes. All three exercised JSON history; no native
tool-call replay or metadata leakage occurred. None clean-passed; total strict
attempts are now **22, zero clean**.17 passed the saved-data grade only.

Only after all four stopped was the ignored-reasoning budget duplicate removed.
This declared later helper-only delta reconstructs the earlier browser.py hash
exactly.15's old proxy120816 vs88319 single-counted characters is a genuine
accounting defect;17's distinct output cap is not fixed by it.

16's receipt was real UI output, absent from incoming source1. All24 memory
proposal failures had BOTH unsupported quotes and values; automatic quotation
would fix none. Customer-memory rejection is correct. A separate typed receipt
evidence path is a possible future feature, not an implemented solution.

## Separate normal Ledger worker test

After the671 gate, the existing normal worker ran all six original cases with
no human corrections or grade feedback. Output:
`C:\Users\reese\outputs\ledger-browser-lab-system-full-20261103-18`.
Its model is the same installed9B, but its existing direct-JSON engine uses
16k/4096 and built-in planning, helpers, guards and software completion. This is
a separate architecture, not a raw-model pass or an effect claimed for replay.

| Case | Grade / clean system result | Decisions | Seconds |
| --- | --- | --- | --- |
| Intake |PASS, one correct request/Riley reply |20 |70.98 |
| Lookup |PASS, one correct Jordan reply/no records |13 |38.82 |
| Correction |FAIL, no update/reply, timeout |43 |301.82 |
| Appointment |PASS, one booking/Jordan reply |45 |151.22 |
| Routing |PASS, one request/Sam West reply |14 |43.35 |
| Memory |PASS website flow, one request/Riley reply |15 |50.16 |

All five passes stop via `system_complete` after the model selects send_result;
there are no genuine model finals. Each case has a fresh browser/data/memory,
one post-run grade and20 frozen hashes. Helper expansion is disclosed in each
independent-audit.json. All five successful cases have zero duplicate replies.

Correction repeatedly rejects model-selected reply labels absent from that
candidate's field list. Its exact rejected plan already reaches the next model
request, but the error omits which labels are invalid/available. The next scoped
fix is structured validation diagnostics, preserving rejection and requiring
the model to revise its own candidate. Never auto-drop/add fields or parse
JSON-like strings stuffed into another field.

The memory website pass stores one exact customer_details paragraph directly;
it has no candidate review, explicit recall or independent historical retrieval.
The needed values remained in same-session source conversations. This does not
prove accurate retrieval after restart or across tasks. Earlier independent
8B memory1/3 results remain historical evidence, not a test of this new revision.

Overall task acceptance remains **failed verification**: normal worker5/6,
raw model0clean, independent cross-task memory accuracy still open. All bounded
jobs and independent audits finished before handoff.
