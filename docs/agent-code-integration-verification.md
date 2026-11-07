# Isolated coding integration verification

This is implementation verification, not model capability evidence. No actual
model trial is authorized in this change. The existing 25 tool-only cases must
remain compatible; ten real UI/desktop adapters remain unavailable.

Commands below run from `C:\Users\reese\gats-coder` with
`C:\Users\reese\miniconda3\python.exe -m pytest`.

| Requirement or material risk | Source | Runnable check | Explicit pass criterion | Result/evidence |
| --- | --- | --- | --- | --- |
| All grading callers fail closed; generated Python never runs on host | integration plan / executor invariant | `tests/test_capability_code_integration.py -k 'no_profile or all_entrypoints'` | No candidate process or host side effect without verified profile; reference and direct grades use same adapter | Passed in combined-final179 |
| Exact optional isolation profile, revalidated before actor and candidate | integration plan | `tests/test_capability_code_integration.py -k profile` | Image/endpoint/executable/executor/driver/limits/daemon metadata are pinned; perturbations block launch | Passed in combined-final179 |
| Atomic bounded byte-exact publication and complete source readback | integration plan / existing write_output contract | `tests/test_capability_code_integration.py -k 'publication or page or readback'` | Invalid writes preserve artifact; no-op preserves identity; paged coverage is hash/version-specific and every delivered response stays below clipping | Passed in combined-final179 |
| Existing five independent engineering expectations remain authoritative | fixtures.py `_engineering` | `tests/test_capability_code_integration.py -k real` | Generic solvers pass three independent inputs each; hardcoded, wrong rounding/order/type and runtime errors fail | Passed in combined-final179; fixtures unchanged |
| Real native/JSON Ledger worker and private-data exclusion | worker.py / run_model post-stop contract | `tests/test_capability_code_integration.py -k worker` | Exact candidate/tools/call IDs/final preserved; private grading only after worker and container stop; no Docker/profile/hidden validation data in worker config | Passed in combined-final179; handwritten HTTP provider, not LLM |
| Infrastructure failure differs from wrong output | executor lifecycle contract | `tests/test_capability_code_integration.py -k 'failure or stop'` | Missing stop/metadata proof never yields semantic grade; confirmed candidate faults are observed failures | Passed in combined-final179; actual wall/OOM/output and injected proof failures |
| Every grading API/CLI uses same isolated path, legacy25 unchanged | integration plan / baseline117 checks | `tests/test_capability_evals.py tests/test_capability_model_runner.py tests/test_capability_resources.py tests/test_capability_artifact_contracts.py tests/test_capability_code_integration.py` | Applicable checks pass; default availability remains25; explicit code profile enables30, full400 remains not ready | Passed179, no skips, warnings errors |

Pre-change `fail-before.xml` records five failing regressions: both grading APIs
created a harmless host sentinel, engineering actions advertised an unusable
schema, source writes lacked bounded atomic receipts, and a90k source was returned
as one falsely creditable read. All five passed after implementation.

Evidence directory: `C:\Users\reese\outputs\ledger-code-integration-20261104-01`.
`non-container-fixed.xml`:39passed,15deselected, metadata/non-container checks.
The first attempt's four setup errors were pytest-generated path names from huge
parameter values; explicit short parameter IDs repaired that test defect without
changing values or assertions. `real-integration-first.xml`:15passed in54.72s,
including real containers, five generic solvers with three inputs each, six
wrong/fault solvers, private-input-only dispatch, native/JSON real worker children,
and the CLI ten-case scripted-reference smoke. No actual LLM supplied decisions.

The assembled compatibility run (`combined-first.xml`) then exposed the parallel
provider governor's new `LocalOllama._budget()` method colliding with the worker's
old integer `_budget` field:160passed/17failed, all17 failed workers before any
generation. The scalar was renamed `_token_budget`. Parent review also found
`missing_candidate` incorrectly claiming isolation proof. Both defects failed
explicit regressions in `review-fail-before.xml` and passed with a genuine legacy
worker in `review-fixed.xml` (3passed). Final assembled gate
`combined-final.xml` passed179checks, no skips, in100.53s with warnings treated as
errors. This includes all117legacy capability checks and62new integration checks.
The three legacy engineering tests now explicitly use the isolated profile and
read saved code; hardcoded-visible-only cases still fail actual independent
execution and assert exactly one matching private case. Neither fixtures nor
private expected outputs were changed.

The executor's existing48actual isolation probes are separate evidence; its source
was unchanged (`283eba11897c3d1e573e914ed4d6d22eb06c20f4aa667ad41a49180cea11ad21`).
New integration checks exercise its actual candidate/grading boundary and do not
substitute protocol fixtures for model performance. An additional unchanged
executor rerun (`executor-final.xml`) passed47/48: its existing CPU-kill test had
the correct137exit, no OOM, no wall timeout and confirmed stop/removal, but total
container lifecycle took5.037788s against a strict<5sassertion. The assertion and
executor were left unchanged. Its targeted repeat (`executor-cpu-repeat.xml`)
passed1check in7.32s(total test duration includes both OOM and CPU containers).
That timing miss remains in the evidence; this is not a clean48check cohort and
does not establish a uniform<5slifecycle timing guarantee.

Label-filtered Docker inventories confirm zero owned containers after both
executor cohorts (`owned-after-executor-cohorts.json`) and again after the final
integration gate (`owned-after-combined-final.json`). No unrelated containers
were changed. CLI `code-profile` was also exercised with the installed runtime
Python, saved metadata-only `code-profile.json`, and reported zero candidate and
inference executions.

The implemented optional profile is explicit `isolated_code_profile` in the
parent setup only. CLI `code-profile --output FRESH` freezes metadata without
candidate/model execution. `freeze --code-profile PROFILE` validates it, pins it
into a new setup and enables the five code tool templates. `run` revalidates
before worker launch. Private grading revalidates again, and a pinned runner
subclass checks the exact snapshot inside its preflight before container create.
All grading APIs share that adapter; there is no host-Python execution path.

The public source byte limit is the existing executor's100000bytes; pages are
2048characters (including a worst-case escaped-control test) and remain below16k
serialized characters. The actor selects every source byte, tool argument and
final report. Complete coverage is keyed to exact saved bytes; changed writes
reset it, identical writes preserve it, and final artifact hashing detects an
unseen alteration. No facts, identifiers, solutions or summaries are supplied
automatically to a model.

Conclusion: the isolated **integration** is verified on this host by the179check
gate. The standalone executor lifecycle timing miss and its targeted successful
repeat are separately disclosed. Actual model coding capability, long tasks,
held-out generalization and the full400comparison remain unexecuted by this work.
