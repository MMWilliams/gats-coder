# Shared exact field extraction

User request: fix the remaining accuracy gaps and retry with only the task
prompt, without intervention. The completed memory probe stored and retrieved
its model-selected strings exactly, but the model included a surrounding
sentence-final period in the address value. Keep the failed evidence and the
existing exact-value grader unchanged.

The smallest shared change is a common extraction contract for real Ledger
memory tools and the isolated probe, plus source-span/adjacent-text evidence
returned with stored facts. This does not infer a corrected value, trim
punctuation, introduce another model, or claim that literal provenance proves
semantic field correctness. Any model improvement requires a fresh frozen run.

| Requirement or risk | Source | Runnable check | Pass criterion | Status |
| --- | --- | --- | --- | --- |
| Requested field fragment excludes surrounding prose while meaningful punctuation remains | Failed probe address boundary; user accuracy request | Fresh `python -m experiments.browser_memory_recall --output NEW_DIRECTORY` after source freeze | Existing exact facts/answer/citation grader passes without feedback or changed expectations | Pending, root runs model |
| Shared behavior rather than probe-only instructions | User wants real Ledger memory improvement | `python -m pytest tests/test_browser_lab_extraction.py -q` and primitive-adapter integration tests | Browser worker, primitive adapter and probe import one identical contract | Passed shared-contract check; complete adapter checks run by root |
| Storage never rewrites meaningful periods, abbreviations, Unicode or sentence-valued preferences | Existing exact-memory contract | Extraction tests using real SQLite and reopen | Exact submitted values survive; source spans slice the immutable original to those same values | Passed |
| Provenance derives from actual source rather than model-supplied offsets | Existing citation invariant | Extraction invalid-quote/value and source-span tests | Unsupported values/quotes rejected; returned offsets reproduce exact literal values with actual adjacent context | Passed |
| Repeated spans and long sources do not fabricate unique locations or flood context | Inferred retrieval integrity/context risk | Extraction repeated-value and bounded-matches tests | Ambiguous occurrences remain explicit; output bounded with truncation indicated | Passed |
| Existing scope, correction, retrieval and probe protocol stay intact | Current memory tests and frozen benchmark protocol | `python -m pytest tests/test_browser_lab_extraction.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py tests/test_browser_memory_recall.py -q` | All applicable tests pass; no fixture or grader edits | Passed, 58 checks |

The source-span check is intentionally structural. The model must still decide
whether punctuation belongs to the requested field. A postal abbreviation may
retain its terminal period, and a sentence-valued delivery instruction may
retain its closing punctuation. An uncertain value should remain unresolved
instead of being silently normalized. No general semantic-reliability claim is
supported by component tests alone.

## Implementation and executed checks

`experiments/browser_lab/extraction.py` exports `EXTRACTION_CONTRACT` and
`describe_extraction(source_text, source_quote, value)`. The reliable browser
worker, primitive-only adapter and isolated probe use the identical contract.
Memory writes/retrieval return bounded exact Unicode-code-point spans and
adjacent source text with each fact. Span evidence is recomputed from the
immutable source; no database migration or alteration of stored strings is
needed. Repeated values are marked ambiguous rather than assigned a guessed
unique location. The isolated probe now hashes this shared dependency too.

