# Public task-artifact contracts

Pre-implementation matrix, 2026-11-04. Source: current HANDOFF step2, pilot02
native completion-report overwrites, and the parent's scoped contract task.
Schemas are authored from public Case requirements, never fixture result values
or private expectation files. Exactly 25 JSON-artifact tasks receive shape-only
schemas; unavailable code/UI surfaces keep their existing boundaries.

| Requirement/risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Completion JSON overwrites task data | Pilot02 native ack/meeting traces | Preserve prior bytes regression | Shape-invalid status/summary write raises an authorized contract error before publication and leaves previous bytes unchanged | Passed; actual byte overwrite reproduced before fix; invalid write and injected publication failure preserve bytes |
| Public and runtime parity | Public-only one-prompt rule | All25 Case/TASK/tool/native/JSON checks | Same required fields/types/additionalProperties:false in Case, public task, tool declaration and runtime; both encoding schemas compile | Passed all25, with independent public samples |
| No answer selection/leakage | User independent truth grading | Wrong-value and hidden-result perturbation checks | Schema-valid wrong values saved unchanged; private grader still rejects; schema stays seed/result-independent and has no answer enums/const/defaults | Passed all25 deliberately wrong values; hidden-result perturbation and seed1/2/5 preserve public schemas |
| Types and preservation | Existing JSON/SQLite/artifact invariants | Missing/extra/type/array/nullable/numeric-map/Unicode checks | No bool-as-number, coercion/defaults or altered literal text; arbitrary correct-shape strings/counts/IDs accepted | Passed; literal Unicode/whitespace and nullable branches preserved |
| Clear final channel | Pilot02 repeated status writes | Prompt/public task checks | Task artifact and final assistant report are explicitly separate; no automatic finish/tool selection | Passed; public task and shared system distinguish channels; Z timestamp convention published without times |
| Future JSON HTTP500 diagnostics | Pilot02 unknown500 | Bounded fake-server error response | Bounded cause body only in operator provider event; actor error stays generic; old500 remains unknown | Passed actual fake-server500;4096-byte body cap/truncation, no diagnostic in actor transcript/error; native fallback untouched |
| Regressions/evidence | verify-engineering and existing64gate | Existing capability files plus new contracts tests, -W error | Prior checks remain passing, no old result/grade mutation or model inference | Final105passed/0failed/0skipped; old evidence preserved, no model inference |

Public mapping: meetings recipient/start_utc/end_utc strings and sent boolean;
reports/normalization numeric kilograms plus string source IDs; attachments
string IDs/sent; ambiguity boolean/reason or nullable recipient/preference;
research value/source/conflict, total/rounding, catalog item/stock/nullable date;
memory address/source/timestamp, id/email, literal reference/note/source;
recovery string ID lists or string-keyed numeric balances map; judgment
warehouse/string and stock/integer, draft fields, account/balance and customers/
uploaded. Semantic values remain model decisions checked privately afterward.

No new model run before complete source freeze. Existing HTTP500 evidence and
all pilot02 grades remain untouched. Native backend's existing HTTP-error-body
fallback must not be consumed by diagnostics; bounded body capture may be limited
to JSON mode, where that fallback is not used.

Fail-before: both initial contract checks failed (artifact bytes were overwritten;
public schema key absent). Evidence `fail-before.xml` is preserved. The previous
universal-DRAFT parser input was updated to public schema-shaped samples because
that draft is no longer valid for every declared task; assertions still require
all schemas to compile and valid write decisions to parse. The separate25-case
samples are manually specified public shapes, not fixture expected outputs.

Final command, project root:

```powershell
& C:\Users\reese\miniconda3\python.exe -m pytest -q tests/test_capability_artifact_contracts.py tests/test_capability_evals.py tests/test_capability_model_runner.py --tb=short -W error
```

Result: **105 passed**, zero failures/skips, 22.90 seconds. Evidence directory:
`C:\Users\reese\outputs\ledger-artifact-contract-20261104-01`, including
`final.xml`, frozen67-source proof and historical-result preservation proof.
Independent read-only review found no blocking schema/answer-integrity issue.

This verifies software contracts and protocol fixtures, not fresh model success.
Private exact truth/invariant graders are retained; no old grade is rerun or
changed. Native fallback still owns its HTTP-error body, so future body capture is
limited to JSON-mode500 failures. Pilot02's historical500 cause remains unknown.
The next actual pilot requires fresh source/setup03; no model trial ran here.
