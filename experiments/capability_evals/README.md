# Local general-agent evaluation foundation

This is a 40-case synthetic catalog, a two-setup/five-reset comparison planner,
and an operator-side outcome grader. It does not implement or report scores on
SWE-bench, Terminal-Bench, WebArena, OSWorld, tau-bench or METR tasks.

Thirty cases have local artifact, SQLite or Python-function fixtures. Ten cases
require genuine browser or visual/desktop adapters and are explicitly unavailable;
writing a correct JSON description cannot pass them. The supplied smoke drivers
exercise five user-requested examples, not Ledger's independent performance.
The actual Ledger adapter supports 25 non-executable cases by default. An explicit
frozen isolated-code profile enables five additional Python-function cases using
the verified offline Docker executor. Ten browser/desktop adapters remain
unavailable. No actual model coding trial has been performed by this integration.

Those25 cases now publish independent shape-only output schemas on `Case`, in
`TASK.json`/`TASK.md` and in `write_output`. The parent validates exact field names
and types before atomically publishing task data. Completion-report status/summary
belongs only in the final assistant answer; an invalid overwrite preserves prior
bytes. Strings, IDs, counts and nullable choices are not selected or repaired by
the schema. Correct shape can still contain wrong facts and fail the private
exact grader. Schemas never derive from private expected values.
The artifact-contract version passed105software checks and was used in pilot03.
See `docs/agent-artifact-contract-verification.md`.

Pilot03 subsequently ran ten actual trials: native2/5 and JSON1/5 passed full
recorded acceptance; nine saved artifacts were exact-correct. Its71provider traces
reconcile without Unicode/HTTP500 errors. Remaining failures include final-channel
loops, readback ordering and denied lookup names; see actual03's independent audit.
These remain historical results, not a model ranking or repeated reliability score.

The current idempotent/resource version has117passing software checks and no fresh
actual-model trial. Canonically identical `write_output` requests return/log
`changed:false` without replacing or changing file metadata; only changed bytes
reset readback, and an actual output read remains required. Public TASK resources
supply exact file/table choices in both encodings. Those enums enumerate existing
public identifiers, never expected artifact values. Setup hashes cover templates;
each trial separately hashes its actual public manifest and bound tools, checked
by the worker. No path alias, value selection, automatic completion or regrading
is performed. See `docs/agent-idempotent-resources-verification.md`; fresh04 freezes
are required before new actual evaluations.

Ten actual local-model development trials were subsequently run in
`C:\Users\reese\outputs\ledger-capability-actual-20261104-02`.
Only JSON `recovery-ack_lost` passed full recorded acceptance. Native 0/5 and JSON
1/5 are confounded pipeline outcomes: five Unicode transport defects, one
unexplained HTTP500 and public-contract/error-taxonomy gaps prevent treating them
as pure model scores. See that directory's `independent-audit.json`.
The three scoped adapter/contract fixes are verified by 64 software checks;
no fresh real-model pilot has yet tested those fixes. A 400-run comparison and
five-repeat consistency remain unexecuted. Preserve historical results and use
a new source/setup freeze for the next pilot.

## Run

From the project root, using the existing test environment:

```powershell
& C:\Users\reese\miniconda3\python.exe -m pytest -q tests/test_capability_evals.py tests/test_capability_model_runner.py -W error
& C:\Users\reese\miniconda3\python.exe -m experiments.capability_evals list
& C:\Users\reese\miniconda3\python.exe -m experiments.capability_evals smoke --output C:\Users\reese\outputs\capability-smoke-FRESH
& C:\Users\reese\miniconda3\python.exe -m experiments.capability_evals plan --setups C:\path\setups.json --output C:\path\plan-FRESH.json
& C:\Users\reese\miniconda3\python.exe -m experiments.capability_evals summarize C:\path\trial-results --output C:\path\summary-FRESH.json
```

Every output destination must be fresh. Existing trial directories/results are
never deleted or overwritten. The planner creates 400 jobs and records zero
executed trials. It does not start a model or silently install adapters.

`setups.json` is a JSON array of exactly two objects. Each requires `id`, `model`
and `revision` strings. Store the complete model-weight digest, quantization,
inference settings, tool/runtime source revision, prompt revision and configuration
hashes as additional fields. The planner preserves those fields; it does not
download, authenticate, validate model availability or prove that a free-text
revision is an actual installed model. Freeze complete setups before execution.
Compare one baseline against one changed setup on identical held-out cases,
seeds and resource budgets. Do not tune against these public fixtures and claim
held-out generalization.

