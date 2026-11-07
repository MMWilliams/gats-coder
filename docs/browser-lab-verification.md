# Browser lab verification plan

| Requirement / risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Local functional login/chat/forms/catalog | User request | backend unit tests and real browser integration | Correct login accepted, bad login rejected, required fields validated, data/chat persisted | Passed HTTP tests and real Chromium intake workflow |
| Random UI per refresh without losing task | User request | browser refresh across seeds | Multiple layout/field/id variants; task id/messages unchanged; replay seed reproducible | Passed seeds 7/31/90 and refresh persistence |
| Cross-chat instructions and form/lookup work | User request | local model live rounds | Actual browser input and clicks; independently graded stored results correct | Failed so far: exact form saved, confirmation abbreviated; current run ongoing |
| Local persistent memory and conversation separation | User request | runner memory tests and restart | Facts sourced by contact/thread; survives restart; no cross-contact leakage | Passed persistence/source/contact boundary tests; cross-round model use unverified |
| Continual practice, observable controls | User request | start/stop and bounded live run | Worker status updates, rounds logged, stop works, no duplicate workers | Controls tested live and through subprocess tests; extended continuous acceptance pending |
| Honest grading and no answer shortcut | Engineering invariant | source review, wrong-field/recipient tests | Model has UI tools only; grader isolated; wrong results fail despite model claims | Passed source review/tests; incorrect model confirmations rejected live |

This generates repeatable practice/evaluation data, not automatic weight updates.
Large seed space is presentation diversity, not proven generalization across
millions of independent websites. All people/accounts/data here are synthetic.

## Web suite execution, 2026-11-02

From `C:\Users\reese\gats-coder`, this command exited 0:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py --tb=short
```

**157 passed in 72.84s**, no failures or skips. Separately,
`python -m pytest -q tests/test_web.py --tb=short` exited 0: **3 passed**.
These 160 tests cover the scoped web/browser/MCP/chat/CLI suite, not the entire
repository. Earlier full-suite baseline failures in `docs/browser-verification.md`
were not rerun here.

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_lab.check_ui --headless --output 'C:\Users\reese\outputs\ledger-browser-lab-ui-suite-20261102-03'
node --check experiments/browser_lab/static/app.js
```

Both exited 0. Isolated Chromium performed 28 actions and passed all five
independent checks: exact record, no duplicate/unrequested records, correct
recipient confirmation, and conversation separation. Trusted events: 8 input,
15 click, 8 change, 4 submit. Seeds 7/31/90 changed IDs/order/layout while
preserving source data; refresh preserved the saved request and reply.
Report, logs and six reviewed screenshots are in the directory above. Temporary
SQLite and ephemeral port 50551 kept live port 8877 intact. Direct script
invocation initially failed Python imports; use the successful `-m` command.

Operator desktop/mobile screenshots under
`outputs/ledger-browser-lab-operator-20261102` were inspected separately:
390px mobile had no horizontal overflow, 9B default was present, and all seven
round-changing controls disabled while the worker ran.

Updated matrix outcomes: functional login/forms/chat and UI randomization
passed; sourced memory persistence/contact separation tests passed; OS-lock
singleton, stale-PID and external-worker controller tests passed; live stop/start
worked. Cross-round model memory use and extended continuous acceptance remain
unverified. Source review found no model-accessible API/evaluate/file shortcut.

Conclusion: **automated web suite passed; live-model acceptance failed so far**.
The 8B attempts did not complete the form. Latest 9B attempt saved the exact
correct record but shortened the product name in its confirmation, which the
independent grader correctly rejected. Deterministic UI checks do not prove
model task completion. Current model evidence is under
`%USERPROFILE%\.ledger\browser-lab\runs`.

Later explicit no-help benchmark: [unassisted results](browser-lab-unassisted.md).
One of six saved-data checks passed; none of the successful tasks ended with
the model declaring completion. No mid-run help, model changes, grader feedback
or retries were supplied. This does not change the earlier automated suite's
passing result or establish overall model acceptance.

