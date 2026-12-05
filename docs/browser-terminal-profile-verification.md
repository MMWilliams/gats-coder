# Opt-in terminal completion profile

Source: current handoff, SMALL18's answer-only output exhaustion, and the parent's
approved `task_finish-v1` API. This is a separate experiment, not evidence that the
model will choose correct actions. The public task, budgets, private grader and
legacy finalization remain unchanged outside the explicit profile.

| Requirement / material risk | Source | Runnable check | Explicit pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Strict protocol before side effects | Approved API | Invalid values at BrowserChat/CLI/probe | Only exact legacy/task_finish-v1 strings; no files/factories/server for invalid values | 10 invalid cases pass |
| Legacy default call shapes and router remain intact | Existing normal launch contract | Legacy strict factory/Agent and CLI captures, actual HTTP router | No added optional kwargs/attrs for legacy custom models; identical router schema/options | Pass |
| Opt-in reaches model before preflight and Agent | Approved wiring | Native/JSON BrowserChat with actual LocalOllama/Agent and scripted HTTP | Mode propagated, task_finish tool offered; exact model args/IDs/receipt retained | Both transports pass |
| Probe terminal accounting survives controller close | Approved capture contract | Actual loopback provider, isolated real SQLite lab | Exact ordered terminal attempts/results captured before close; no fabricated model final | Pass |
| False completed claim cannot satisfy task | Independent existing grader | Native/JSON terminal reports with zero outreach | One post-stop grade rejects completed/blocked/incomplete claims; zero messages stays0/12 | Five real SQLite cases pass |
| Invalid terminal attempt can recover without hidden dispatch | Parent clarification | Native invalid then corrected finish | Both attempts/receipts retained, one accepted event, raw/UI/terminal reconciliation exact | Pass |
| Intercepted finish cannot bypass deadline | Existing collector deadline | UIBrowser before_tool_dispatch deadline test | Finish deadline checked before broker; normal boundaries unchanged; UI.call cannot execute finish | Pass |
| CLI/probe selection explicit and truthful | Approved API | Omitted/legacy/opt-in flag captures and result fields | Legacy keywords omitted where required; selected protocol recorded, no coercion | Pass |
| Internal exception cleanup must retain actual terminal error receipts | Parent/independent lifecycle review | Invalid native finish then real HTTP503 | Rejected event survives BrowserChat's internal clear; no finish accepted, private grade still fails | Fail-first captured; focused pass |
| Observation failure must not prevent private cleanup | Parent/independent cleanup review | Bare and wrapped observer exceptions | Browser/Agent discarded, browser closed, observer unregistered on close; no legacy callback | Bare and wrapped fail-first checks captured; final wrapper delegates directly to production cleanup |
| Malformed raw native envelopes must not crash post-stop analysis | Parent/independent malformed-batch review | None/string function and non-dict call evidence | Raw bad calls retained explicitly and cannot reconcile to nonexistent UI dispatch | Four first failures captured; focused pass |

