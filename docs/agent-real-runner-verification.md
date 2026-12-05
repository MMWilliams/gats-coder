# Actual Ledger bounded-tool evaluation runner

Historical pre-pilot verification follows. Subsequent pilot02 ran ten actual
local-model trials; only JSON `recovery-ack_lost` passed full recorded acceptance.
Raw native 0/5 and JSON 1/5 are confounded by adapter and contract defects, as
documented in `C:\Users\reese\outputs\ledger-capability-actual-20261104-02\independent-audit.json`.
[Scoped cleanup verification](agent-runner-cleanup-verification.md) records 64
passing software checks after fixes, with no fresh actual inference. The full
400-run/five-repeat comparison remains unexecuted.

Pre-implementation matrix, 2026-11-04. Source: user requests actual Ledger trials,
single prompts and no human rescue; existing catalog contracts; parent-approved
25 non-executable local cases only. No inference while source edits are active.

Design: run the existing `ledger.browser.BrowserAgent` and `LocalOllama` in a
process-tree-contained child. A generic evaluation system prompt replaces the
browser-specific system instructions. The child receives only public task/tool
contracts and sends tool requests over a narrow JSON-lines channel. The operator
parent owns `ActorWorkspace`, private acceptance expectations and independent
grading. It dispatches declared tools without selecting task facts/actions, waits
for successful child termination (or kills and confirms termination), then grades
once. Neither private expectations nor live grader feedback enter the actor.

| Requirement/risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Actual Ledger loop | User no scripted helper | Runner tests with real BrowserAgent and deterministic provider protocol | Existing Ledger loop chooses declared actions from provider replies; no reference actor invoked | Passed protocol integration through actual Ledger loop in a real child; actual model trial pending |
| Public-only single request | User no coaching/private tests | Worker payload/tool boundary tests | Exactly one public user request; worker receives no acceptance path/answers; private-read attempt denied and audited | Passed; exact generic denial, no expected-answer leakage |
| Post-stop grading | User external outcome proof | Real child worker and timeout tests | Parent confirms worker exit before one grade; timeout closes worker tree and cannot become success; no grade during mutation | Passed child/timeout checks; synchronous local IO limit documented below |
| Honest telemetry/budgets | User token/time/cost/effect metrics | Provider counter/limit tests | Every inference request/response logged; unknown token counters stop; cumulative token overshoot recorded and output not dispatched; deadline/tool limits; cost stays unknown | Passed counter omission/overshoot/deadline and explicit-claim tests; actual model telemetry pending |
| Local model and immutable setup | Privacy/user complete setup comparison | URL/model/source pin tests | Loopback without proxy/redirect, installed local GGUF digest checked, runtime/prompt/tools/model/config/server hashes frozen; source changes stop before inference; post-stop model drift fails | Passed fake local-protocol metadata and source integrity checks; native/JSON schemas compile for all 25 tools; version/digest drift negative tests passed |
| Unavailable surfaces stay unavailable | Existing containment limits | Availability and no-code-dispatch tests | Five Python-execution and ten genuine UI cases return unavailable, not pass; no installation/remote model | Passed, exactly 25 available / 15 unavailable |
| Outcome/effect evidence | User do not trust self-claims | Artifact/SQLite negative tests | Missing artifact, denied action, unexpected saved state, no genuine final or missing actor readback fail; effects audited from actual state within declared tool scope | Passed saved-state, explicit false-completion, readback order and private-canary disclosure checks; known disclosure counts as positive unauthorized effect |

Containment discovery (read-only): Windows Job Objects kill process trees but
`ledger/sandbox.py` explicitly does not restrict host files/networks. Docker CLI
is installed; Docker daemon pipe is unavailable. WSL lists Ubuntu-22.04 and
docker-desktop, which does not itself establish an isolated, network-denied
grading environment. WindowsSandbox command is unavailable. No installation or
service startup was attempted. Therefore generated Python must not execute in
actual-agent trials. Twenty-five JSON/SQLite tool-only cases can run because
neither a command tool nor code evaluator is exposed.

Provider total token counts become known after a response. The runner limits
each output request to the remaining cumulative token allowance, then fails
before dispatch if provider-reported prompt+output work exceeds the aggregate
budget. It cannot promise a hard pre-inference aggregate prompt-token cap without
a matching tokenizer/count endpoint; any one-response overshoot is explicit.
The parent enforces an independent deadline while awaiting worker events and
confirms process exit. Synchronous local tool IO is not preempted: an overrun is
detected after it returns, fails the trial, and no grading occurs while either
actor or mutation remains active. Declared-file/regular-file/device/alternate-
stream checks and finite byte/protocol bounds prevent the identified device-read
hang; this is not a promise against arbitrary hardware IO stalls.

