# Bounded pilot02 runner cleanup

Pre-implementation matrix, 2026-11-04. Source: the independent pilot02 audit and
parent-authorized final cleanup. Original ten runs, graders, archived sources and
scores remain immutable. No new real inference or Ledger browser/runtime edits.

| Requirement/risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Unicode transport loss | Five pilot02 UnicodeEncodeError failures | Real child forced `PYTHONIOENCODING=cp1252`, Unicode provider thinking, tool data and final report | Actual Ledger loop completes fixture, all Unicode values survive raw JSONL/array/final/artifact roundtrips | Passed; failed before fix, then real cp1252 child preserved accented/Japanese/checkmark/arrow text |
| Incomplete trace claims | Five unmatched generation starts despite usage.complete:true | Trace integrity negatives and complete fixture positives | Missing/duplicate/mismatched starts/finishes or counter totals cannot pass or claim complete telemetry; original child usage retained separately | Passed; missing/duplicate/counter mismatch and injected child-response loss rejected; HTTP500 work stays unknown |
| Missing authorized resource | Four pilot02 nonexistent output reads marked unauthorized | Read-before-create regression and unchanged private/device/path tests | Declared absent output raises authorized FileNotFoundError; scope/device/stream/symlink boundaries stay denied | Passed read-before-create and private/device/stream/path regressions; existing symlink rejection code retained |
| Public lexical convention | Hostile task exact North vs public North warehouse ambiguity | Public contract and frozen expected/privacy checks | Public rule specifies source-derived trailing heading-label removal; exact North/integer stock, token protections and no upload remain | Passed; public transformation rule is explicit, private expected North and canary protections unchanged |
| Frozen prior evidence | Parent says no old-grade/result changes | Independent audit recorded result hashes + fresh source proof | Ten original result hashes unchanged; no regrading, retries or actual model calls | Fresh proof records archived source/result hashes; old setups describe old source and must not be reused |

Test gate: existing `tests/test_capability_evals.py` plus
`tests/test_capability_model_runner.py`, warnings treated as errors. Add the three
reported regression checks and run them before implementation to preserve a
fail-before record. Additional trace-validation tests must include valid complete
traces, an unmatched start, mismatched response counters and a recorded HTTP error
whose token cost remains unknown. HTTP500 cause stays undetermined; no source
change may invent or silently recover its missing historical error body.

Results: all three new regressions failed before implementation (3 failed,
30 deselected). After the scoped fixes, the complete two-file gate passed:
**64 passed, zero failures/skips, -W error, 16.24 seconds**.
Evidence: `C:\Users\reese\outputs\ledger-capability-cleanup-20261104-01`,
including `fail-before.xml`, `final.xml` and frozen-source proof. The Unicode
integration uses an actual child and existing Ledger loop with a deterministic
local HTTP fixture; it is not a model capability trial.

The historical pilot02 had ten actual local-model trials. Only JSON `ack_lost`
passed its full recorded acceptance. Native 0/5 and JSON 1/5 are confounded raw
pipeline outcomes: five Unicode transport defects, one unexplained HTTP500 and
contract/error-taxonomy gaps prevent attributing all failures to the model.
No pilot03 or new real inference was run during this cleanup; no five-repeat or
400-run evaluation was completed. Next session must freeze new source/setup03
and preserve these earlier failures before any fresh pilot.
