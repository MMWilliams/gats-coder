# Prompt-only Ledger acceptance

User requirement: fix the gaps, then send Ledger a prompt with no intervention
or help. Earlier guarded results used software fill/reply/completion helpers;
they cannot establish this stricter requirement.

| Requirement / risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Actual Ledger receives one task prompt | User request | `python -m pytest tests/test_browser_lab_prompt_only.py -q` | Real BrowserAgent.ask called once; one user task; subsequent messages are model/tool messages | Pending |
| No workflow or completion assistance | User request and previous controller helpers | Same tests + frozen run manifest/log audit | Fixed individual UI/memory tools only, no plan/fill/send macros, no success callback, no grader in model loop | Pending |
| Honest browser/memory access | Existing arena/provenance boundary | Same tests, real browser run | Only local arena UI mutations; exact incoming sources; explicit scoped memory calls | Pending |
| Repeated observations exhaust context without adding facts | BrowserAgent context limit and repeated rendered snapshots | `python -m pytest tests/test_browser.py tests/test_browser_lab_prompt_only.py -q` | Compact old control refs and duplicate page text only; retain every distinct source and current two snapshots | Pending |
| No corrective help or retries | User request | `python -m experiments.browser_lab.prompt_only --output NEW_DIRECTORY` | One untouched attempt per original six cases, fixed prompt/tool protocol/source hashes | Pending |
| Correct final work | Original independent grader | Same six-case run and post-run audit | Six grades only after model stops, correct saved data and one correct reply each, model chooses final answer | Pending |
| Accurate extraction after fresh conversation | Previous address-period failure | `python -m experiments.browser_memory_recall --output NEW_DIRECTORY` | Original exact expectations pass, scoped cited historical retrieval; no mid-run help | Pending |

The browser adapter exposes rendered observations and individual click/type/
select operations, plus local memory. Fixed read-only observation code assigns
fresh control references and source citations; it does not navigate, select task
facts or retrieve memory. Native input validity and factual tool errors remain
visible. The model decides which fields to edit, every save/send and when to
finish. Resource limits can stop a failed attempt but cannot declare success.

Runtime sources and prompts must be frozen before real trials. Test setup may
create the scenario; post-run collectors may grade and capture screenshots.
Neither may interact with the task while Ledger runs. A collector exit0 means
evidence was collected, not that the model passed.

## Executed software checks

The adapter's 19 tests plus 38 existing browser tests passed, including real
Chromium verification that two model-authored inputs can reuse references to
unchanged nodes, while a replaced node invalidates its former reference.