Evidence goes to NEW `C:/Users/reese/outputs/ledger-terminal-profile-20261104-01`.
First run before owned runtime edits:

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_terminal_profiles.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-terminal-profile-20261104-01\fail-before.xml
```

Only normal profile/probe wiring is owned here. Root owns BrowserAgent/provider
protocol behavior; the independent owner implements browser_terminal.py. Tests
use scripted local HTTP and a new temporary SQLite lab. No actual model inference,
existing lab access, historical trial rewrite, public prompt change or grader
semantic change is permitted.

API and evidence semantics:

- `BrowserChat(..., completion_protocol='legacy')` uses the shared strict validator
  before path/factory side effects. Normal config forwards the field only if
  explicitly present. The actor receives the opt-in model attribute before
  preflight and the opt-in Agent keyword; legacy custom factories/Agents keep
  their old call shapes. The router remains unchanged.
- The probe's `--completion-protocol` selects legacy or task_finish-v1, forwarding
  only opt-in mode to its production controller. Manifest/result record the
  selection. The actor authors status completed/blocked/incomplete and a concise
  summary; the broker only validates syntax and issues its own receipt.
- The collector retains `completion_channel`, `terminal_decision`,
  `terminal_receipt`, `terminal_call`, `terminal_events` and `model_terminal_calls`.
  Raw native IDs/argument strings and raw JSON content remain available. Ordered
  rejected attempts may precede exactly one accepted terminal event; every rejected
  event needs its actual TOOL ERROR receipt. The accepted event must match the
  exact authored call, decision and broker receipt. No outcome is inferred from
  those claims.
- `model_final` stays null in the new mode; no synthetic assistant final is added.
  A completed claim with exactly matching returned report still requires the same
  independent private grade, UI dispatch, secrecy, session and source-integrity
  criteria. A syntax-valid false completed claim with no outreach stays0/12.
- Terminal calls are intercepted by Agent, so they are reconciled independently
  from UI events. The collector's before_tool_dispatch hook checks the same deadline
  for finish; direct UIBrowser.call still refuses finish as a UI tool. Existing
  URL/name/file boundaries apply to nonterminal dispatches. No tool quota changed.
- The opt-in collector observes a detached terminal-only snapshot immediately
  before BrowserChat discards Agent during internal clear/reset. The private
  observer cleans/captures metadata and never participates in model decisions or
  grading. Normal BrowserChat keeps no additional fact snapshot across clear;
  legacy never invokes the observer, and close unregisters it.

Saved initial evidence:

- `fail-before.xml`:23failures/3passes,26collected, no errors/skips,5.41seconds.
- `first-after.xml`:15failures/11passes. Five exposed that normal repl closes the
  controller before the probe's outer finally; capture moved into the opt-in
  wrapper lifecycle. Ten were new-test message wording mismatch while the shared
  helper settled; validation assertions remain strict and before side effects.
  The new fixture's initially guessed aborted status was corrected to the public
  protocol's incomplete, and its navigation declaration was added so its URL
  boundary case reaches that check. No existing test assertion was edited.
- `capture-fixed.xml`:26passes,4.54seconds.
- `malformed-fail-before.xml`:4failures for raw malformed envelopes; new-profile
  extraction now preserves them as malformed_call evidence. The legacy shared
  action helper is unchanged. `focused-final.xml`:30passes,4.48seconds.
- `internal-clear-fail-before.xml`:1failure proving a rejected finish receipt was
  lost after a subsequent HTTP503. `observer-cleanup-fail-before.xml`:1failure,
  1legacy pass. The private cleanup observer fixes actual receipt retention while
  production finally blocks still clear/close the context.
- `lifecycle-final.xml`:33passes,5.26seconds, no errors/skips.
- `affected-final.xml`:227passes,107.57seconds, no failures/errors/skips. This is
  the complete initial compatibility gate before the final wrapper cleanup fix.
- `wrapped-observer-fail-before.xml`:2failures showing wrapper pre-capture could
  prevent delegation to production cleanup. Redundant wrapper clear/close overrides
  were removed; inherited methods now delegate immediately to the production
  observer and finally blocks. The rejected-receipt internal-clear check remains.

Independent final source review found no remaining blocker after that cleanup fix.
`affected-review-final.xml` passed229checks in115.01seconds, exit0, with zero
failures/errors/skips. It includes all35 new profile checks plus the unchanged
legacy probe/normal-chat/profile/CLI tests. Exact command from the repository root:

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_terminal_profiles.py tests/test_browser_directory_greetings_probe.py tests/test_browser_chat.py tests/test_browser_chat_budget.py tests/test_browser_chat_provenance.py tests/test_browser_actor_profiles.py tests/test_browser_actor_transport_profiles.py tests/test_cli.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-terminal-profile-20261104-01\affected-review-final.xml
```

Runtime changes remain limited to the owned normal profile/probe wiring; root separately owns the
Agent protocol, broker and their checks. Software evidence is not autonomy proof.
