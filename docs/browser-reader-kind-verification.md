# Pending checkpoint reader kinds

This bounded change follows SMALL13's saved independent audit: a valid source-only
checkpoint was followed by 85 identical successful empty `work_read` calls. The
three raw source pins remained unread. This change restricts reader kinds from
the existing pending pin maps; it does not select IDs, offsets, facts, statuses,
summaries or model actions. Existing source integrity and coverage rules remain.

| Requirement / risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Source-only pending pins offer and admit only work_source; record-only only work_read | SMALL13 audit and current handoff | New reader-kind cases in test_browser_source_controller.py | Menus and direct Browser.call agree; wrong-kind calls fail before notebook access, even with nonempty unrelated data | Passed: affected-final-corrected.xml |
| Mixed selections narrow immediately as each kind completes | Exact existing pin maps | Both completion orders, two records plus two sources, and stale bound-menu cases | Both initially, then only remaining kind; stale wrong-kind calls fail inside Browser.call | Passed: affected-final-corrected.xml |
| Caller restrictions never widen | Existing caller-owned name/schema contract | Bound menu and Agent caller-name/schema exclusion cases | Caller input unchanged; wrong-kind/empty menu stays empty; forbidden required checkpoint or explicit False produces no reader | Passed: affected-final-corrected.xml |
| No empty-menu model completion when pending readback is known | Parent instruction, existing trusted Browser admission | New Agent empty-menu cases | Explicit host incomplete result before provider request; pins retained and no invented model final | Passed: affected-final-corrected.xml |
| Native/JSON flows preserve exact model argument and receipt protocols | Existing LocalOllama/BrowserAgent contracts | New actual preparation/decoding/Agent flow in both transports | Source-only declaration, partial read still gated, full pinned read resumes UI; no argument substitution | Passed: affected-final-corrected.xml |
| Empty sources cannot be registered; empty EOF cannot stand in for nonempty source coverage | Existing WorkNotebook.observe nonempty text and exact raw coverage contracts | Empty-source registration and existing EOF/overlap/hash cases | Empty raw registration rejects without archive; prior/partial/unpinned/corrupt reads cannot unlock | Passed: affected-final-corrected.xml |
| /clear, provider recovery, references and legacy source/record behavior remain intact | Existing affected suites | Source controller, provider recovery, checkpoint records, memory phase, reference and source notebook suites | Existing protections retained; only prior both-reader expectations updated for the new per-kind contract | Passed: affected-final-corrected.xml |

Before runtime changes, new regressions run on the frozen original source. Evidence
goes only to `C:/Users/reese/outputs/ledger-reader-kind-20261104-01`. Test command
uses `C:/Users/reese/miniconda3/python.exe -B -m pytest -q`, `--tb=short -W error`,
from `C:/Users/reese/gats-coder`. No inference, old trial edits, regrading, sampler
changes, new quotas or increased budgets are authorized by this change.

Implementation plan: derive one reader-name set from nonempty pending record and
source maps, intersect it in both menu paths, and enforce it inside Browser.call.
A trusted boolean readback hook lets BrowserAgent stop incomplete when the caller
permits no remaining reader; it cannot synthesize a needed tool or model answer.

## Executed evidence

- `fail-before.xml`: 13 failures before any runtime edit. Two exposed new test
  fixture assumptions: compiled JSON tool names use enum, not const, and the
  existing notebook rejects zero-character sources. Neither justified a runtime
  change; the assertions were corrected to preserve the actual public contracts.
- `fail-before-corrected.xml`: 12 failures, one positive compatibility pass,
  10 deselected, 0.82s, still before runtime edits. Failures expose wrong reader
  menus, irrelevant direct notebook access, stale mixed menus, caller exclusion,
  empty-menu model calls and native/JSON declarations.
- `multi-pin-fail-before.xml`: one failed, 23 deselected, 0.24s. Two source and
  two record pins demonstrate that each reader remains until all of its own pins
  complete, then disappears while the other kind remains.
- `first-after.xml`: 64 passed, seven failed, 5.68s. All new regressions passed;
  the seven old expectations admitted both readers or accepted an irrelevant
  empty reader. Updated only those expectations, preserving all subsequent
  coverage/hash/pin/authorization assertions.
- `affected-final.xml`: 297 passed, one failed, 6.18s. The remaining existing
  record-checkpoint test deliberately called work_source while only records were
  pending. It now asserts earlier rejection requiring work_read, keeps every
  later missing/unrelated/partial/final read and UI assertion, and strengthens the
  reader-menu subset assertion to exact work_read. Parent approved this exact
  expectation change after reviewing the captured failure.
- `false-schema-fail-before.xml`: one failed, two passed, 22 deselected, 0.32s.
  An explicitly False caller declaration still appeared nominally available.
  The reference projection now omits this impossible declaration, preserving
  the prohibition and allowing the same empty-menu incomplete path. No general
  schema satisfiability solver or caller-constraint replacement was added.
- `affected-final-corrected.xml`: **299 passed**, no failures/errors/skips,
  **6.18s**, warnings treated as errors. Includes all 15 new reader-kind cases.

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_source_controller.py tests/test_browser_provider_recovery.py tests/test_browser_work_references.py tests/test_browser_checkpoint_records.py tests/test_browser_memory_phase.py tests/test_browser_source_checkpoint.py tests/test_browser_context.py tests/test_browser_source_context.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-reader-kind-20261104-01\affected-final-corrected.xml
```

Native/JSON integration uses actual LocalOllama preparation, budget admission,
decoding, BrowserAgent and SQLite notebook with scripted HTTP responses. It is
control-plane verification, not a claim that a real model can finish the task.
An appropriate-kind read can still return an empty or partial view without
progress; the existing exact pins/coverage determine discharge. No new repetition
quota, automatic reader call, source/key alias or synthesized checkpoint exists.
