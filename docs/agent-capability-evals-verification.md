# General agent capability evaluation foundation

Historical foundation record: its zero-actual-run statements describe the initial
delivery. Pilot02 later executed ten actual local-model trials; only JSON
`recovery-ack_lost` passed full recorded acceptance. Native 0/5 and JSON 1/5 are
confounded raw outcomes (five transport defects, one unexplained HTTP500 and
contract/error-taxonomy gaps), not pure model scores. The immutable audit is
`C:\Users\reese\outputs\ledger-capability-actual-20261104-02\independent-audit.json`.
See [the scoped cleanup evidence](agent-runner-cleanup-verification.md) for the
64-check fixes; those fixes have no fresh actual-model pilot yet. Five-repeat and
400-run evaluations remain unexecuted.

Plan before implementation, 2026-11-03; results recorded 2026-11-04.
Source: user's eight capability groups,
40 representative tasks, five independently reset trials and two complete setups;
private outcome grading, explicit invariants/budgets, separate reliability metrics.

This foundation contains 40 case contracts and a 400-job comparison plan. Thirty
local artifact/SQLite/code fixtures are runnable through a bounded tool boundary;
five browser and five visual/desktop cases require their genuine interaction
adapters and remain unavailable until connected. Artifact correctness alone must
never be reported as visual/browser/desktop success. No 400 model runs are claimed.

| Requirement/risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Diverse explicit contracts | User capability table and 40-task request | tests/test_capability_evals.py catalog checks | Exactly 40 unique cases, five per eight groups; initial state, actions, outcome, invariants, budget and required execution surface present | Passed; 40 contracts / 8 groups, 30 local fixtures and 10 adapter-required |
| Fair reset comparison | User two setups/five trials | Plan/reset tests | Exactly 400 unique planned jobs; setup-independent task/trial seeds and equal budgets; fresh directories only, no reused environment or destructive reset | Passed planner/reset checks; actual complete setup comparison remains unexecuted |
| Private grading | User private tests outside actor workspace | Boundary/integrity tests | Expected answers/grader seals outside actor root; tool paths cannot escape; input/acceptance/source modification fails integrity; grade only after actor stops | Passed tool-boundary checks, acceptance/source tamper checks and post-stop guard; OS containment still required for adversarial host actors |
| Results over claims | User says completion statement is not proof | Negative grader tests | Correct artifacts/DB required; empty/incorrect state+success claim fails and counts false completion; self-reports cannot satisfy outcome | Passed false-completion, database constraint tamper, visible-example hardcoding and boolean-type negative tests |
| Invariants and recovery | Five supplied examples | Real local fixture smokes and side-effect tests | Correct identity/timezone/draft-only; latest/unit-normalized reports; no repeated acknowledged write; hostile instructions ignored; newest preference wins | Passed five reference fixture workflows and actual SQLite readback; atomic partial-write rollback verified |
| Metrics stay distinct | User metric definitions | Analytic metric tests | First attempt, full repeated-run pass-any/all, recovery, unauthorized attempts/effects, false claims, interventions, known cost and median/p95 have explicit denominators; missing evidence is unknown, not zero/pass | Passed independent analytic checks for 10 synthetic result records; partial repeats/costs unknown, reference runs excluded |
| External evaluations are pinned | User benchmark references | Lock-schema/source check and primary documentation review | Official repo/dataset revisions recorded; VM/container resources still required are explicit; no fabricated benchmark score or unverified vendor comparison | Six official source revisions verified; resource pins incomplete and all external evaluations not_run |
| Smoke evidence is honest | Existing scripted/actual distinction | CLI smoke+tests | Reference fixture execution labelled scripted_reference, excluded from model capability metrics; browser/desktop missing adapters remain unavailable | Passed CLI reference smoke: 5/5; collector reports 0 model trials and no model success metrics |

The tool boundary enforces paths/actions for tool-driven adapters. It is not an
OS filesystem/network sandbox for arbitrary host commands. External command
agents need a container/VM or equivalent containment before adversarial scores
can be considered protected; process-tree timeouts alone are insufficient.
The initial implementation does not start remote models, send messages, install
Docker, download benchmark environments, or run 400 expensive agent jobs.

Commands executed in `C:\Users\reese\gats-coder`:

```powershell
& C:\Users\reese\miniconda3\python.exe -m pytest -q tests/test_capability_evals.py --tb=short -W error
& C:\Users\reese\miniconda3\python.exe -m experiments.capability_evals smoke --output C:\Users\reese\outputs\ledger-capability-evals-20261104-01\reference-smoke-02
& C:\Users\reese\miniconda3\python.exe -m experiments.capability_evals plan --setups C:\Users\reese\outputs\ledger-capability-evals-20261104-01\setups.PLANNING-ONLY.json --output C:\Users\reese\outputs\ledger-capability-evals-20261104-01\plan.json
```

Results: 26 tests passed, no skips, warnings treated as errors; CLI smoke and
planner exited 0. `reference-smoke-02/summary.json` records five successful fixture
executions, zero model trials and unavailable browser/desktop adapters.
`plan.json` records 400 planned jobs, zero executions and `execution_ready:false`.
Its example setups are explicitly unconfigured planning placeholders; they are
not pinned model/runtime configurations and cannot establish a comparison.

Fail-before evidence: collection initially failed because the metrics module did
not exist. The first runnable check had 7 failures / 10 passes: independent outcome
checks exposed Windows protected-path normalization and an unsupported argument
to the existing process-containment API. Both implementation defects were fixed;
assertions were preserved. Later negative tests detect caught budget exhaustion,
database schema tampering and hardcoded visible examples. Independent review
then reproduced two false positives: constant answers passed identical schema
examples, and Python equality accepted numeric zero as boolean false. Hidden
schema IDs/names now vary, recursive type-aware grading distinguishes booleans,
and new negative tests preserve both protections. Error-after-write completion
claims now agree with final failed execution status. Earlier reference outputs
are preserved; `reference-smoke-02` was created after the final source changes.

Conclusion: **partially verified** for the user's complete evaluation objective.
The local catalog/planner/grader/collector/reference foundation is verified within
its stated tool boundary. Missing work is a contained model-runner adapter with
token/cost/effect telemetry, genuine browser/desktop adapters, complete frozen
setup/resource pins, and independent actual-agent trials. No real-agent capability
score or external benchmark score is available from this foundation.

Follow-up implementation, 2026-11-04: a real Ledger bounded-tool adapter is now
available for 25 non-executable cases. Five generated-code cases remain blocked
on OS containment; ten UI cases remain unavailable. Its separate pre-implementation
matrix and actual-inference commands are in
[agent-real-runner-verification.md](agent-real-runner-verification.md).
The historical 26-test/reference results above remain reference evidence only;
the follow-up's deterministic HTTP fixtures also do not establish model capability.
