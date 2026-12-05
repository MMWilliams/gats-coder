# Browser notebook reference contracts — 2026-11-04

The failed SMALL09 run supplied the task scope as `checkpoint_id` 146 times,
despite creating no checkpoint. This change makes reference namespaces explicit
without inventing a checkpoint, choosing records, repairing arguments, or using
private grading. Original runtime only; frozen04 and all actual trial outputs
remain immutable. No model trial is part of these software checks.

## Pre-change verification matrix

| Requirement / risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Bounded same-scope checkpoint metadata, paging, lazy reads | Parent API contract; SMALL09 namespace failure | `python -B -m pytest -q tests/test_browser_work_references.py` | Empty reads create no archive; at most20 page IDs plus explicit pending ID; every older receipt reachable; no notes, keys, status or facts returned | 32 focused checks pass; final combined gate below |
| Exact invalid reference classification, no aliases or leakage | Parent privacy and primitive compatibility contract | Same focused file | ValueError-compatible typed errors distinguish scope from missing ID, never echo private input or select replacement; current reads unchanged | Focused checks pass |
| Narrow caller-owned schemas in native and JSON mode | Existing supported JSON schema compiler and caller capability boundary | Same focused file plus `tests/test_browser_json_contract.py tests/test_browser_json_replay.py` | Local refs resolve; original const/enum/required/additionalProperties constraints preserved; unavailable checkpoint argument forbidden; paged IDs usable | Focused checks pass; independent read-only review found no remaining blocker |
| Phase/readback/retirement integrity | Existing checkpoint records and memory phase contracts | `tests/test_browser_checkpoint_records.py tests/test_browser_memory_phase.py tests/test_browser_work_integration.py tests/test_browser_context.py` | Pending ID remains offered; only read/source allowed while pending; exact hashes still required; mixed bookmarks do not retire history | Existing phase/pin checks and real Chromium integration passed; final combined gate below |
| Repeated deterministic local reference failures are bounded | SMALL09 identical missing-reference loop; parent explicitly excludes general poll bans | New focused scripted-agent tests | Only exact typed invalid-reference forms under unchanged catalogue/phase count; no argument repair; responses remain complete; successful reads/polls/timeouts and integrity errors excluded | Parent approved policy; loop regression failed before and passes after |
| Real storage/privacy/browser regressions | Existing established gates | `tests/test_browser_work.py tests/test_browser_evidence_recovery.py tests/test_browser_work_integration.py` | SQLite source/pin tampering rejected; Chromium integration runs without skips where installed | Real Chromium/client/SQLite integration passed native and JSON; final combined gate below |

Commands run from `C:/Users/reese/gats-coder` with
`C:/Users/reese/miniconda3/python.exe -B`; result XML is written only to new
`C:/Users/reese/outputs/ledger-work-references-20261104-01`.

## Public API planned before implementation

`WorkNotebook.checkpoint_references(offset=0, limit=20,
include_checkpoint_id=None)` lists existing selected-revision receipts in newest
save order. The optional included ID is a host-selected pending reference only;
the model tool `work_checkpoints(offset, limit)` cannot supply it. Response fields
are kind, checkpoint_ids, offset, next_offset, has_more, total, catalog_version,
and included_checkpoint_id. No archive is initialized by metadata reads. Legacy
receipts without revision manifests remain readable by the existing receipt API,
but are not offered as historical record snapshots.

`WorkReferenceError(ValueError)` carries bounded structured metadata describing
the invalid reference kind and recovery operations. Metadata never substitutes a
reference, selects a record, or certifies factual progress. Runtime source and
revision validation remains authoritative after a stale menu or peer update.

## Implemented reference and recovery contract

The ordinary work_read schema omits unavailable checkpoint_id and exposes a plain
bounded enum when IDs exist. Caller-owned restrictions are narrowed on copies;
local schema references are resolved before property changes. Extra-property
schemas explicitly prohibit unavailable checkpoint_id. The Agent binds the same
reference schema inside Browser.call for native enforcement, so rejected native
attempts still pass through the normal wrapper dispatch log. This patch does not
add general native argument enforcement or change probe/grader accounting.

A successful explicit work_checkpoints call retains its exact returned bounded
IDs for the active page. Peer appends cannot silently replace that page between
receipt and the next menu. Pending checkpoint ID is included even off-page.
Every historical record read still checks current scoped receipt, revision hash,
source and field integrity. Cached metadata never authorizes missing/corrupt data.

Only typed WorkReferenceError failures count. Three consecutive identical
arguments under the same catalogue and memory phase stop at the next tool-menu
boundary with WorkReferenceLoopError, after every response in the previous batch.
For checkpoint_not_offered, the bound offered-ID tuple also belongs to the
identity. A successful explicit work_read or work_checkpoints resets the counter;
ordinary polls, timeouts, unrelated errors and source-integrity failures do not
increment it. A later explicit user/host ask resets only this error counter,
preserving the notebook, selected catalogue page, pending pins and phase. No
model-facing reset exists, and no task completion or factual answer is inferred.

## Evidence and review

- Before implementation, all11 new initial regressions failed on the original
  source: `fail-before.xml`, exit1, 0.83s. This includes the actual erroneous
  namespace behavior and missing dynamic contract, not just new API discovery.
- The exact repeated-loop regression also failed against the immutable prior
  runtime04 imported read-only with Python `-B`: it made ten unchanged attempts
  and did not raise the required bounded stop. `loop-fail-before.xml`, exit1,
  0.18s. No frozen files, models or historical grades were changed.
- `reference-integration.xml`: 41passed, 17.58s, exit0, before the final peer-race
  and successful-recovery regressions. Includes real Chromium and SQLite plus
  actual LocalOllama native/JSON encoding with a scripted provider; no inference.
- Independent read-only reviewer checked caller-schema implication across190
  combinations and found the page-result/next-bind race. The fix and regression
  were reviewed again; no remaining material blocker was reported.
- The first expanded gate executed443checks: 441pass, 2fail, 140.90s. One old
  exact four-tool roster assertion was changed to the authorized five-tool
  contract. The other exposed needless notebook initialization for a UI-only
  primitive adapter; menu projection now avoids it. `final-fixes.xml` reran both
  failures plus all32 new reference checks: 34passed, 1.78s, exit0.
- One preliminary command used a nonexistent diagnostic filename and ran zero
  tests; `final-gate.xml` is preserved as that command error, not passing evidence.

Final combined command (PowerShell, working directory above):

```powershell
C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_work_references.py tests/test_browser_memory_phase.py tests/test_browser_checkpoint_records.py tests/test_browser_evidence_recovery.py tests/test_browser_work_integration.py tests/test_browser_context.py tests/test_browser_work.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py tests/test_browser_transport.py tests/test_browser_json_history_diagnostic.py tests/test_browser.py tests/test_browser_credentials.py tests/test_browser_login.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-work-references-20261104-01/final-gate-03.xml
```

Final combined gate: **443 passed, zero failures/errors/skips, exit0, 140.90s**,
recorded in `final-gate-03.xml`. This verifies the scoped software reference
contract. Software checks do not establish autonomous SMALL task success; that
still requires a new frozen, uncoached model trial and independent post-stop
audit. All prior failed actual outputs remain unchanged. Implementation is frozen
after this gate; no model or grade was invoked by this change owner.
