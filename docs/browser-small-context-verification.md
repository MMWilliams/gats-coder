# Small local actor context and resumable pauses

Requirements come from the remote-control request (2026-11-07), existing
provider admission seals, and the checkpoint/pinned-readback contracts.

Measured before editing: the installed MCP exposes 41 browser/notebook tools.
A fresh JSON request with those declarations estimates 21,773 input tokens,
plus 1,089 uncertainty, 8,192 output and 2,048 recovery = 33,102 against 32,768.
It immediately enters checkpoint-only recovery. The historical regression
fixture contains 28 tools and does not cover this runtime roster. No inference
or external page navigation was used to obtain these measurements.

| Requirement/risk | Source | Runnable check | Pass criterion | Status |
| --- | --- | --- | --- | --- |
| Explicit small actor envelope fits the actual installed tool menu | User request; measured 41-tool startup | `python -B -m pytest -q tests/test_browser_small_context.py` | Full schema and original request retained; 2048 output cap; 32768 context; normal first admission | Pass,18 focused checks |
| Reserve headroom for the next observation before recovery is exhausted | Provider admission invariant | Same command, bounded headroom cases | Earlier checkpoint pressure, no increased context or weakened dispatch seals | Pass |
| Context/output exhaustion pauses rather than discarding the task/browser | User request | Same command, controller/agent pause-resume cases | Original task appears once; browser survives; explicit resume continues the existing transcript; no action dispatched from truncated output | Pass |
| Existing defaults, receipts, readback, credentials and recovery remain valid | Existing browser contract tests | `python -B -m pytest -q tests/test_browser_provider_budget.py tests/test_browser_provider_recovery.py tests/test_browser_provider_seals.py tests/test_browser_grammar_budget.py tests/test_browser_pinned_source_contract.py tests/test_browser_chat.py tests/test_browser_actor_profiles.py tests/test_browser_actor_transport_profiles.py tests/test_browser_terminal_protocol.py tests/test_browser_small_context.py` | Zero failures/errors/skips; default provider wire fixtures unchanged | Pass,247 checks |

New envelope settings are explicit actor-only configuration. They do not alter
router budgets, silently discard history, choose checkpoint sources or raise
the provider context limit. A paused task remains an incomplete task; resume
does not reset measured usage, waive required readback or retry unsafe actions.

For the remote worker use `LocalOllama(thinking=False, output_tokens=2048,
context_headroom=2048)` and `BrowserAgent(..., pause_on_output_limit=True)`.
The equivalent controller arguments are `actor_thinking=False`,
`actor_output_tokens=2048`, `actor_context_headroom=2048`, and
`pause_on_output_limit=True`. Legacy output-limit exceptions remain unchanged
unless this pause option is selected explicitly.

`context_status` exposes only state/reason/resumability and numeric provider
telemetry. `resume(progress=...)` resumes an in-memory paused task without
duplicating its user instruction or resetting provider rejection/recovery
budgets. This API does not promise recovery of active browser cookies after
process/desktop restart; the remote job store must separately retain the request
and indicate when a new authenticated browser is required.

Verification ran in `.claude/worktrees/ledger-remote-control` with
`C:/Users/reese/miniconda3/python.exe -B`, `--tb=short -W error`.
Before implementation all16 initial focused checks failed. The first combined
gate reported244 passes and one legacy output-exception failure; the behavior
was changed to explicit opt-in without changing the legacy assertion.
The combined rerun passed247 checks in48.28s. Two additional headroom/resume
checks are included in that total. After the final resume-error-redaction
adjustment, all18 focused checks passed again in3.24s. `git diff --check` passed.

Supplemental credential, real Chromium login, context/source-controller,
chat-budget, JSON replay and terminal-profile checks passed350 cases in145.36s,
with no failures/errors/skips:

```powershell
& C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_credentials.py tests/test_browser_login.py tests/test_browser_context.py tests/test_browser_source_context.py tests/test_browser_source_controller.py tests/test_browser_chat_budget.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py tests/test_browser_terminal_profiles.py --tb=short -W error
```

Conclusion: verified for the scoped software contracts above; live model task
completion and process-restart browser recovery are not established.

These are software contract checks with scripted model responses and the real
installed tool declarations. No live autonomous model task was used as acceptance
evidence. Large image/base64 inputs remain conservatively rejected; trustworthy
vision-token accounting is separate work. Native first-menu admission already
passed before this change, so the later native TextFree stop is not attributed
to the41-tool JSON startup issue without its request telemetry.