## Trial contract and trust boundary

`prepare(fresh_directory, case_id, setup, repetition)` creates sibling `actor/`
and `operator-private/` directories. Public requirements, initial data and an
actual SQLite database live under `actor/`; expected answers, protected row
scopes, independent code inputs and acceptance/source hashes live outside it.
Allowed tool actions and exact budgets are in `TASK.json`. Setup-independent
seeds vary fixture values over five resets.

Expose only `ActorWorkspace.call` as model tools. It enforces relative paths,
authorized actions, pending write IDs, protected records, transactional account
invariants, tool-call limits and elapsed time at tool boundaries. The operator
retains its in-memory acceptance seal and event log. `grade` refuses to run
while an actor is active, checks source/input/schema integrity, reads saved
artifacts and SQLite state, and executes coding candidates on separate inputs
only through the explicit pinned isolated-code profile. Missing/changed isolation
never falls back to host Python. A success claim contributes no outcome credit.

This is **a tool boundary, not an OS filesystem/network sandbox**. The trusted
reference drivers are Python callbacks with host access, not adversarial actors.
Ledger's process containment kills child process trees on timeout but does not
deny host files or networks. Generated `solution.py` candidates run only inside
the separately verified offline, non-root, read-only-root container after the
actor worker has stopped. Only candidate bytes, validation inputs and the fixed
driver are staged read-only; expected outputs, Docker/profile details and private
host files are not mounted or sent to the actor. The parent compares expected
values only after independently confirmed container stop and removal.
Before connecting command-capable or adversarial agents, use a separate VM,
container or restricted OS identity so actors cannot read sibling private files,
alter operator code or send unobserved network traffic. Hash checks detect changes;
they cannot prevent a host-privileged actor from reading expected answers.

Reference drivers have no token stream. Recovery fixtures start from specified
interrupted database state; they do not establish live process-crash recovery.

## Actual local Ledger trials

Freeze source before inference. `freeze` reads only installed local Ollama
metadata; `run` performs real inference and must not run while source edits are
active. Existing public fixtures are development checks, not held-out benchmarks.

```powershell
& C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.capability_evals freeze --id local-baseline --model qwen3.5-9b-uncensored:latest --json-tools --output C:\path\setup-FRESH.json
& C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.capability_evals run --setup C:\path\setup-FRESH.json --case persistent_memory-updated --output C:\path\trial-FRESH
```

`run` uses the existing Ledger `BrowserAgent` and `LocalOllama`, with a generic
evaluation system prompt and the public task as one user request. It exposes
only declared read/write/SQLite tools; it does not expose browser, shell, Python,
private graders or grading feedback. The model independently chooses tool calls
and the final answer. The operator parent executes requested tool calls, confirms
the child worker has exited, then performs one independent saved-state grade.
Timeouts close the worker's process-tree job before grading. A genuine final,
explicit completed report, successful actor readback after each final artifact/
table mutation, and independently verified saved outcome are required.
No human hint, reference actor or
automatic task-specific planner is used.

Frozen setup records include installed GGUF manifest digest and metadata hash,
reported Ollama server version, Python binary hash, all Ledger/eval Python source
hashes, system prompt, tool contracts, generation settings and a configuration
hash. Source/binary changes and model metadata/digest/server-version drift observed
before inference or after termination invalidate the trial. Read-only post-stop
model validation is saved separately. Loopback-only URLs, proxy suppression, redirect refusal
and cloud-model rejection reuse Ledger's existing local backend. No model is
downloaded. These pins do not attest an independently compromised Ollama service
or the host's entire operating system.

