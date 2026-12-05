# Explicit source checkpoint backend verification

Source: `docs/browser-source-checkpoint-plan.md`, SMALL10's three atomic literal
join rejections, and the existing notebook privacy/source/pin contracts. This is
the backend portion only; Browser controller coverage and native/JSON retirement
matching have separate owners. No model inference, grading, or old-output edits.

| Requirement / risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Preserve exact selected observations without parsed records | SMALL10 and explicit source plan | `tests/test_browser_source_checkpoint.py::test_source_only_checkpoint_preserves_selected_input_without_relaxing_literal_fields` | Explicit source_ids creates exact raw/hash pins, survives reopen, persists only selected source; joined literal fields still fail | Failed before; passes after |
| Scope/privacy/integrity/atomicity | Existing WorkNotebook source policy | New backend suite plus `tests/test_browser_work.py tests/test_browser_evidence_recovery.py` | Unknown/foreign/private/corrupt/duplicate selections leave all tables and previous checkpoint unchanged |156-case final backend gate passes |
| Bounded host-controlled data | Parent's accepted budget contract | New backend suite | Source raw readback envelopes <=48000 escaped JSON characters, records <=12000, combined <=min(60000,host context/2); no model override |156-case final backend gate passes |
| Complete exact pinned readback | Existing record-pins invariant, extended to sources | New backend suite | Bounded pages report checkpoint ID, exact pin, real offsets/length/view/page hash; persisted archive revalidated independently of cache; no unrelated/canonical source satisfies raw pin |156-case final backend gate passes; controller integration separately owned |
| Cached observations cannot mask corrupted archived record provenance | Independent source_context review | Four retained-record and five store-cache regressions in new suite | Mixed/record-only validation, current/pinned reads, fresh citation writes and inherited-field updates reject broken archive atomically while fresh observations remain usable |9 fail-before cases; final gate passes |
| Backward compatibility and catalogue | Current443 browser baseline | New suite plus work/checkpoint/reference tests | Legacy record receipts/read APIs stay unchanged; source-only receipts appear in scoped bounded catalogue; reads create no archive | Work/evidence/reference compatibility passes; full controller gate separately owned |

Test command, from `C:/Users/reese/gats-coder`:

```powershell
C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_source_checkpoint.py tests/test_browser_work.py tests/test_browser_checkpoint_records.py tests/test_browser_work_references.py tests/test_browser_evidence_recovery.py --tb=short -W error
```

## API fixed before implementation

`checkpoint(summary, next_step, record_keys=None, source_ids=None)` preserves
ordered explicit source selections (unique, up to20) independently of record
selection. Omitted legacy arguments remain omitted from receipts; an explicit
empty list is echoed. `retained_sources` pins identify source_id, raw view,
raw-v1 version, SHA256 and source character count. No fact, key, recipient or
progress is inferred. Only selected registered/saved same-scope redacted sources
are persisted, in the same transaction as the checkpoint.

The approved additional `source_record_sha256` pin covers the normalized validated
source record, including original origin/tool/time and canonical version metadata.
It prevents an archive metadata change from satisfying a raw-only hash. Older
sources missing a stored canonical view derive that same normalized view in memory;
neither ordinary nor pinned reads update their stored source row.

`work_source` gains optional checkpoint_id. It returns that checkpoint's exact
selected raw source view with `checkpoint_source` pin and existing page metadata;
the controller must explicitly gather actual returned coverage. Canonical view
cannot substitute for a selected raw pin. Current unpinned source reads retain
their existing behavior. `read_checkpoint` remains the historical receipt API.

Hidden host method `set_checkpoint_budget(context_chars)` sets the combined cap
to `min(60000, context_chars//2)`; default context is120000. The source cap measures
serialized pinned raw readback envelopes, not duplicate derived canonical text.
The archive still retains the original canonical version and metadata. Source
pages retain the existing16000-character response bound. Budget checks never
truncate, select, split, or repair the requested data automatically.

The combined budget bounds selected unique data and its full raw-view envelopes,
not unbounded repetition or arbitrary tiny-page requests chosen by the model.
Each returned page is bounded separately. A later smaller host context does not
invalidate an already saved pinned view; host limits apply to new retention.

## Executed evidence

- `outputs/ledger-source-checkpoints-20261104-01/fail-before.xml`: the first
  source-preservation regression failed on the original backend with source_ids
  rejected as an unknown argument; exit1, 1failure, 0.20s. Its earlier assertions
  verified that joined literals rejected and no archive existed.
- `backend-first.xml`:95pass/1failure. A new combined-budget fixture used a10000
  character cap larger than its actual serialized data. The fixture was corrected
  to8000 (host16000): raw source5000 plus record note3500 already exceed it before
  metadata, so the combined-bound assertion now has an independent lower bound.
  The expected rejection was retained.
- `backend-focused.xml`: **129passed, zero failures/errors/skips**, exit0,
  3.22s pytest. Includes40 source-checkpoint cases plus existing work, evidence and
  reference suites. Actual SQLite reopening, source deletion/corruption, metadata
  mutation while cached, atomic rollback, legacy rows, Unicode/paging and exact
  returned coverage metadata are exercised.
- Independent review then found that a selected record citing a separate cached
  source could hide corruption of that archived source. Its four variants
  (mixed/record-only, field/evidence) all failed before the fix, preserved in
  `cache-provenance-fail-before.xml`. Saved-record validation now traverses
  persisted provenance, and checkpoint validation rechecks record-only pins too.
- The same review found that a fresh store could reuse a cached source while
  INSERT OR IGNORE left a corrupt archived row untouched, or a note-only update
  could preserve corrupt inherited fields without any new citation. Five new
  cases failed before, in `store-cache-fail-before.xml`. Cached registrations now
  validate/compare existing archive rows; complete assembled records validate
  against the transaction archive before commit. Failures roll back all changes;
  no corrupt source is automatically repaired or overwritten.
- Final `backend-final-02.xml`: **156passed, zero failures/errors/skips**, exit0,
  3.80s pytest. This includes49 source-checkpoint cases and the existing work,
  evidence, reference and checkpoint-record suites. It supersedes the129-case
  result for the integrity acceptance requirement. Runtime is frozen for the
  root-owned combined gate.
- Final independent source_context re-review found no remaining blocker. Its
  focused source/work gate passed85cases with zero failures/skips under-Werror
  in1.74s. The original corruption reproduction now rejects validator,
  pinned/current reads, fresh stores and inherited note-only updates while
  preserving record/revision counts. It verified runtime SHA256
  `0a7614be9f1438b730a045b7bdd039841737f9c856f1c7ea1460ea47f1c98455`.
- A read-only measurement of SMALL10's four public raw observations totaled35000
  source characters and42307 escaped full raw-readback-envelope characters with
  fresh synthetic registration metadata. Full archive objects, including derived
  canonical text, totaled52342. This supports the chosen view-based48k source cap
  while leaving the existing12k record budget and at least half120k host context
  for other state. The measurement did not create an archive or change old outputs.

Exact final passing backend gate:

```powershell
C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_source_checkpoint.py tests/test_browser_work.py tests/test_browser_evidence_recovery.py tests/test_browser_work_references.py tests/test_browser_checkpoint_records.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-source-checkpoints-20261104-01/backend-final-02.xml
```

Backend software evidence does not establish autonomous task success. Root owns
the combined controller/protocol gate and any future frozen, uncoached trial.
