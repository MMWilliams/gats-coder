# Submission readiness verification

Scope: diagnose current UI evidence against the model-authored accepted plan,
without authorizing a write, choosing missing values, or changing update baselines.
This is guarded-controller software assistance. It is not evidence of unaided
model performance or a replacement for the separate primitive-only model trial.

Public failure evidence: `ledger-browser-lab-guarded-suite-20261102-02`,
`03-correction/decisions.jsonl`: step 6 accepted only Item/Quantity/Status; the
quoted instruction requested Quantity/Priority/Due date/Notes. Steps 11/14/15
edited the three omitted fields. Step 16 and 33 subsequent submits were correctly
blocked, but submit remained offered and the workflow stage still instructed
performing the accepted plan. The unchanged original record proves the guard
must be preserved. `04-appointment/decisions.jsonl`: all five planned fields were
filled by step 17; offline replay authorized step 18, yet the model navigated
instead of submitting. No private grader expectations supply runtime values.

From `C:\Users\reese\gats-coder`, check command:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_lab_readiness.py --tb=short
```

| Requirement / risk | Independent source | Runnable checks | Explicit pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Readiness cannot authorize or mutate observations, baselines, receipts, or pending submission | Existing precheck/receipt boundary; requested side-effect-free API | readiness side-effect tests | Complete guard state unchanged after ready and blocked queries; only precheck establishes pending | Passed |
| Unplanned update edits block both offered and direct submission | Correction steps 6/11/14/15/16 | partial-plan drift controller test | No submit branch; runtime rejects before browser call; issue includes original/current values and unchanged accepted plan | Passed; original schema assertion failed before fix |
| Navigation or repeated same plan cannot waive drift | Correction 34 repeated rejected submits | navigation/same-plan recovery test | Reopened editor remains blocked; original baseline retained | Passed |
| Explicit model revision or restoration may recover only with actual valid fields | Source-bound plan authorization invariant | revision/mismatch/restoration tests | Expanded plan alone does not fix mismatching fields; matching expanded plan or restored unplanned value permits submit | Passed |
| Cached wizard evidence cannot invent unseen values or mix record editors | Existing wizard and selected-record contracts | wizard/unobserved/wrong-record tests | Unseen, mismatched, native-invalid and wrong-editor inputs stay blocked; matching observed prior page passes | Passed |
| A completed appointment has explicit ready-to-submit context | Appointment step 18 offline replay | appointment context test | Submit offered with explicit ready stage, while context creates no pending authority | Passed |
| Final-submit availability and receipt/lookup restrictions remain intact | Existing action schema and delivery contracts | no-final-button, committed, lookup tests plus existing guarded suites | Wizard Next is not submit; committed/lookup tasks cannot submit; no baseline/receipt regression | Passed |

Pre-change: new readiness suite **17 failed, 1 passed in 0.63s**, exit 1.
The two substantive schema assertions exposed submit offered for unplanned drift
and mismatched fields; the other new failures identified the missing readiness
API/context. The existing final-button exclusion already passed.

Final affected command:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_lab_readiness.py tests/test_browser_lab_guards.py tests/test_browser_lab_reliable.py tests/test_browser_lab_phases.py tests/test_browser_lab_actions.py tests/test_browser_lab_delivery.py --tb=short
```

**194 passed in 9.40s**, exit 0, no skips. Two existing tests were updated because
they expected submit immediately after accepting a plan despite unobserved or
unfilled fields. They still assert editing/wizard/fill unlocks, and now also prove
submit remains absent until actual matching form values are supplied.

Offline replay of the saved public observations/plans through a fresh TaskGuard
also passed: correction step 16 returns exactly three `unplanned_change` issues
(Due date, Priority, Notes) with the original/current UI values; appointment step
18 returns ready with no issues. Both inspections leave the entire guard state
unchanged. Replay does not run the model, browser, server APIs or private grader.

Implementation: `submit_readiness` validates an isolated copy using the same
checks as `precheck_submit`; only precheck changes live submission authority.
Schema hides invalid submit, context prioritizes explicit revision/restoration,
and all read/edit tools needed for recovery remain available. Current readiness
is recomputed from UI evidence, not inferred from clearing an old error. No plan
fields are automatically added or baselines overwritten. Update instructions
now include every requested edit plus unchanged values selected for reply facts.

Software readiness checks are verified. No live model calls are part of these
checks; semantic plan completeness and autonomous task success remain separate
behavioral acceptance requirements. The new primitive-only trial uses its own
controller and does not receive these guarded workflow/readiness hints.