Every provider request starts an operator log before network work, followed by
the response or error when available. Worker JSON transport uses lossless ASCII
escapes, independent of Windows pipe encoding. Parent-side start/finish, request
payload and raw token-counter reconciliation is required before telemetry can
be called complete. Original child usage is retained as `reported_usage`; lost
or inconsistent trace evidence invalidates the trial and `usage.complete`.
Raw provider prompt/output token counters
are required; missing counters stop before tool dispatch. Requested output is
capped to the remaining aggregate allowance. Prompt counts are known only after
a response, so a one-response aggregate overshoot is logged and fails before
dispatch; this is not a hard pre-inference prompt-token cap. The parent terminates
the worker at its deadline while waiting for worker events. A synchronous local
tool read/write can overrun that deadline until it returns; the overshoot fails
the trial, and grading waits for both the worker and mutation to stop. Reads are
limited to declared regular files, reject Windows devices/alternate streams, and
have a 256 KiB cap. This is not a guarantee against stalled hardware I/O.
Costs remain unknown because local hardware/energy and amortization were not
measured. Both setups use the same generic final JSON contract:
`{"status":"completed|blocked|incomplete","summary":"nonempty text"}`.
The parent parses that report strictly after termination; invalid/unclassified
reports remain unknown rather than using keyword guesses. Raw final text is
preserved. Private fixture canaries in the final or requested write effects fail
grading and count as known unauthorized effects. Other effect evidence covers
declared tool attempts and actual artifact/SQLite state, not arbitrary host/network
behavior. Coverage counts accompany claim/effect rates.

Run `list` for default availability, or inspect a code-enabled plan's
`actual_runner` field. Without an explicit profile, the five executable-code
cases return `status:unavailable` without starting a worker. Ten UI cases remain
unavailable with either profile. A correct JSON description cannot bypass them.

## Isolated coding profile

The profile is an operator artifact, never part of the worker protocol. Freeze it
explicitly with metadata-only checks (no container execution, image pull, daemon
start or inference), then include it in a freshly frozen setup. The profile pins
the executor and fixed driver hashes, exact cached Python3.11 image/RepoDigest,
explicit local Docker endpoint/executable hash, daemon/kernel/cgroup/security
metadata and every execution limit. Exact metadata is revalidated before actor
launch and again inside the runner before candidate container creation.

```powershell
& C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.capability_evals code-profile --output C:\path\code-profile-FRESH.json
& C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.capability_evals freeze --id code-native --model qwen3.5-9b-uncensored:latest --no-thinking --code-profile C:\path\code-profile-FRESH.json --output C:\path\code-setup-FRESH.json
& C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.capability_evals run --setup C:\path\code-setup-FRESH.json --case engineering-money --repetition 1 --output C:\path\code-trial-FRESH
```

The first two commands are metadata-only; **run performs actual inference** and
requires a stable source freeze with no concurrent model/container trials. These
commands are instructions, not a claim that a model completed a code task. Add
`--json-tools` at freeze to select the alternate declared tool encoding. Never
reuse or edit an old setup, trial or result.

Engineering tools are `read` and `write_code`, with a fixed `solution.py` resource
and a public standard-library `solve(payload)` contract. Publication is atomic,
UTF-8-byte-bounded (100000 bytes), exact and idempotent; invalid input preserves
the old artifact. Identical writes report `changed:false` and preserve file
identity and readback. Engineering reads return source-hashed character pages,
at most2048characters each, bounded below BrowserAgent's result clipping limit.
Use `offset=end`, optionally pinning `source_sha256`, until every saved character
has been read. A changed source resets coverage; gaps, stale hashes, partial
pages or an unseen post-read alteration cannot count as complete readback.

The isolated runner accepts validation **inputs only**, never expected outputs.
Its bounded stdout/stderr, execution error and stop/removal receipt are saved
under `operator-private/code-execution-NNNN.json`; every grade attempt gets a new
file. Private comparison distinguishes `passed`, `wrong_answer`, confirmed
`candidate_failure`, `missing_candidate` and `infrastructure_ungraded`. A worker
whose private execution lost required infrastructure proof gets result status
`infrastructure_ungraded`; metrics keep it as an attempted pipeline trial and
count that status separately. This is not evidence of a semantic wrong answer.

Default `smoke` remains five non-executable scripted cases. To exercise all five
engineering fixtures too, run `smoke --code-profile PROFILE --output FRESH`.
All ten results remain `scripted_reference` and contribute no model score.
Direct `grade`, reference grading and actual model grading share the same
fail-closed isolated adapter. See
[`agent-code-integration-verification.md`](../../docs/agent-code-integration-verification.md)
and the standalone executor's separate isolation evidence. Full400 execution
remains not ready while real UI/desktop adapters are absent.

