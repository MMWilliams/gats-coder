# Provider context recovery: controller verification

This is the Browser/BrowserAgent portion of
`browser-provider-context-preflight.md`. The provider owner implements pure
request preparation, measured counters/uncertain estimates and bounded dispatch
admission. No model inference, task-specific hint, grader change, or archived
trial edit is part of this implementation.

Agreed interface before code: `context_assessment(messages, tools,
recovery=False)` returns `{state, admitted, telemetry}`. Normal pressure returns
`state=recovery, admitted=false`; a safe explicitly narrowed recovery request
returns `state=normal, admitted=true`; insufficient space returns false.
`chat(messages,tools,recovery=True)` enforces the same prepared-request budget.
Automatic `new_context_epoch()` is called only after actual exact registered sole
checkpoint retirement and the browser's commit hook. An explicit user `/clear`
also starts an epoch while preserving browser state and pending pinned readback.
Provider reserves initially bound
recovery to two actual provider attempts and 2048 generated tokens per epoch,
including fallback/failure; unknown failure usage exhausts that reserve.

| Requirement / risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Saved12 token pressure arrives before character overflow | SMALL12 audit:105951chars accepted32951tokens | New `tests/test_browser_provider_recovery.py` scripted measurement flow | High provider pressure narrows before next dispatch; unchanged ordinary unsafe request never reaches model | Pass: integrated-final.xml |
| No host-selected progress or source checkpoint | Explicit user/parent autonomy boundary | New sole-checkpoint and immutable receipt tests | Model chooses IDs/summary; exact call/receipt retained, only validated successful retirement starts epoch | Pass: integrated-final.xml |
| Failed/mixed recovery cannot execute UI or retire history | Existing exact call-group and wrapper dispatch contracts | New mixed/failed/ignored recovery tests | Every returned call gets logged Browser.call rejection/receipt; no checkpoint or UI mutation, no epoch reset | Pass: integrated-final.xml |
| Dynamic checkpoint declaration agrees with runtime | Current observed-UI nonempty selection precondition | New native/JSON/caller schema tests | Nonempty record/source selection required; caller constraints intersect, no ID/value auto-choice or widening | Pass: integrated-final.xml |
| Pending full pinned readback cannot be bypassed | Source/record checkpoint contract | New recovery/readback flow plus source/checkpoint suites | Only read/source tools after retirement; partial/unpinned reads cannot resume UI or enable another checkpoint | Pass: lower-compatibility-final.xml |
| Bounded reserve failure stops incomplete | Provider owner agreed two-attempt/2048 envelope | New scripted controller test plus provider integration | Insufficient/typed budget failure sends no further request; explicit incomplete result, no task completion inferred | Pass: integrated-final.xml |
| Explicit user clear starts a new provider epoch without bypass | Standalone browser CLI already supports `/clear` | New clear regression | Conversation/pressure reset; pending pins still prohibit UI and checkpoint | Pass: integrated-final.xml |
| Legacy models and normal browser flows stay compatible | Existing BrowserAgent two-argument model API | Existing context/native/JSON/work/controller suites | Models without assessment retain old call shape; normal tool/credential/privacy/lifecycle contracts pass | Pass: lower-compatibility-final.xml |

Tests run from `C:/Users/reese/gats-coder` using
`C:/Users/reese/miniconda3/python.exe -B -m pytest -q`, `--tb=short -W error`.
Baseline/final XML goes only to NEW
`C:/Users/reese/outputs/ledger-provider-recovery-20261104-01`.
Initial regressions must fail on unchanged lower Browser/Agent before the patch.
Software proof does not establish actual SMALL13 success; any inference requires
all owners frozen and root authorization with a new complete runtime.

## Executed evidence

- `fail-before.xml`: eight initial controller regressions failed on unchanged lower
  Browser/Agent (0.47s); `focused-first.xml`: the same eight passed after the patch.
- `clear-fail-before.xml`: the new explicit-clear regression failed because the
  method did not exist. `lower-focused.xml`: all twelve controller cases passed
  after adding it (0.32s).
- `lower-compatibility.xml`: 210 passed and 22 failed while the concurrently owned
  provider dependency was not import-ready; all 22 were the missing exported
  `ContextBudgetError`. The final gate below reruns all those cases after integration.
- `integrated-first.xml`: twelve passed and three new actual LocalOllama integration
  cases failed. A changed schema could produce ordinary `insufficient` even when
  checkpoint-only recovery fit. The controller now independently prepares and
  assesses the narrowed request for either ordinary pressure state; it never
  dispatches the refused ordinary request or retries a typed dispatch rejection.
- `integrated-second.xml`: thirteen passed and two failed. The initial integration
  fixture reported 21000 prompt tokens from a nearly empty conversation, yielding
  an unrealistically extreme measured ratio that correctly retained pressure after
  retirement. The fixture now contains actual prior notebook call/receipt groups
  representing accumulated work. `integrated-third.xml`: fourteen passed and one
  failed because that fixture initially overfilled JSON mode before its intended
  first snapshot. The prior-note length was reduced and an explicit initial normal
  admission assertion added. Expected checkpoint/receipt/epoch/readback behavior
  was not weakened.
- `integrated-final.xml`: **15 passed**, no failures/errors/skips, **0.59s**. Native
  and JSON tests use actual LocalOllama preparation, budget, decoding, BrowserAgent,
  Browser and SQLite notebook, with scripted HTTP responses and real usage fields.
  Both perform a model-selected source checkpoint, exact retirement, pinned source
  readback and continuation. Actual output caps are 8192/2048/8192/8192. A recovery
  response missing usage counters stops incomplete before dispatching its proposed
  checkpoint. These are deterministic integration tests, not model inference.
- `lower-compatibility-final.xml`: **235 passed**, no failures/errors/skips,
  **4.04s**, with warnings treated as errors. Command:

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_provider_recovery.py tests/test_browser_context.py tests/test_browser_source_context.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py tests/test_browser_source_controller.py tests/test_browser_checkpoint_records.py tests/test_browser_memory_phase.py tests/test_browser_work_references.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-provider-recovery-20261104-01\lower-compatibility-final.xml
```

Estimates remain conservative measurements, not an exact tokenizer guarantee.
Insufficient room, unavailable/caller-forbidden checkpoints, invalid model actions,
or exhausted recovery reserves stop incomplete. No checkpoint IDs, summaries,
progress, recipients or facts are selected by the host.