From `C:\Users\reese\gats-coder`:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest tests/test_browser_lab_extraction.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py tests/test_browser_memory_recall.py -q --tb=short
```

The first run had 57 passes and one new fixture typo: the second literal in
`Earlier: West gate. Updated: West gate.` begins at code-point offset 29, not
28. Correcting that independently countable expectation retained the repeated
span and disambiguation assertions. The rerun passed all 58 checks in 8.49s.
No model call was made by these component tests and no existing fixture, grader,
or expected model answer changed.

## Actual model retry

`C:\Users\reese\outputs\ledger-browser-memory-recall-20261103-02` completed
after all browser runs stopped. The same model made two remember calls and done,
then a fresh conversation made one historical recall and answer. Zero tool
errors, one post-run grade and five unchanged source hashes.

**Acceptance failed again:** the address still includes its source sentence's
closing period; the preference is exact. The quote now includes the surrounding
clause and spans/context correctly show the chosen boundary, but the model did
not use that information to correct extraction. Persistence/retrieval preserved
the submitted values exactly with correct contact scope and citations. This is
a narrower success than exact model extraction. Do not claim the prompt or
metadata fix solved the semantic error, and do not weaken the grader.

## Model-owned review before commit, 2026-11-03

The second attempt showed that returning span context after committing does not
give the model a meaningful chance to correct the stored value. The next change
separates a candidate from a fact: model-facing `remember` proposes a value;
`commit_memory` requires the model's final literal value, field-fragment versus
sentence classification, punctuation-role judgment, and a brief reason. Only
that explicit commit creates a fact. Candidates and their review history persist
in a separate SQLite table. The low-level `MemoryStore.remember` API remains
available for legacy callers and fixture setup; it is not exposed as an
unreviewed write in the new model tool contract.

Tools remain statically available. No browser workflow or model completion is
gated: the model can finish with uncommitted candidates and the unchanged grader
will fail that attempt. No code chooses whether to keep punctuation, supplies an
expected answer, or performs a model call on behalf of the acting model.

| Requirement or risk | Source | Runnable check | Pass criterion | Initial result |
| --- | --- | --- | --- | --- |
| Reviewing only after commit reproduces the observed gap | Actual probe02; exact source span remained wrong | `python -m pytest tests/test_browser_memory_review.py -q` before implementation | A model-facing remember action leaves zero facts until explicit commit | Baseline failed as expected: remember immediately stored one fact; now passes |
| Model chooses final boundary; no punctuation cleanup | User request and prior failed proposal | New candidate/commit tests | Corrected field fragment and meaningful abbreviation/sentence punctuation are stored exactly as model selected | Passed, including an intentionally incorrect model classification preserved without auto-repair |
| Candidate remains separate and durable | Existing local persistence/task isolation requirements | Reopen SQLite candidate tests | Pending candidates survive but do not appear as retrieved facts; scope cannot be crossed | Passed |
| Commit is atomic and retry-safe | At-most-once data integrity invariant | Commit/retry/cancel tests | One fact for identical retries; changed payload/cancelled candidate/foreign scope rejected without partial writes | Passed, including concurrent commits and simulated SQLite update failure |
| Both candidate and final value cite the same observed source quote | Existing literal-provenance invariant | Unsupported-source/final-value tests | Fabricated or foreign values cannot be committed; reviewed metadata is explicitly model-authored | Passed |
| Static tools and unchanged acceptance | User requests autonomous prompt-only run | Probe protocol tests and fixture/grader source review | Remember, commit, cancel and done stay available; premature completion fails original grader; no feedback or expected values injected | Passed; fixture, seed setup and grader source hashes unchanged |
| Shared actual Ledger path | User request | Primitive adapter tests run by root plus shared-contract check | Actual adapter and isolated probe use the same candidate/commit APIs and contract | Shared-contract check passed; root owns adapter execution checks |
| Actual field extraction improves | User acceptance | New frozen model memory probe with same fixture/grader/budgets | Existing exact facts, retrieval, citations and isolation checks all pass | Pending; root schedules after source freeze |

### Candidate API and evidence

`MemoryStore.propose_fact(site, task_id, handle, key, value, source_id,
source_quote, supersedes=None)` returns a direct candidate record with
`candidate_id`, status, original exact value/quote, citation, and literal spans
with surrounding text. It writes only `browser_memory_candidates`. An identical
pending proposal reuses its candidate ID. Task checkpoints and facts remain
separate.

`commit_fact(site, task_id, handle, candidate_id, value, value_kind,
punctuation_role, reason)` returns a direct fact. The caller supplies its final
literal span, `field_fragment` or `sentence_text`, `none`, `part_of_value` or
`outside_value`, and a nonempty reason of at most 1000 characters. The latter
three fields are model-authored metadata. Software checks the enum/shape and
literal source support, not semantic correctness. The original candidate is
retained. Fact insertion and candidate completion share one transaction. An
identical retry returns the existing fact; altered retries are rejected.

`get_candidate(site, task_id, handle, candidate_id)` returns a direct scoped
candidate or None. `cancel_fact(site, task_id, handle, candidate_id, reason)`
preserves a cancelled candidate and creates no fact. A cancelled candidate cannot
later commit. Existing low-level `remember` behavior is preserved for legacy and
fixture callers. Reviewed facts expose model-authored review metadata after
SQLite reopen and retrieval; legacy facts are not falsely marked reviewed.

`MEMORY_REVIEW_CONTRACT`, `VALUE_KINDS`, and `PUNCTUATION_ROLES` are shared exports
in extraction.py. The isolated probe and actual primitive Ledger adapter use
this contract; the older immediate-write worker retains its original extraction
contract. No additional model, hidden reviewer, browser action, automatic source
selection, or expected answer is introduced. Probe proposals and commits are
reported separately. The historical `successful_remember_calls` counter is kept
for report compatibility and now counts successful commits, with that meaning
explicit in report attribution.

Before implementation, this command failed its single regression check because
the model-facing `remember` created a fact immediately:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest tests/test_browser_memory_review.py -q --tb=short
```

