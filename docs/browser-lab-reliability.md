# Browser worker reliability fixes

User request: fix the observed failures and launch again. The previous frozen
baseline remains available. This revision adds software safeguards and a
structured workflow; its success is not evidence that the raw model improved.
Server, task scenarios, grading expectations and previous evidence stay unchanged.

| Observed failure | Required change | Acceptance check |
| --- | --- | --- |
| Source details disappear across views | Persist exact incoming conversations and observed reference pages in model context | Intake uses observed facts; new unit checks and six-case model run |
| Wrong recipient / same-name contacts | Model-authored plan binds source and destination handles; send checks active recipient | Wrong active chat and unsupported destination rejected before input |
| Claims of saves/updates without writes | Require successful UI save and readback matching model plan | Existing ID or an outgoing claim alone cannot authorize confirmation |
| Repeated messages | Confirm delivery from new outgoing UI message; deduplicate by task and recipient | Exact and paraphrased repeats rejected; failed send remains retryable |
| Endless loop after task actions | End on observed completion receipt and label it system_complete | No duplicate outgoing messages; report safeguard termination honestly |
| Weak form entry | Batch model-selected fields through native browser controls and compare to stable plan | No API writes; independent unchanged grader determines correctness |
| Evaluation contamination | Keep grader outside model loop, fresh state and same seeds/model | One post-run grade; source hashes recorded; failures retained |

Planned launch: six fresh cases, same local 9B model and task/layout seeds as
the baseline, one attempt per case, 80 model decisions / 300 seconds each.
The new agent may use generic UI navigation/read/form tools and safeguards;
no expected answers or private grader data enter its context. A separate
review verifies actual changes, replies, duplicate counts and outcome records.
## Implemented safeguards and actual results

Implemented rendered-UI evidence extraction, persistent incoming source text,
source-bound intent and typed field plans, browser-driven batch form entry,
save/recipient/delivery guards, one-reply completion, local sourced memory,
and fresh-state benchmark/continuous-worker entry points. The normal runner now
uses the guarded worker; `--legacy` retains the old worker. No task, frontend,
server or grader expectations were changed for these reliability experiments.

The scoped web suite, including the new controller/evidence/guard tests, passed
**236 tests in 74.05s**. The separate existing chess/Go regression subset passed
82 tests. Deterministic Chromium completed 28 actions and passed all five
independent checks. Exact commands are in `browser-lab-verification.md`.
These are software checks, not model-task passes.

Three development smoke attempts used the local 9B model with fresh intake
state, task seed 1102, UI seed 7102, and the same 80-decision / 300-second bounds.
Each attempt was frozen while running; changes between attempts are explicit.
All three failed task acceptance and remain preserved:

| Evidence suffix under `C:\Users\reese\outputs` | Controller revision | Observed failure |
| --- | --- | --- |
| `ledger-browser-lab-guarded-smoke-20261102-01` | Initial sourced-plan guards | Incomplete/wrong field plan and placeholder reply tokens; no accepted completion |
| `ledger-browser-lab-guarded-smoke-20261102-02` | Dynamic actions and typed conditional plan schema | Conditional schema pushed incomplete field choices into update classification; plan rejected |
| `ledger-browser-lab-guarded-smoke-20261102-03` | Independent intent classification before typed extraction | Correct create intent and most field values, but placeholder reply tokens caused rejection; model then looped Next/Back |

The third run ended at 300 seconds after 73 recorded decisions: **0/1 task
passes, zero saved records, zero outgoing messages, exactly one post-run grade**.
Its report confirms frozen sources unchanged. The final inference request hit
the deadline; the client reported its generic Ollama-unavailable error. That
message does not establish that Ollama stopped. No correction was supplied to
Ledger during any attempt.

The full six-case guarded comparison has not been launched. The unchanged
earlier unassisted benchmark remains 1/6 saved-data passes with duplicate
confirmations and zero successful autonomous stops.

## Remaining issues and acceptance status

**Failed live-model verification.** Do not describe these changes as having fixed
autonomous task completion. The third smoke exposes a concrete recovery flaw:
`last_guard_error` is initialized but never retained in model context. The only
error lives in the last eight actions and disappears during navigation loops.
Next fix: persist the rejected plan/error until resolved, make required literal
reply values clearer to the model, and verify recovery without supplying any
scenario answer. Keep strict reply-value checks and independent grading.

Read-only review also identified two narrower gaps: updates have no original
record baseline to protect valid fields omitted from the change plan; and the
controller waits for a banner/error before invoking a guard that also supports
record-readback evidence, making that fallback unreachable without a banner.
Current lab saves normally display a banner. These gaps are not passing checks.

The temporary test servers/browsers close after each attempt. Production port
8877 and the continuous worker have not been relaunched during this revision.
The active continuation is recorded in `.claude/HANDOFF.md` per the user's
long-session handoff instruction.
