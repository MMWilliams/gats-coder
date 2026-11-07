# Accurate local browser memory

User requirement (2026-11-02): store data and retrieve it more accurately.
This continues the authorized browser-worker reliability fixes. All inference
and memory remain local. Original scenarios, grades and failed runs are retained.

| Requirement / risk | Source | Runnable check from repo root | Pass criterion | Status |
| --- | --- | --- | --- | --- |
| Exact values and citations survive restart | User request | `python -m pytest tests/test_browser_lab_memory.py -q` | Unicode, addresses, dates and IDs returned unchanged from reopened SQLite | Pending |
| Retrieve relevant older evidence | Observed last20 facts/last3 snapshots limit | Same memory tests | Relevant source beyond30 distractors found by query; omitted results reported | Pending |
| Separate identities and tasks | Same-name contacts in original failed routing run | Same memory tests and controller tests | No facts from another handle/site; current task separated from older tasks | Pending |
| Corrections and unsupported claims | Accuracy invariant | Same memory tests | Conflicting values visible, explicit later correction supersedes with citation, fabricated value rejected | Pending |
| Retain unresolved work | Smoke03 rejected plan forgotten after8 actions | `python -m pytest tests/test_browser_lab_reliable.py -q` | Candidate/error survive navigation and restart; only resolution clears them | Pending |
| Preserve existing update data | Review found unplanned valid edits could pass | `python -m pytest tests/test_browser_lab_guards.py -q` | First-observed unchanged fields cannot be silently overwritten | Pending |
| Browser behavior still works | Existing web contract | Documented scoped suite plus new memory tests | No regressions; real UI checks remain passing | Pending |
| Actual small-model use | User's end-to-end task | Fresh guarded intake and memory cases, then full suite if ready | Unchanged post-run grade and one reply; log actual memory usage separately | Pending |

Source-backed storage proves what a source said, not that the source is true.
Literal value validation prevents unsupported paraphrases becoming verified
facts; semantic extraction remains a model responsibility. Plans and pending
errors are stored as task state, never promoted to confirmed customer facts.

## Implemented and checked

`MemoryStore` stores immutable incoming message revisions with site, task,
contact, message ID and position. Facts cite a stored source and exact quote;
their literal values must occur in that quote. Conflicts remain explicit until
an explicit correction from a later source supersedes the earlier fact. Rereading
an old message does not refresh its order. Legacy note/archive tables remain
readable and are not silently converted into verified facts.

Retrieval ranks the requested field/value and source text rather than returning
only the most recent notes. It searches all matching stored records, bounds
returned previews and reports truncation. Full cited text is available through
`read_source`. The default `recall` is current-task scoped; `history=true` searches
earlier tasks for the same exact site/contact. Reading an explicit source ID can
also retrieve its older task, with provenance intact. Ranking is lexical, not
semantic embedding search.

The browser controller now derives task identity from the visible ROUND label,
archives individual incoming messages, exposes source IDs to the model, and
persists accepted plans and rejected candidates/errors separately from facts.
Unresolved errors survive more than eight navigation actions and a process
restart. A rejected revision blocks use of the older plan until corrected.
The update guard preserves first-observed fields outside the requested changes.

The model can select `reply_fields` to reuse exact planned values rather than
transcribing them into a second free-form list. Both the fields and any additional
reply facts remain model choices; private expected answers are never supplied.

Verified checks: **291 scoped web/browser/MCP/chat/CLI/memory tests passed in
37.06s**, no failures or skips. This includes 24 memory storage tests, two real
rendered-browser/SQLite restart tests, 52 controller tests, 45 guard tests and
eight evidence tests. Exact complete command is in `browser-lab-verification.md`.
The independent memory integration test exposed a cross-task conflict-metadata
leak; it was fixed while preserving the test's isolation assertions.

Rows above concerning exact persistence, relevance, separation, conflicts,
rejection recovery, unchanged update fields and software regressions have passed
their runnable checks. Actual small-model browser acceptance is separately
measured in the frozen intake+memory run
`C:\Users\reese\outputs\ledger-browser-lab-memory-retrieval-20261102-01`.

Restart limitation: previously observed save/delivery outcomes are retained as
historical evidence and block duplicate work. Automatic continuation of a saved
but unsent task still needs a UI revalidation flow; a saved checkpoint does not
by itself authorize a new write.

## Live evidence and final revision

