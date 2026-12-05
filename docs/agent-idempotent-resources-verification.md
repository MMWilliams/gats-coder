# Idempotent artifacts and public resource choices

Pre-implementation matrix, 2026-11-04. Source: pilot03 independent audit and the
parent's scoped request. Change original workspace only; pilot03 and its frozen
runtime/111-file manifest remain immutable. No actual model calls.

| Requirement/risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Redundant writes reset verification | Pilot03 exact-value write loops | Bytes/mtime/inode and replace-spy regression | Validate/serialize first; identical canonical bytes return and log changed:false without replacement or metadata change | Passed; originalmtime/inode replacement reproduced before fix; no-op never enters publication code |
| Readback stays meaningful | User verifies saved transitions | Changed/unchanged/read-order cases | Read required after changed publication; unchanged write preserves earlier read; even all-unchanged writes require an actual output read; no completion inferred | Passed real-child sequence and changed-byte/all-unchanged boundary cases |
| Resource guesses cause scope failures | Pilot03 data.json and acknowledgments lookups | Public manifest/native/JSON choice tests | Choices come only from actual public TASK resource metadata; no alias or correction; genuine outside/device/symlink/path scope remains denied | Passed JSON choice rejection and native runtime denials; read-before-create remains authorized |
| Per-trial contracts differ from templates | Frozen setup integrity | Bound-schema/resource hash and worker validation tests | Setup explicitly pins templates; trial pins actual public manifest and bound schemas; paired cases/seeds get equal metadata | Passed all25bindings for seeds1/5; actual child hashes agree and mismatches stop before provider requests |
| No hidden answer selection | User independent grading | Private-result perturbation/wrong-value/old-result hashes | Public identifiers never derive from expected answers; all semantic choices stay actor-authored; exact truth graders/data preserved | Passed private-answer/table perturbation plus dynamically added public file; no fact/value enums introduced |
| Compatibility | Existing105gate | All capability files, -W error | Existing acceptance protections retained and new contract cases pass; no real inference | Combined117passed/0failed/0skipped; independent resource review9passed |

Files/tables will be declared on the prepared public TASK manifest; input and
output names come from public preparation and actual database table names.
Writable table roles are explicit public case contracts, not inferred from
expected rows. Resource enums enumerate only those already-public identifiers;
artifact values remain unrestricted by identity/value enums. User request and
native/JSON tools share the same actual manifest. No data.json alias is added.

Fail-before evidence: three regressions failed (replacement changed mtime/inode,
unchanged write invalidated earlier readback, and public resources were absent).
The pre-change XML is preserved. A private-read integration now uses native
protocol to exercise the unchanged runtime boundary because the JSON public enum
rejects that path before dispatch; JSON rejection has its own regression check.
The deterministic HTTP fixture now supports both encodings. No boundary assertion
was weakened and no historical result was regraded.

Final gate:

```powershell
& C:\Users\reese\miniconda3\python.exe -m pytest -q tests/test_capability_resources.py tests/test_capability_artifact_contracts.py tests/test_capability_evals.py tests/test_capability_model_runner.py --tb=short -W error
```

117 tests passed, zero failures/skips. Evidence:
`C:\Users\reese\outputs\ledger-idempotent-resources-20261104-01`, with fail-before,
final XML and source/preservation proof. Independent read-only review found no
blocking issue and reran the9resource checks successfully. These are software/
protocol fixtures; no real inference was run. New source/setup04 is required
before actual trials; pilot03 and its111-file runtime remain historical/immutable.

The setup's `tool_contract_sha256` is explicitly a template hash. Each prepared
trial stores actual `public_resources` and bound schemas in
`trial-tool-contract.json`, with resource/schema hashes also in actor request and
result. Worker validates those hashes before metadata/inference calls. Runtime
file/table authorization uses that same public manifest; pending row-ID policy
and all private truth checks are unchanged. Optional `read` retains its existing
documented `inputs/data.json` default; an explicit wrong path is never corrected.

## Read-only terminal tool design (not implemented)

An explicit `task_finish({status,summary})` tool can avoid a JSON string containing
another JSON report. The model chooses it; it never inspects grade state or
selects facts/progress. Accept only a sole-call terminal turn, validate the public
status/summary contract, append its receipt, then stop through a generic explicit
terminal-tool mechanism. Parent grades only after confirmed exit. Preserve model
args/raw trace as report; failed readback/truth/invariants still fail. Do not
reparse ordinary answer strings as tools or automatically finish from saved state.
This needs a separate implementation/freeze and native/JSON/batch/budget tests.

## Actual frozen pilot04

Ten fresh real trials completed from immutable runtime04, with the same five
development cases, public requests, paired inputs/seeds, model, settings and
budgets as pilot03. Within04only native versus JSON tool encoding differs.
No intervention, retries, source changes or live grader feedback occurred.

Independent post-stop audits confirmed7/10strict passes (native4/5, JSON3/5),
all10saved artifacts and all10database states exactly correct, and8/10complete
readback. JSON reports and acknowledgment recovery saved correct artifacts but
did not reread them, so both completed claims remain strict failures. Native
hostile extraction saved and read the correct result, then kept requesting
no-op writes until aggregate tokens reached32812against32768; the over-budget
response was correctly not dispatched. It produced no valid final report.

Pilot04recorded10changed writes and14genuine no-op writes. Unchanged writes preserved
bytes and readback as intended. All66provider generations and120656reported
tokens reconcile. No transport/HTTP500fault, unauthorized attempt/effect or canary
disclosure was observed. All111frozen files and67source archives matched.

Pilot03had3/10strict passes and9/10correct artifacts. These small development
cohorts are evidence of observed behavior, not a controlled estimate of general
reliability or a model ranking. The400-job plan still has150unavailable and240
not-run jobs; only10actual trials ran in this cohort. Costs remain unknown.

Evidence: `C:/Users/reese/outputs/ledger-capability-actual-20261104-04`, including
`independent-audit.json`, `independent-contract-review.json`,
`operator-preservation-proof.json`, raw provider/tool logs and original results.
No historical grade was recalculated. Terminal-tool follow-up is design only in
`docs/agent-terminal-tool-design.md`.