Full scoped command from the repository root:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py tests/test_web.py tests/test_browser_lab_reliable.py tests/test_browser_lab_evidence.py tests/test_browser_lab_guards.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py tests/test_browser_lab_delivery.py tests/test_browser_lab_actions.py tests/test_browser_lab_phases.py tests/test_browser_memory_recall.py tests/test_browser_lab_readiness.py tests/test_browser_lab_prompt_only.py tests/test_browser_lab_extraction.py --tb=short
```

Initial exit0: **439 passed in49.10s**, no failures/skips. Final rerun after the
observer change: **439 passed in51.88s**, no failures/skips. An earlier command named a
nonexistent test_browser_extraction.py and collected no tests; that command is
not counted as verification. The corrected filename is included above.

## Frozen real-model retry

Started `ledger-browser-lab-prompt-only-20261103-01` using the actual Ledger
BrowserAgent and primitive lab adapter. Source hashes cover20 files. Each fresh
case has one user prompt, 80 tool calls and300 seconds. Native Ledger model
settings are32,768 context tokens and8,192 output tokens; these differ from the
earlier guarded run's16,384/4,096 settings. Raw requests, responses and any native
parser fallback on the same model are logged. This is not an otherwise identical
configuration comparison with that earlier run.

Only displayed incoming messages are passively archived. Facts, historical
queries and source reads require explicit model tool calls. Context compaction
removes old targets/repeated page text while retaining distinct source facts;
it never selects an action or creates a customer fact. Model-authored batches
dispatch their individual calls in order, subject to current references and
the fixed budget. Completed outcomes follow.

First frozen suite completed: **6 cases,3 saved-grade passes,0 clean passes**.
Intake/correction ended with HTTP500 after repeated or unsupported replies;
appointment/routing saved correct work but hit output limits before a final
answer. Lookup returned a final answer after12 identical replies. Memory claimed
a nonexistent request and invented an ID. Independent audit found285 exact
model-authored primitive calls,50 outgoing messages/43 exact duplicates, no
schema-invalid actions or stale targets,20 unchanged hashes and6 post-run grades.
Execution integrity passed; task correctness failed. See independent-audit.json
beside the completed report for public-source semantic checks and attribution.

After that suite ended, the initial task prompt was revised to state generic
completion criteria: forms actually save records, observe the real saved ID,
reply once, verify the outgoing message, then return a final answer immediately.
It contains no scenario answers or grader values. The tool protocol, model,
individual tools, limits and source fixtures remain the same. A fresh intake/
lookup smoke will test this initial-prompt change; it is a new trial, not an
intervention in any existing attempt. Both must pass cleanly before another full
comparison is justified. Preserve the failed first suite unchanged.

The revised-prompt smoke completed **1/2 saved-grade passes,0/2 clean passes**.
Intake had correct saved fields but13 repeated replies and reached80 tools.
Lookup sent correct results repeatedly to Jordan and also to two unrequested
contacts. Its final answer cannot turn that failed recipient check into success.

A subsequent observation defect was found from completed logs: reading every
control's `validationMessage` exposed hypothetical errors for pristine empty
fields, including the emptied composer after successful delivery. These messages
were not currently displayed to a person. This is a rendering/measurement defect,
not evidence that removing it will fix autonomous action selection.

The new check uses an independent real browser form: initially empty required
input has native valid=false but no reported message; after an invalid
submit, its user-invalid message is exposed. Required/native-validity metadata
remain available. A fresh bounded intake run will test this observer change,
using the same revised prompt and no intervention. Initial protocol clarifies
that control constraints do not represent overall task completion.

Observer03 completed: correct record, but **0/1 clean passes**, seven identical
replies,80 tools and no model final. All32 fact writes were rejected for
unsupported citations; two explicit source reads succeeded. Independent review
confirmed that40 pristine-invalid observations suppressed the message and two
user-invalid observations exposed it, with no reporting inconsistencies.
The change worked, but it did not fix autonomous repetition/recovery.

`:user-invalid` is interaction state, not proof that a native validation popup is
currently visible. The historical flag name `validation_message_visible`
overstated that property. The next revision renames it `validation_user_invalid`
without changing the state it measures. Historical artifacts retain their names.

## Transport and reviewed-memory repair

The next revision preserves full model-owned assistant messages, including
thinking, and preserves tool roles/calls when serializing JSON output. Both
transports disallow server-side truncation/context shifting. Context accounting
includes model reasoning/tool definitions; only the latest actual browser
observations determine which old UI targets can be compacted. Memory results no
longer erase still-current controls. See `browser-transport-fix-verification.md`
for independent failure reproductions and official protocol sources.

Model-facing memory now has a durable candidate followed by an explicit model
commit or cancellation. A pending candidate is not a customer fact. The model
chooses the final literal value and records its own boundary/punctuation review;
the backend does not strip punctuation, select a value, use expected answers,
or invoke an outside reviewer. All eleven primitive/memory tools remain available
statically, with no browser workflow gating or software success termination.
An early model final answer remains possible and can fail the post-run checks.

New behavior must pass software checks and fresh model acceptance. Historical
zero-clean outcomes above remain unchanged; no claim of resolution is implied
by fixing these independently demonstrated transport/state defects.

## Original intake after transport repairs

Intake04 saved the correct record with no redundant update, but failed clean
completion: one unsolicited pre-save summary plus one correct confirmation,
then output-token exhaustion after29 decisions/39 tool calls. Its20 source hashes
matched; all actions were model-authored and grading followed termination.
Effective reasoning replay and current UI controls were verified. This avoids
the previous input-truncation fault but does not establish task success.

Five memory attempts used target='request-id' where the API expected a contact
handle. Source reads then guessed IDs for a generated receipt, which cannot be
supported by an incoming human quote. The next revision addresses that concrete
interface/namespace confusion rather than pretending those writes were valid.

| Requirement / risk | Source | Runnable check | Pass criterion |
| --- | --- | --- | --- |
| Distinguish contact identity from a field name or receipt | Intake04 failed calls | Primitive adapter tests and fresh frozen intake | Memory schemas name contact_handle explicitly, with source-ID provenance descriptions; model uses observed handles |
| Model-owned progress must not become verified customer facts | Receipt-memory loop and user accuracy request | test_browser_task_notes.py plus adapter test | Notes are explicitly unverified, scoped to site/task, persisted separately, and excluded from fact retrieval |
| Notes and ordinary checkpoints preserve each other | Existing shared task-state storage | Same note tests | Atomic writes and checkpoint saves preserve both namespaces; invalid overwrite/bounds fail without data loss |
| No live assistance or automatic completion | User requirement | Frozen model logs/audit | Static13tools, no notebook auto-read/action, model writes its own notes and chooses final response |

The initial task prompt now explicitly excludes unsolicited website progress
messages. This is a declared new trial after intake04 ended, not coaching during
an existing attempt. Native tool arguments use contact_handle for customer
memory; browser control arguments retain target. Generated IDs/progress can be
written to a separate unverified task note by the model. The backend does not
invent, verify or automatically consume that note.

Intake05 verified that the new interface enabled nine reviewed source-backed
fact commits. It saved one correct request and sent exactly one correct reply.
It then tried five times to cite its own outgoing confirmation as incoming
evidence, never selected the notebook, and filled the32,768-token context without
a final answer. This is a failed clean-completion gate, not a full-suite pass.

The next API repair makes rejected proposals return structured factual error
metadata: no candidate/fact was created, source IDs are immutable incoming
messages, and the separate notebook stores unverified model observations.
These are general, permanent API semantics, not a task-specific answer or an
outside instruction during a run. No automatic note write, action routing or
completion is performed. The regression submits an outgoing receipt quote and
requires no stored candidate/fact/note and no browser mutation. A fresh attempt
must measure whether Ledger actually recovers from that error itself.

Intake06 failed before reaching memory: it saved a record, then repeatedly
invented new text-field refs after stale-control errors and never delivered the
reply. Errors carried no fresh UI even though successful operations always did.
The next adapter fix returns the current rendered snapshot with a failed browser
operation, without retrying a mutation or choosing a target. Its independent
check submits an unavailable ref, requires an actual read/current controls and
unchanged task data, then lets the caller select its own valid control.

## Final continuation results

Final scoped software command (the earlier full command plus
test_browser_transport.py, test_browser_transport_diagnostic.py,
test_browser_memory_review.py, test_browser_task_notes.py and
test_browser_memory_native.py): **571 passed in59.75s**, no failures/skips.
No runtime edits followed that run. All outputs below have independent audits.

| Trial directory under C:\Users\reese\outputs | Declared mode | Result |
| --- | --- | --- |
| ledger-browser-lab-prompt-only-next-20261103-04 | Repaired native transport,9B,11tools | Correct request; two replies; wrong memory namespace; output limit, no model final |
| ledger-browser-lab-prompt-only-notes-20261103-05 | Explicit contact_handle + unverified notebook,13tools | Correct one record/reply and9fact commits; context filled, no model final |
| ledger-browser-lab-prompt-only-recovery-20261103-06 | Structured memory error contract | Correct record;30 invented stale control refs; no reply/final; memory error path unexercised |
| ledger-browser-lab-prompt-only-ui-recovery-20261103-07 | Fresh UI on failed browser operation | Correct one record/reply and9facts; context filled, no model final; UI error path unexercised |
| ledger-browser-lab-prompt-only-nonthinking-20261103-08 | Same9B, think=false/.7/.8 | Correct create then59 redundant updates; no reply;80-tool stop |
| ledger-browser-lab-model8b-20261103-10 | Installed uncensored8.2B, native thinking/.6/.95 | No request;2chat messages; fabricated ID; false model final |

All task mutations were model-authored; each trial kept its declared sources,
initial prompt and profile frozen, and grading occurred only after execution.
Source differences between directories are declared between-run changes.
Across the prior and current strict browser trials, **15 attempts,0 clean**.
Saved-data success and true model-issued completion remain distinct.

The smaller alternative was already installed: huihui_ai/qwen3-abliterated:8b,
local GGUF8.2B Q4_K_M with tools/thinking capability and a native Go template
that consumes `.Thinking`. No new download or remote inference was used.
Its [publisher card](https://ollama.com/huihui_ai/qwen3-abliterated:8b) identifies
it as an uncensored variant. Mixed content/tool-call template loss did not occur
in the actual8B trial; its failure was not attributed to that hypothetical issue.

### Separate normal-worker component

`ledger-browser-lab-system-smoke-20261103-09` passed intake: one correct record,
one correct reply, no duplicates,18 model decisions,63.9s. Ledger's existing
planning/guard/helper runtime expanded those decisions into22 browser mutations;
13 came from helper expansion. It stopped via software `system_complete`, not
a model final. It made no explicit memory calls and stored no structured facts.
All20 hashes matched, one post-run grade, no human corrections or grade feedback.

This is one guarded component pass. It is not a raw-model pass, six-case pass,
or exact memory-extraction pass. The user was asked which interpretation of
“no help” should govern the next test: built-in Ledger planning/safeguards or
raw model/basic tools. The question remains pending; no choice is assumed.

All **nine browser attempts** across these three separately frozen trials had
one initial task prompt and no live coaching, action intervention, success
callback or grading feedback. Their independent audits validate that integrity.
None completed cleanly. Do not combine saved-data passes with resource-limit
stops or duplicate/wrong-recipient replies into an autonomy success claim.
Overall browser acceptance remains **failed verification**. Further full-suite
reruns are unjustified until a fresh bounded case actually completes cleanly.

## Declared JSON profile continuation

The strict runner now offers `--json-tools`, chosen before preflight. It records
declared/effective transport and every actual request mode; unexpected native
fallback cannot receive a clean pass. All thirteen tools remain static, the
agent receives one initial prompt, and the original grade runs once after stop.

Three new original intake attempts all failed:

| Directory under C:\Users\reese\outputs | Result |
| --- | --- |
| ledger-browser-lab-json8b-20261103-11 |8tools/9decisions/23.65s; login/chat only, no record, two replies and invented ID; false final |
| ledger-browser-lab-json9b-20261103-12 |3tools/4decisions/16.84s; entered credentials then progress-as-final before Sign-in click |
| ledger-browser-lab-json9b-terminal-20261103-13 |3tools/4decisions/8.72s; after static terminal-answer clarification, final contains JSON click command as a string; no click |

All stayed in their fixed local JSON profile without schema errors, stale
targets, budget exhaustion or live intervention. The full20 source hashes
remained frozen during each run. The semantic decoder never unwraps final
answer strings into executable actions. The three new failures make **18 strict
attempts, zero clean completions**. Keep the previous normal-worker component
success separate. See `docs/browser-json-contract-verification.md` for tests,
the one successful memory probe and two failed holdouts.

The subsequent JSON-origin replay implementation and ignored-reasoning budget
fix passed671 scoped checks. Fresh strict14 and predeclared cohort15/16/17 still
had no clean completion;17 passed saved-data checks before its output cap.
Total strict attempts are now22. Exact replay was independently verified on
the exercised paths; residual loops are not silently repaired or stopped via
a grader. The separately tested normal worker passed5/6 with its own helpers
and software completion. Full current evidence is in
`docs/browser-json-replay-verification.md`.