First frozen pair completed: **0/2 clean passes**,135 decisions,two requests,
zero replies. Intake's exact saved fields passed. Memory's Notes field copied
a whole customer-details paragraph instead of only the delivery preference.
Four incoming messages were archived exactly with correct scope/citations;
the failure was model extraction. The model called remember/recall/read_source
zero times and created zero structured facts. Automatic archiving is not
model-directed memory use. Each case had one post-run grade and unchanged hashes.

Final revision adds exact send_result transport through existing guards,
pending-delivery persistence/reconciliation, runtime post-save edit blocks,
reference-cache persistence and clearer field extraction guidance.
**311 scoped tests passed in45.00s**,no failures/skips, superseding291 above.
The17 delivery regressions failed before implementation and passed afterward.
Exact final command is in browser-lab-verification.md.

Second fresh frozen pair:
`C:\Users\reese\outputs\ledger-browser-lab-memory-retrieval-20261102-02`.
Intake failed63decisions/time_limit with zero records/replies. Its plan matched
visible instructions, but it looped navigation/raw submit clicks after an
unobserved-wizard-fields rejection rather than retrying guarded submit. Two
sources were archived accurately; model memory calls remained zero. The memory
case was interrupted without a final result or grade. Preserve that incomplete
evidence; do not count it as passed. This memory scenario keeps earlier
messages visible, so it does not prove cross-round model recall after restart.

The earlier operator process stopped between sessions. It was relaunched on
localhost8877 during the continuation, and HTTP200 was verified. No continuous
worker has started this revision. Current work is in `.claude/HANDOFF.md`.

## Continuation acceptance plan

The second pair ended without a memory result: no process remained and no final
agent result or grade artifact was written. Cause unknown. Preserve it as an
interrupted case, never infer a pass or retrofit a grade into the old protocol.

| Observed defect | Check before another model run | Pass criterion |
| --- | --- | --- |
| Invalid click/type/submit combinations caused loops | action-contract tests plus harmless real Ollama schema probe | Only each action's currently legal target references can be generated |
| First plan lost earlier wizard-page evidence | guard/controller replay of rendered page1/page2 sequence | First intent/plan keeps observed values, rejects stale/mismatched/new-draft data |
| Mutation reply placeholders blocked progress | model-visible mutation plan schema and controller tests | Mutation replies select fields; future record ID cannot be requested as free text |
| Native select IDs omitted human item names | guard and delivery tests | Reply uses actual receipted display text for model-selected fields, not guessed names |
| Model task success | fresh frozen full six-case benchmark | Correct data, exactly one correct reply, explicit system_complete; one post-run grade |

These changes retain the task sources, private expectations and grader. Source
storage already passed exact-value checks; model extraction remains separately
measured. New run results must be reported alongside failures and interruptions.

## Workflow prerequisites and explicit memory retrieval

The first full comparison (`ledger-browser-lab-guarded-suite-20261102-01`)
exposed a planning bypass: intake edited fields and repeatedly switched wizard
pages without an accepted plan. Lookup passed; correction was interrupted and
the remaining cases were not started. Its artifacts remain unchanged, marked
as an incomplete comparison.

The controller now requires source scanning, intent and an accepted plan before
form edits or wizard progression. Login and reference inspection remain
available. A rejected revision also blocks raw edits until corrected; previously
only fill/submit/send were blocked. These phase requirements do not choose
customer values, task operation or recipient for the model.

A fresh intake smoke (`ledger-browser-lab-planning-smoke-20261102-01`) passed:
22 decisions, one exact record, one correct recipient reply, system_complete,
one post-run grade and unchanged source hashes. The subsequent combined software
suite passed **385 tests in 48.77s**, with no failures or skips. The exact command
is in `browser-lab-verification.md`. These are scoped results, not a claim that
the entire repository or every model task passes.

The next full comparison is
`C:\Users\reese\outputs\ledger-browser-lab-guarded-suite-20261102-02`.
It retains the six original scenarios, seeds and grader, with one fresh attempt
per case, 80 decisions/300 seconds, and 18 frozen source files. No model advice,
browser intervention or runtime changes occur during a case.

Completed result: **4/6 passed and 4/6 clean**, 206 model decisions. Each case
was graded once after it stopped; all 18 runtime hashes remained unchanged.
The model ran with the controller's workflow constraints, guarded submit/send
and batched UI tools; this is not raw-model autonomous browser operation.

