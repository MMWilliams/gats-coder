# Explicit checkpoint records and reasoning retirement

Plan before implementation,2026-11-04. Source: actual SMALL07 independent audit
and user requirements for accurate durable memory, independent verification and
no human task coaching. SMALL07 used12prose-only checkpoints, zero work records,
missed one person, repeated another and falsely claimed completion. Checkpoint39
contained conflicting model-authored summary and pre-checkpoint thinking. This
change neither infers facts nor declares browser success.

| Requirement/risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Retire checkpoint-phase thinking | SMALL07 checkpoint39; explicit context retirement | Context/provider regressions native/JSON x compat modes | Only successful sole checkpoint assistant thinking is removed from copied active history; original logs, exact args/IDs/content/JSON metadata/receipt and other groups remain intact | Pending |
| Model selects durable retained records | Actual07zero records; accurate memory request | New checkpoint-record SQLite/schema checks | Optional ordered unique record_keys reference existing same-scope exactly cited records; unknown/duplicate/note-only/corrupt evidence reject atomically; no automatic key/fact/status selection | Pending |
| Observed UI cannot be retired with prose alone | Actual07forgetting; generic managed browser contract | Managed admission tests including voluntary early checkpoints | Managed UI observations require nonempty record_keys before checkpoint write; unmanaged/no-UI planning stays compatible | Pending |
| Advertise valid checkpoint prerequisites | Actual07zero records despite12checkpoints; stated storage precondition | Ready-tool regression | After managed UI, checkpoint is not offered until a successful model-selected store/read has shown at least one source-backed record; note-only/source reads do not qualify, no key/value selection is performed | Pending |
| Explicit bounded readback | User verification and context/resource limits | Pending-read tests with real returned records | Aggregate retained record data bounded to12000escaped JSON chars; ALL selected records must actually be returned by successful post-checkpoint work_read before UI resumes; unrelated/failed/empty/earlier reads and work_source do not unlock | Pending |
| No bypass or mutation during readback | Inferred phase integrity; actual08 credential loop | Direct/batched call admission and real BrowserAgent tests | Pending phase admits only work_read/work_source; no browser action, credential listing, new checkpoint or store until matching readback; actual resource cleanup remains independent | Passed in current 140-check gate |
| Peer updates cannot invalidate the bounded read path | Independent review of post-checkpoint record growth | Pinned-revision/peer-update/pagination/corruption tests | Explicit work_read(checkpoint_id) returns exact model-selected historical revisions from saved revision rows; hash checks bind readback to the receipt, current reads stay current, changed current data cannot silently satisfy snapshot readback | Pending |
| Exact protocol/integrity | Existing native/JSON grouping, receipts and private scopes | Existing context/notebook/privacy suites plus new key/hash tests | Exact ordered args match receipt; sole registered receipt only; mixed/failed/forged groups cannot retire/reset; record revision/hash and source support retained without semantic completion claims | Pending |
| Actual integration | Existing Chromium and controller invariants | Real BrowserAgent+Chromium checkpoint/store/read/resume sequence and wrapper projection | Calls are model-selected and dispatched exactly; readback precedes resumed browser actions; no grader feedback or hidden facts | Pending |
| Model reliability remains separately measured | User one prompt/no help, previous failed07 | Fresh fixed-profile SMALL08 only after all source/tests freeze |12exact once, truthful genuine final, no extras, one post-stop grade and independent raw/source/DB audit | Pending |

Use `C:\Users\reese\miniconda3\python.exe -m pytest` from the repository with
warnings treated as errors. Add regressions against current behavior first;
preserve failures and original acceptance assertions. Existing exact checkpoint
group assertions change only for the explicitly retired thinking field and new
optional record metadata. Bounded record selection is a mechanical storage/read
contract, not evidence that the model selected every necessary fact correctly.
No inference runs while runtime/UI/harness/grader/prompt files are changing.

