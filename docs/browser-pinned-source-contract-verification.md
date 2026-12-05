# Pending source argument contract

SMALL15 selected the correct saved source but omitted checkpoint_id on all six
reads, so none could satisfy the exact pinned readback. This bounded change makes
that existing readback requirement explicit in the offered schema and runtime.
No checkpoint/source/offset is selected or inserted by the host. Normal current
and canonical source reads outside pending-source recovery remain unchanged.

| Requirement / risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Explicit current checkpoint and remaining selected source | SMALL15 saved failure and parent contract | New tests/test_browser_pinned_source_contract.py | Required checkpoint_id/current enum and source_id/remaining enum in native/JSON schemas; runtime rejects wrong/missing IDs before notebook access | Passed: affected-final-object.xml |
| Raw only, without inserting optional view | Existing raw pin coverage contract | Omitted/raw/canonical and backend argument capture | Omitted remains omitted; explicit raw allowed if caller permits; canonical rejected only while source pins remain | Passed: affected-final-object.xml |
| Caller constraints remain conjunctive | Existing caller-owned schemas, reviewer preflight | enum/const/False/additionalProperties/$ref/allOf and required-view tests | No input mutation/widening; obvious exclusions yield empty reader menu, optional forbidden view can still be omitted | Passed: affected-final-object.xml |
| Phase arguments are objects even for permissive caller roots | Self-review and independent review | True/typeless/object-array union/nonobject/allOf type cases | Whole phase object constraint is applied without widening caller types; impossible object types omit reader | Passed: affected-final-object.xml |
| Completed source cannot be reused through stale menu | Current pending maps | Two-source completion, older valid checkpoint, stale bound schema/direct calls, caller subset depletion | Completed source disappears immediately and rejects before backend or metadata lookup; caller subset never expands | Passed: affected-final-object.xml |
| Actual native/JSON flow preserves exact arguments and credit | Existing LocalOllama/Agent/SQLite contract | Scripted HTTP responses through actual preparation/decoding/controller/notebook | Model writes exact args; partial read gated; complete raw pin read resumes UI; no argument repair | Passed: affected-final-object.xml |
| Mixed records and normal source API unchanged | Existing source/record contracts | Mixed current record read, outside-phase current/canonical reads, clear/corruption cases and affected suites | Record-read semantics, preserved pins after clear, raw hashes/overlap/full coverage unchanged | Passed: affected-final-object.xml |

Tests run from C:/Users/reese/gats-coder with
C:/Users/reese/miniconda3/python.exe -B -m pytest -q --tb=short -W error.
Evidence goes only to NEW outputs/ledger-pinned-source-contract-20261104-01.
No inference, sampler/budget changes, quotas, auto reads, grading or old-output
edits are part of this work. The existing trusted empty-menu hook returns an
explicit incomplete host result when caller restrictions forbid the pending read.

## Execution evidence

- `fail-before.xml`: **17 failed, 3 passed**, 1.97s, before runtime changes. The
  failures expose unpinned/current/obsolete reads, missing phase schema constraints,
  caller exclusions and native/JSON declaration mismatch. Three positive caller
  compatibility cases already passed and remain unchanged.
- `first-after.xml`: **20 passed**, 0.67s. Initial focused phase implementation.
- Reviewer-requested coverage added: old valid checkpoint using the same saved
  source must reject before metadata lookup; caller's completed-only source subset
  must not expand; clear preserves ordered explicit choices without a read; corrupt
  persisted archive leaves all pending pins and already-read coverage unchanged.
- `affected-first.xml`: **322 passed, 1 failed**, 7.68s. The one existing test
  expected two unpinned reads after commit to succeed without credit. It now asserts
  earlier rejection, retaining its successful precommit current read and every
  subsequent wrong-source, canonical, partial, complete and UI-gating assertion.
- `affected-final.xml`: **323 passed**, 6.94s, before object-schema review correction.
- Self-review and independent review identified the same whole-schema boundary:
  `properties`/`required` alone do not exclude scalar or array values when the caller
  supplies True, no root type, or a union. Direct runtime already rejected these,
  but the offered schema did not agree. `object-schema-fail-before.xml`: **5 failed**,
  24 deselected, 0.41s. Projection now explicitly conjoins object type and omits
  obvious non-object caller types, including conjunctive allOf type restrictions.
- `affected-final-object.xml`: **328 passed**, no failures/errors/skips, **7.15s**,
  warnings treated as errors. Includes all **29 new focused cases**.

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_pinned_source_contract.py tests/test_browser_source_controller.py tests/test_browser_provider_recovery.py tests/test_browser_work_references.py tests/test_browser_checkpoint_records.py tests/test_browser_memory_phase.py tests/test_browser_source_checkpoint.py tests/test_browser_context.py tests/test_browser_source_context.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-pinned-source-contract-20261104-01\affected-final-object.xml
```

Projection checks finite field choices and conjunctions for obvious exclusion;
it retains arbitrary other caller combinations rather than solving general schema
satisfiability. Runtime enforces current pending identities independently of stale
bound menus before any notebook lookup. Actual source lookup/receipt/hash/page
coverage still happens through the existing notebook. Passing this deterministic
software gate does not establish real model task completion.
