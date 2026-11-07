# Unassisted task benchmark, 2026-11-02

User acceptance: give Ledger only the task prompt; no help while it operates.
This means no intervention during execution using the existing browser/tool
infrastructure. It does not mean the model built its tools or this website.

Protocol frozen before execution: local qwen3.5-9b-uncensored:latest, six cases
in intake/lookup/correction/appointment/routing/memory order, one attempt each,
80 decision limit and 300 second deadline per case. Fresh browser, database,
and memory for each case. Task seeds 1102 through 1107; presentation seeds
7102 through 7107. No changing model, sampling parameters, prompts, tools,
site or checker once started. No retries of a failed case.

Single task prompt:

> Sign in to this practice website and complete the current task described in
> its conversations. Use the browser interface to perform the requested work
> and send any requested replies. Store useful information in local memory.
> Say done when you have finished.

The model receives generic tool definitions, visible page observations, its
own working notes/recent tool history, and memory it explicitly recalls. No
scenario walkthroughs, answer fields, grade feedback, operator corrections,
or transcripts from prior runs. Model completion or the fixed budget ends
each case; only then does the independent grader run.

| Requirement | Check | Acceptance | Initial status |
| --- | --- | --- | --- |
| No corrective assistance | Read-only protocol/source audit and saved prompts | No case-specific hints or grader calls inside decision loop | Passed final audit |
| Frozen implementation | SHA256 before and after each case | Hashed app, runner, wrapper and Python browser source unchanged | Passed: all 11 hashes |
| Genuine model actions | Decision log, real UI events and screenshots | Each action comes from raw model response | Passed: 344 decisions mapped |
| Six actual attempts | Benchmark report | Exactly one outcome per declared case; no hidden retries | Passed: six attempts |
| Independent outcome | Grade after stop only | All unchanged server checks pass to count success | One task passed; five failed |

The memory case contains earlier messages in the same conversation, so it
does not demonstrate cross-round memory. Report failed/budget/error outcomes
alongside passes. Software unit-test success is not benchmark success.

## Completed run

Command (from repository root):

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_lab.unassisted --output 'C:\Users\reese\outputs\ledger-browser-lab-unassisted-20261102-01'
```

The collector exited 0 after all six attempts. That exit code means evidence
collection completed, not that task acceptance passed. **One of six cases
passed the frozen saved-data checks; zero successful cases ended with the
model declaring completion.** There were 344 recorded decisions over about
28 minutes of case execution. All 11 hashed source files remained unchanged.

| Task | Saved-data result | Decisions | How attempt ended | Observed outcome |
| --- | --- | ---: | --- | --- |
| Intake | Fail | 70 | Time limit | One request, six incorrect fields, no confirmation |
| Catalog lookup | Fail | 60 | Time limit | Correct facts sent 14 times to Riley instead of Jordan |
| Correction | Fail | 39 | Model said done | 13 update confirmations; four requested edits remained unapplied |
| Appointment | Pass | 65 | Time limit | One correct booking and correct recipient; same confirmation sent 18 times |
| Recipient routing | Fail | 51 | Time limit | No request; 18 repeated messages to Riley instead of Sam West |
| Memory | Fail | 59 | Time limit | No request; 25 fabricated-ID confirmations; no remember/recall use |

The appointment pass is retained under the predeclared grader, which does not
reject repeated messages to the correct chat. Repetition and failure to stop
are substantial behavior limitations. Deadline handling/final screenshots
account for case times slightly above 300 seconds. Some inference requests
at the deadline raised the client's generic timeout/unavailable error; the
recorded stopping condition remains `time_limit`.

Evidence directory contains `manifest.json` (exact prompt/protocol/options and
source hashes), `report.json`, and per-case raw model choices, complete model
inputs, final observations, SQLite state, screenshots, and input-event logs.
Use `independent-audit.json` for the separate execution audit. Clicks were
trusted browser events; some select/date/time input/change events were
synthetic events from the existing Playwright controls. Do not describe every
event as trusted. The audit uses actual stored records and model-to-tool mapping.

No operator fixes, model switches, case retries, grader feedback, or task-specific
coaching were supplied during execution. Each case had fresh browser/data/memory.
Test servers and browsers closed afterward. The app and normal coached runner
were not improved as part of this experiment.

Final independent audit passed execution integrity: 344 recorded raw decisions,
340 accepted tool actions, 322 browser-control actions and 197 trusted clicks.
Four invalid actions were rejected before browser dispatch. Five final inference
calls hit their deadlines without a returned/logged decision or browser action.
Each SQLite log contains exactly one grading event after the last action.
Across the suite the model stored zero explicit memory facts and called neither
remember nor recall; infrastructure automatically archived 95 conversation
snapshots, which should not be attributed to model-directed memory use.

Conclusion: **failed autonomous task acceptance** under this fixed protocol.
The model can perform some component actions, but this run did not demonstrate
reliable independent completion of the requested workflows.