Discovery: source integrity must also hold for returned record readback, not only
for a later work_source call. A corrupted saved source now blocks returning its
dependent record. The prior atomicity test is strengthened to assert this error
AND that the original row remains in SQLite for forensic inspection; no record
is deleted or silently repaired. The no-argument commit hook remains compatible
and is bound internally to the actual last notebook receipt.

Independent review found that accepting enlarged peer revisions could defeat the
checkpoint-time12kbound. The selected revisions therefore remain explicitly
readable via checkpoint_id, tagged historical; no hidden automatic snapshot read
or key selection occurs. Pending readback credits actual returned records whose
hashes match the receipt. A changed current read is allowed and returned faithfully,
but does not count as the required snapshot. Pagination credits only returned keys.

## Actual08 and complete memory-phase admission

Pre-change plan: actual08stored one valid Riley record but made147consecutive
credential-list calls during maintenance,0/12messages and no checkpoint/final.
Independent audit reconstructed160histories/menus/actions,23sources and111frozen
files. Admission followed its old rule, whose close/credential exceptions let
the idle loop move to another browser tool.

Memory maintenance will now admit ONLY notebook tools, with existing citation,
record-readiness and repeated-write guards. Pending readback admits ONLY
work_read/work_source. Close, credential listing and every other browser tool
pause before RPC. Ordinary actions outside maintenance and actual resource
cleanup remain available. No task facts, recipients or completion are inferred.
New tests/test_browser_memory_phase.py must fail before the change, then pass
menu/direct-dispatch and reset/readback checks. Old one-close-quota tests adopt
the stronger all-browser-paused invariant; archived cohorts are unchanged.
Fresh SMALL09 requires a new complete freeze and independent acceptance.

Software result, 2026-11-04: all five new memory-phase cases failed before the
admission change. After the change, the following command completed with
140 passed, zero failures/errors/skips, in 14.680 seconds, with warnings treated
as errors. The cases cover menu and direct-call admission, actual Chromium
store/checkpoint/readback/resume, exact record pins, peer revisions, provenance,
native/JSON history and independent resource cleanup.
The initial matrix's software rows are satisfied by this gate; its autonomous
model row remains failed for SMALL08 and pending for the current source.

```powershell
& C:/Users/reese/miniconda3/python.exe -m pytest -q tests/test_browser_memory_phase.py tests/test_browser_checkpoint_records.py tests/test_browser_evidence_recovery.py tests/test_browser_work_integration.py tests/test_browser_context.py tests/test_browser_work.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-memory-phase-20261104-01/final-first.xml
```

Before/after XML is in `C:/Users/reese/outputs/ledger-memory-phase-20261104-01`.
At this software gate the changed source had no autonomous model trial. Frozen SMALL08 remains
failed at 0/12; its single successful cited record did not exercise checkpoint
readback. A new snapshot and SMALL09 are required, with no live assistance and
one post-stop grade. Do not reinterpret software checks as task completion.

An independent read-only review found no software blocker or further material
test gap. It verified the shared pre-dispatch admission guard, matching menu
policy, readback hash requirement, independent direct host cleanup and both XML
results. That review performed no source edits, inference or grading. Autonomous
SMALL09 was unexecuted at that review; its subsequent outcome is recorded below.

Subsequent actual SMALL09 ran from a new immutable111-file snapshot04 with the
same prompt, seed, model/server/browser dependencies and160-tool profile. It
stopped after149.19seconds, with0/12greetings, no model final and exact dispatch/
source checks. It made three successful cited stores, then146failed work_read
calls using its task scope as checkpoint_id despite no checkpoint existing.
No checkpoint/readback occurred; the final143calls repeated that same failed
read. Work-only admission behaved as specified but did not establish useful
recovery. No medium/large trial is authorized by this result. Independent audit
is pending; artifacts remain at
`C:/Users/reese/outputs/ledger-directory-greetings-20261103-09`.

Next contract design is pending: expose only actual model-authored checkpoint
identifiers in the model's historical-read tool choices, keep current reads
available, distinguish scope from checkpoint IDs, and handle deterministic
argument errors without repairing arguments or inferring task progress. No such
runtime change was made during SMALL09 or the separate frozen04paired pilot.