## Reliability revision regression check, 2026-11-02

The following scoped suite ran against the reliability revision while its third
model smoke test was running. No source files, benchmark data or model state
were modified by this verification. From `C:\Users\reese\gats-coder`:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py tests/test_web.py tests/test_browser_lab_reliable.py tests/test_browser_lab_evidence.py tests/test_browser_lab_guards.py --tb=short
```

Exit 0: **236 passed in 74.05s**, no failures or skips. This includes all 76
new controller/evidence/guard checks; they are not additional to the 236 total.
The intent-stage tests retain required create/appointment fields, reject
unquoted update IDs and preinvented new IDs, bind plan operation/source/recipient
to intent, and retain the zero-Send-click assertion when the active recipient
changes after typing. Wrong save receipts and missing catalog observations
still cannot authorize a reply.

Existing browser game regressions were checked separately:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_chess.py tests/test_browser_speed_chess.py tests/test_browser_speed_go.py tests/test_go_rules.py --tb=short
```

Exit 0: **82 passed in 2.13s**, no failures or skips. These are software
regressions, not newly played model games.

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_lab.check_ui --headless --output 'C:\Users\reese\outputs\ledger-browser-lab-ui-suite-20261102-guarded03'
node --check experiments/browser_lab/static/app.js
```

Both exited 0. The deterministic real-Chromium workflow used isolated temporary
data on port 62879, performed 28 actions, and passed all five independent saved
data checks. Trusted events: 8 input, 15 click, 8 change, 4 submit. Seeds 7/31/90
changed layout/field order/IDs, and refresh preserved the request and reply.
All six generated screenshots were reviewed. The evidence directory contains
`report.json`, `actions.json`, `trusted-events.json` and the screenshots.

No unrelated full-repository tests were run. Previously documented hardbench
collection errors and missing-pyflakes failures in `tests/test_improve.py`
remain historical baseline findings in `browser-verification.md`; this scoped
passing run does not resolve or reclassify them. These checks make no model
acceptance claim; model smoke and benchmark outcomes must be reported separately.

## Memory integration scoped check, 2026-11-02

After the memory integration and final controller fixes, this command exited 0:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py tests/test_web.py tests/test_browser_lab_reliable.py tests/test_browser_lab_evidence.py tests/test_browser_lab_guards.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py --tb=short
```

**291 passed in 37.06s**, no failures or skips. This was the combined total at that revision,
including the earlier applicable tests and the added memory/controller checks.
No source files were edited while this final suite and the fresh model runs
were underway.

The independent memory integration tests use two real loopback HTTP origins,
rendered incoming/outgoing messages, repeated message IDs across tasks and
contacts, exact Unicode addresses, and a reopened SQLite store. They verify
current-task isolation, explicit prior-task retrieval, full source citations,
outgoing rejection, and a newer correction remaining current after an old page
is revisited. Their first run exposed a cross-task conflict leak; the memory
implementation was corrected while the isolation expectation was retained.
The query uses different wording with overlapping field terms, which tests
lexical retrieval rather than an LLM's semantic understanding.

Controller regressions also check that a rejected revision cannot submit an
older accepted plan and that restarting a completed lookup cannot send its
reply again. Stored save/delivery outcomes block repeated writes after restart;
automatic recovery of a saved-but-unsent task is not established by these tests.
The fresh model runs and unchanged independent grader remain separate evidence.

## Delivery reliability final scoped check, 2026-11-02