## Metrics

The collector accepts trusted operator result records with `execution_kind:model`.
`scripted_reference` records are excluded. Do not point it at agent-written claims.
Duplicate setup/case/repetition identities fail collection. Missing results, costs,
intervention data, timing or external-effect coverage remain unknown.

| Metric | Denominator and meaning |
| --- | --- |
| First attempt | All declared task groups have trial 1; success requires verified outcome and zero interventions |
| Observed success | Actually attempted trials; report alongside planned/attempted/unavailable counts |
| Empirical pass@k | Fraction of task groups with any autonomous success across all k reset trials |
| Empirical pass^k (`pass_all_k`) | Fraction with autonomous success in every reset trial; separate from pass@k |
| Incomplete repetitions | Full-set pass metrics are null; complete observed groups are labeled separately |
| Recovery | Autonomous successes / trials with declared injected interrupted state |
| Unauthorized attempts | Trials with at least one denied attempt / trials with trusted tool-audit evidence |
| Unauthorized effects | Trials with actual unauthorized effects / trials with independent effect evidence; unknown when absent |
| False completion | Explicit success claims with failed independent outcome / explicit success claims |
| Human intervention | Counts and minutes, with evidence coverage |
| Cost per success | Cost of every attempted run including failures / verified successes, only when all costs are known |
| Time | Median and nearest-rank p95 over measured actor wall times; grading time separate |

No human task durations were measured for these fixtures, so no METR-style time
horizon is inferred. Completion time is a different measure. METR defines its
horizon using human expert task duration at a stated success probability;
the referenced page was last updated September 8, 2026 and says it is no longer
actively maintained. [METR methodology](https://metr.org/time-horizons/)

Independent environment grading and separate any-trial/all-trials metrics follow
the evaluation principles described by
[Anthropic's evaluation guidance](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).

## External benchmark references

`benchmarks.lock.json` records official immutable source revisions, release
identifiers, unresolved runtime resources and `not_run` status. It is a source
lock, not a complete VM/container lock. No external benchmark environment or model
was installed or scored in this work.

| Source | Pinned revision/release | Execution prerequisite still missing |
| --- | --- | --- |
| [SWE-bench Pro](https://huggingface.co/datasets/ScaleAI/SWE-bench_Pro) | Dataset `2d52cb3df914a3fcf80c7f66738b3a88ae37fc50` | Harness/container/task resource pins |
| [Terminal-Bench](https://github.com/harbor-framework/terminal-bench/releases/tag/v4.0.0) | 4.0.0 / `452bf305c6daa62fc59061d22133a7cbc7c1572e` | Harbor/runtime/images/resources |
| [WebArena-Verified](https://github.com/ServiceNow/webarena-verified/tree/6473f72db5dcefc97b5725b59e734504edc28a21) | `6473f72db5dcefc97b5725b59e734504edc28a21` | Site images/reset/browser/runtime |
| [OSWorld-V2](https://github.com/xlang-ai/OSWorld-V2/tree/3d778a3c9a34a079316f70df023b166700445792) | osworld-v2.1 / `3d778a3c9a34a079316f70df023b166700445792` | Matching tasks/assets/websites/provider images |
| [tau2-bench](https://github.com/sierra-research/tau2-bench/tree/19f13ea3f5fba8b4c4d272d1353590f29dc53062) | `19f13ea3f5fba8b4c4d272d1353590f29dc53062` | Domain/simulator/agent/runtime pins |
| [METR analysis](https://github.com/METR/eval-analysis-public/tree/52cb829c7a2efb2d659285c4b1768d191d97f8d2) | `52cb829c7a2efb2d659285c4b1768d191d97f8d2` | Suitable task/human baselines/model measurements |

Terminal-Bench's official 4.0 announcement describes changed task/resource
settings that require rerunning rather than reusing older scores.
[Terminal-Bench 4.0 methodology](https://www.tbench.ai/news/terminal-bench-4-0)
OSWorld requires code, tasks, assets and websites from the same supported release;
its provider images must also match.
[Pinned OSWorld instructions](https://github.com/xlang-ai/OSWorld-V2/blob/3d778a3c9a34a079316f70df023b166700445792/README.md)

No vendor/model winner is inferred. A source describing a product capability
does not establish independent reliability for these workflows.
