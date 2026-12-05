# Explicit terminal broker contract

This module supplies a typed decision receipt, not completion verification. Root
owns BrowserAgent integration. Native/JSON transport, model calls, browser actions
and private graders are outside this focused change. No snapshots or old trial
artifacts may be edited or regraded.

The agreed API uses `legacy` and opt-in `task_finish-v1`, with `task_finish` status
`completed`, `blocked` or `incomplete` and a concise summary of 1..1024 characters.
The summary is preserved exactly and must have non-whitespace content. A longer
report belongs in artifacts; this broker never truncates it.

Root revised the initial proposed declaration BEFORE tests were written: omit
`pattern`. The existing compiler does not implement it, and pinned llama.cpp
documents restricted pattern support. The declaration advertises min/max length;
`validate_finish_arguments` supplies shared strict nonblank validation for native
dispatch and JSON decoding. Whitespace may satisfy provider grammar but cannot
issue a valid local terminal receipt. This is an explicit limitation, not a claim
of provider-enforced semantic validation. Source:
[pinned llama.cpp grammar limitations](https://github.com/ggml-org/llama.cpp/blob/b10969/grammars/README.md#L175).

| Requirement / material risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Protocol is an explicit strict enum | Parent API / terminal design | test_browser_terminal_contract.py protocol cases | Only exact strings legacy/task_finish-v1 accepted; no bool/numeric/coercion/subclass alias | Passed |
| Public declaration is bounded, independent and portable | Parent revised API / pinned grammar limitation | declaration cases | Exact tool/status/summary fields, 1024 max, required both, no extras or pattern; every result is detached | Passed |
| Shared strict argument semantics preserve model data | Parent API / design no repair | validation and Unicode/boundary cases | Exact dict/two fields/string statuses, nonblank summary, full 1..1024 characters; deep copy and no normalization/truncation | Passed |
| Receipt is an explicit model decision only | Design terminal mechanism | exact receipt cases | JSON protocol/tool/decision contains exactly model args; no effects, verification or inferred completion fields | Passed |
| Forged, mutated or replayed foreign results never authorize termination | Parent broker identity requirement | identity/mutation/foreign-broker cases | Only same issued object with exact unmodified result value and validated matching args accepted | Passed |
| Failed calls cannot corrupt existing issued decisions | Inferred retry/data-integrity risk | invalid-call and argument mutation cases | Bad input raises before publication; issued snapshots remain unchanged; caller mutations cannot rewrite a receipt | Passed |
| Contract module has no circular Browser dependency or effect adapter | Parent ownership boundary | import-source inspection and isolated focused suite | No browser.py import, no file/DB/model/browser/grader access; tests use only contract API | Passed: standard-library copy/json imports only |

Run from `C:/Users/reese/gats-coder`:

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_terminal_contract.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-terminal-contract-20261104-01\focused-final-error-contract.xml
```

The new tests were authored before `ledger/browser_terminal.py`. The initial
missing-module baseline is retained in `fail-before.xml`: **56 failed, 0 errors,
0 skipped**, in 0.549 seconds (JUnit duration). After implementation,
`focused-final.xml` records **56 passed, 0 errors, 0 skipped**; pytest reported
0.72 seconds. After aligning the invalid-protocol error with the public
`completion_protocol` argument name, `focused-final-error-contract.xml` again
records **56 passed, 0 errors, 0 skipped**; pytest reported 0.18 seconds. All runs
used the same focused command and `-W error`; only the XML destination changed.

The broker keeps a strong reference and a detached snapshot of each issued result
for its lifetime. An earlier valid result remains recognizable after a later
valid or invalid call, but cannot authorize different arguments. BrowserAgent
must create a fresh broker for each request to prevent cross-request replay.

A positive focused suite cannot establish terminal integration or autonomous
task success. A typed completed claim can still fail private truth, readback or
authorization checks. No model, browser, private grader or Docker run was used.