The final frozen revision includes exact result construction from the accepted
plan and observed receipt ID, pending-delivery checkpoints and reconciliation,
post-commit edit restrictions, and persisted reference caches. This command
ran while the fresh intake/memory model pair ran, with no source edits:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py tests/test_web.py tests/test_browser_lab_reliable.py tests/test_browser_lab_evidence.py tests/test_browser_lab_guards.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py tests/test_browser_lab_delivery.py --tb=short
```

Exit 0: **311 passed in 45.00s**, no failures or skips. This supersedes the
earlier scoped totals for the final revision; it includes the 141 focused
controller/delivery/guard/memory checks, 8 evidence checks, 2 independent
rendered-memory integration checks, and the existing 160 scoped web checks.

The added delivery tests require exact selected Unicode values, canonical
accepted-plan data, a real receipt for mutation IDs, the correct recipient,
no post-commit field edits, and no repeated Send click when a previous delivery
is observed after a capture timeout. Unknown delivery remains pending and
cannot blindly resend or change payload. Restored outcomes and uncertain
attempts cannot automatically write. These are software regression results;
the model pair's unchanged-grader outcomes must still be reported separately.

## Action schema and pre-plan observation checks, 2026-11-02

The next frozen revision narrows each action to its legal currently rendered
targets, retains actual wizard fields observed before the first intent/plan,
and uses submitted dropdown display labels for selected reply fields. The
following full scoped command ran while the fresh six-case model benchmark
was running. It made no model calls and changed no runtime source files:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py tests/test_web.py tests/test_browser_lab_reliable.py tests/test_browser_lab_evidence.py tests/test_browser_lab_guards.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py tests/test_browser_lab_delivery.py tests/test_browser_lab_actions.py --tb=short
```

Exit 0: **345 passed in 39.27s**, no failures or skips. This is the combined
scoped total for this revision, not an additional count on top of earlier
suites. The controller/delivery subset separately passed 75 tests in 5.26s.

Schema assertions now inspect the disjoint action branches. Submit/Send tests
provide actual visible form/chat controls before expecting those actions to
be offered. Login still excludes stale/disabled targets; click and type now
have separate target sets. Mutation-plan fixtures use selected reply fields;
lookup fixtures retain literal result values. Existing wrong-recipient,
zero-Send-click race, receipt, uncertain-delivery, private-field exclusion and
duplicate-send protections remain intact.

The new controller regression captures filled page-one fields before any
intent, then captures page two and accepts the first intent/plan. Correct
actual values remain available to submission; a mismatched observed email
still fails, proving that a proposed plan does not replace observed data.
Another regression submits a dropdown's native ID with its visible label,
then requires result delivery to use the immutable receipted display label
without exposing private or unselected fields.

These are software and browser-integration checks. They do not establish
local-model task acceptance; the six-case benchmark retains its separate
unchanged grader, case outcomes, source hashes and memory-use audit.

## Workflow prerequisites and restart-retrieval harness, 2026-11-02

The subsequent frozen revision adds workflow prerequisites before form edits
and an isolated two-phase memory-retrieval harness. The complete scoped suite,
including the 25 phase checks and 15 standalone memory-harness checks, ran
while the fresh six-case benchmark was active:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py tests/test_web.py tests/test_browser_lab_reliable.py tests/test_browser_lab_evidence.py tests/test_browser_lab_guards.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py tests/test_browser_lab_delivery.py tests/test_browser_lab_actions.py tests/test_browser_lab_phases.py tests/test_browser_memory_recall.py --tb=short
```

Exit 0: **385 passed in 48.77s**, no failures or skips. This combined total
includes the previous 345 scoped checks and the 40 additional checks. No
runtime source files were edited, and this verification made no model calls.

The phase checks reject form edits and wizard progression before an accepted
plan, require a completed source scan before later workflow stages, retain
login/reference-reading controls, preserve preobserved actual fields, and keep
rejected plan revisions blocked until corrected. Their scan checkpoint tests
cover restart persistence and reset on a genuinely new task.

The standalone memory-harness tests use a scripted model client and actual
SQLite. They verify that phase two reopens local storage without receiving old
source values or IDs in its initial context, requires explicit history recall,
rejects foreign/forged citations, and grades once only after both phases end.
Fixed decision bounds record partial failures rather than extending or retrying
them. These tests validate the harness and persistence boundary; they do not
claim that the real local model independently completed storage and retrieval.
Actual model results remain separate evidence.