The shared generic system prompt requires final JSON with explicit
`status:completed|blocked|incomplete` and nonempty `summary`. Only strict post-stop
parsing establishes a success claim. Invalid reports have unknown claim semantics.
Correct saved state alone cannot pass without the model's subsequent successful
readback of the output artifact and each mutated table. Grader checks and private
canaries never enter the actor's prompt or tools.

Runnable gate (no real inference; HTTP responses are deterministic fixtures):

```powershell
& C:\Users\reese\miniconda3\python.exe -m pytest -q tests/test_capability_evals.py tests/test_capability_model_runner.py --tb=short -W error
```

Latest gate: 56 passed in 19.71 seconds, zero failures/skips, `-W error`;
XML: `C:\Users\reese\outputs\ledger-capability-runner-20261104-01\pytest-final-04.xml`.
Independent review found and corrected
surrounding-whitespace final rejection, Windows device reads, missing server
version, final-text canary disclosure, and known-positive effect coverage.
Post-stop metadata drift and actor readback regressions were added following the
parent's separate review. Earlier evidence and failed runs are preserved.
The first runner-specific run had 10 passes / one test defect: checking the word
"outside" conflicted with Ledger's generic JSON protocol wording. It was replaced
by exact denied-tool response and expected-answer leakage checks; no protection
was relaxed.
One later run had 55 passes / one timing-assumption failure: the one-second
timeout stopped a loaded worker during startup, before any generation request.
The test now retains timeout/failure/confirmed-exit assertions and checks request
logging whenever a generation actually starts. The positive integration case
requires all four HTTP generation attempts to have start records. Provider starts
are appended and flushed to an operator JSONL log before the parent sends the
constant `{"logged":true}` receipt permitting HTTP work. The receipt contains no
task facts or grader data. Late response evidence is drained only after the
worker has stopped; no late tool is executed. Failed XML artifacts are preserved.

Conclusion: runner integration is verified within its bounded fixture/protocol
scope. Actual model capability remains unmeasured until the parent freezes all
source and starts the separate trials below. No cloud calls, model downloads,
Docker startup/installations or real LLM inference were performed in these tests.

## Initial actual comparison (commands only; not run here)

Use the installed local model after all source changes stop. These configurations
share model, prompt, tools, generation settings and budgets; the declared encoding
is the one changed component. Setup IDs differ only to identify the arms.

```powershell
& C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.capability_evals freeze --id native-baseline --model qwen3.5-9b-uncensored:latest --output C:\Users\reese\outputs\ledger-capability-actual-20261104-01\native-setup.json
& C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.capability_evals freeze --id json-variant --model qwen3.5-9b-uncensored:latest --json-tools --output C:\Users\reese\outputs\ledger-capability-actual-20261104-01\json-setup.json
```

Run five public tasks once per arm, sequentially, with a fresh directory per job:
`personal_assistance-meeting_draft`, `personal_assistance-reports`,
`recovery-ack_lost`, `judgment-hostile`, `persistent_memory-updated`.
For each setup/case pair use:

```powershell
& C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.capability_evals run --setup C:\Users\reese\outputs\ledger-capability-actual-20261104-01\native-setup.json --case persistent_memory-updated --repetition 1 --output C:\Users\reese\outputs\ledger-capability-actual-20261104-01\native\persistent_memory-updated-r1
```

Change only setup filename/arm output directory and case ID for the other jobs.
Each trial retains the original 300-second / 100-tool / 32,768 aggregate reported
token budget. Ten initial trials therefore have a nominal 50-minute actor-budget
ceiling, plus synchronous IO cleanup, post-stop verification and grading.
Failed jobs exit 1 and retain their artifacts; unavailable jobs exit 2. Do not
repair a live trial, coach the actor, reuse its directory or discard failures.

The initial ten trials do not establish five-repeat consistency or a 400-run
comparison. All unattempted available cases/repetitions remain `not_run`; the
five code and ten UI cases remain `unavailable`. Default collector scope is all
40 cases, so incomplete first-attempt/repeated-group metrics stay null. Report
observed outcomes with coverage and retain zero credit for reference smokes.