| Case | Decisions | Result | Evidence |
| --- | --- | --- | --- |
| Intake | 18 | Clean pass | Exact record and one correct reply |
| Catalog lookup | 18 | Clean pass | Correct two item/stock/shelf results, one reply |
| Correction | 67 | Failed, time limit | Plan omitted requested Priority/Due date/Notes; 34 blocked submits, no mutation/reply |
| Appointment | 53 | Failed, time limit | Correct values filled; submit offered 11 times, model kept navigating and never submitted |
| Same-name routing | 35 | Clean pass | One correct record and reply to the requested handle |
| Earlier conversation details | 15 | Clean pass | Exact requested record and one reply |

All four successful cases ended via software `system_complete`. The failed
cases produced no replies or unwanted records. The browser run automatically
archived 14 incoming sources. It made three model-directed recall calls in
routing, no remember/read_source calls, and created no structured facts. The
memory-named browser case retained its earlier messages in visible history;
its pass does not establish recall after those messages disappear.
The memory case's reply also included extra model-selected customer fields sent
back to that same customer. The existing grader permits this; its clean pass
does not establish minimal disclosure or ideal reply selection.

The next controller fix should expose a side-effect-free submission readiness
check and current validation errors, suppress invalid submit choices, and make
recovery the explicit workflow stage. A model-authored plan revision or restoration
of unintended changes must be revalidated; never automatically authorize drift.
The appointment failure also needs a clear ready-to-submit state. These are
remaining fixes, not changes already made.

The isolated `experiments.browser_memory_recall` probe separately tests actual
model-directed storage and retrieval. Phase one must remember two literal facts
for sam.west with source citations. Phase two uses a new model conversation,
task and reopened SQLite connections, with no earlier source text, values or
source mappings in its initial input. The model must explicitly recall earlier
task history and answer with original citations. Same-name and foreign-site
decoys test isolation. This is a same-process reopened-store check, not an OS
process restart or browser-navigation benchmark. Its 15 scripted-client tests
pass; actual model results are recorded separately below.

Actual probe:
`C:\Users\reese\outputs\ledger-browser-memory-recall-20261103-01`.
The same local 9B model made two successful `remember` calls, then `done`.
The new conversation made one `recall(history=true)` and answered with the right
contact and original citation. Five total decisions, zero tool errors, one
post-run grade, all four source hashes unchanged.

**Exact-value acceptance failed.** The source expresses the address as a
sentence; the model stored its terminating period as part of the address.
SQLite and recall preserved that model-provided value exactly. The delivery
preference, accents, contact scope and retrieved citation were correct. This
is an extraction-boundary failure, not evidence of storage corruption or
cross-contact leakage. The grader's citation checks also depend on exact-value
success, so their false flags must not be misreported as fabricated citations.
Keep this failed artifact and exact expectations unchanged. Do not blindly
strip punctuation, since punctuation may belong to a legitimate field value.

Overall acceptance remains **failed verification**: software regression checks
pass, but correction, appointment and exact memory extraction still fail their
independent acceptance checks. Normal continuous-worker start/status/stop and
saved-but-unsent restart revalidation remain unverified on this revision.

## Stricter prompt-only continuation, 2026-11-03

The user required one prompt to Ledger with no help or intervention. The new
`experiments.browser_lab.prompt_only` entrypoint uses the actual Ledger
BrowserAgent with nine fixed individual browser/memory tools. It has no
plan/fill/reply macros, workflow hints added during a case, success callback or
grading feedback. It passively archives only messages currently displayed;
facts and retrieval require model calls. See `browser-prompt-only-verification.md`
for exact prompts, model settings and all three independently audited trials.

Final component suite: **439 passed in51.88s**, no failures/skips. Guarded
submission-readiness recovery is now implemented and tested; strict trials do
not receive those guarded-controller hints. Old saved failure traces reproduce
the expected drift rejection and ready appointment state without changing
authority. Shared exact extraction spans/context preserve all stored strings.

Actual strict outcomes: full six-case run3/6 saved-data passes,0/6 clean; revised
initial-prompt smoke1/2 saved-data passes,0/2 clean; observer-fix intake1/1 saved-
data pass,0/1 clean. Across nine attempts, none completed cleanly. Repetition,
unsupported success claims, wrong recipients and failure to stop remain. All
actions were model-authored, sources were frozen within each trial, and grading
occurred once after each attempt. No live corrective help was supplied.

The separate memory retry02 again remembered/recalled two facts with exact
persistence and correct citations, but failed exact extraction on the address's
extra period. Fresh conversation/reopened SQLite is within the same Python
process; it does not demonstrate OS-process restart or browser navigation.

The local operator HTTP service on8877 still returned200 after the trials.
No continuous worker is running. Broader autonomous browser acceptance remains
**failed verification**, despite passing software checks and intact execution
integrity. Preserve every failed trial.