After implementation, from `C:\Users\reese\gats-coder`:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest tests/test_browser_memory_review.py tests/test_browser_memory_recall.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py tests/test_browser_lab_extraction.py -q --tb=short
```

**90 passed in 10.02s, exit 0**, with no model calls. The final rerun also asserts
the probe sends `truncate=false` and `shift=false`, matching the core transport's
no-silent-context-pruning contract. Scripted probe clients now
make explicit proposal and commit calls (five storing decisions instead of
three), preserving original scope/citation and post-stop grading assertions.
The probe budgets remain 12 decisions/90 seconds per phase, and all four store
actions remain available regardless of candidate state. Early done with pending
candidates is accepted as the model's choice and fails original acceptance.

Pre/post SHA256 of the exact original function source remained identical:

- fixture: `8c977b10bad2ec698be24fd77980ed12c5036b82db8d7a7eb6c02d1c28028586`
- prepare_store: `2687a6c11cb3fc28d86320d872af323f648547e57581d51c3f070e0bdb66e450`
- grade_probe: `93a26d8d3644c823efae3ddd76f77479dbcf275962e7ee393bf2f20e1ee76523`

The memory protocol is component-verified. Actual model field-boundary accuracy
remains unverified on this revision until the unchanged frozen probe runs. The
prior two actual probes remain failures and are preserved.

### Actual candidate-review probe03

`C:\Users\reese\outputs\ledger-browser-memory-recall-20261103-03` completed with
**failed acceptance**. The model made two proposals, two explicit commits and
done, followed by one historical recall and answer in the fresh conversation.
No tool errors occurred. The address retained the source sentence's final
period; the preference additionally included the separate instruction to keep
details with the exact handle. Both final values equal the model's proposals.
Its review reasons treated inclusion within a literal quotation as proof that
the text belonged to the requested field. The protocol enabled review but did
not improve this model's semantic extraction.

Independent read-only inspection verified exact UTF-8 preservation through
proposal, commit, SQLite, recall and answer; exact citation scopes and source
spans; no old values/source mappings in phase2 initial context; and no returned
foreign-site/contact evidence. Five runtime hashes matched the manifest,
fixture bytes matched probe02, and the original fixture/setup/grader function
hashes above were unchanged. The store reopened in the same process, not a new
OS process. `independent-audit.json` beside report.json records these findings.
The grader's citation flags depend on exact-value success, so their false values
here do not independently establish incorrect citations. The literal citations
were valid; both requested field values were semantically wrong.

### Separate unverified task notebook

The following strict browser attempt exposed a distinct provenance problem:
Ledger tried to cite incoming customer messages for its own generated receipt
ID. A small model-authored notebook now gives that information a separate home.
It does not claim to solve the extraction failure above.

`write_task_note(site, task_id, note)` replaces an exact note of 1–10000
characters and returns `{site, task_id, text, authored_by: "model", verified:
false, at}`. `read_task_note(site, task_id)` returns that record or None. The note
is stored under reserved `model_task_note` in the existing task-state table.
Atomic writes preserve ordinary checkpoint fields, and `save_task` preserves
the note. A caller can load/re-save an identical note but cannot change its
reserved metadata through checkpoint writes. Combined task-state size limits
are enforced transactionally. Notes never become sources, candidates or facts;
there is no automatic retrieval, action or completion decision.

The pre-change check failed because `write_task_note` did not exist. The compact
verification matrix is in `tests/test_browser_task_notes.py`; it covers exact
Unicode/restart behavior, site/task isolation, no promotion to evidence,
checkpoint coexistence, concurrent writes, reserved metadata, and rollback on
invalid or oversized writes. Final bounded command from repository root:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest tests/test_browser_task_notes.py tests/test_browser_lab_memory.py tests/test_browser_memory_review.py -q --tb=short
```

**71 passed in 5.09s, exit 0**, including 15 notebook checks. No model calls were
made. Actual autonomous notebook use and its effect on task completion require
a separate frozen browser attempt owned by the root runner.
