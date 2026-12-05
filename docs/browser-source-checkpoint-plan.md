# Explicit source checkpoints: next implementation plan

Original pre-implementation plan. The source alternative is now implemented and
software-verified; see browser-source-checkpoint-backend-verification.md and
browser-source-controller-verification.md. Autonomous SMALL11failed0/12and never
selected the new operation; no model capability success is claimed.

SMALL10 preserved factual-looking page collections in model-authored joined
email strings, but none was a literal source quote. Three writes correctly failed
atomically. The complete raw source read did not lead to a valid record. With no
records, checkpoint creation stayed unavailable; the model made77successful empty
catalogue reads. This is a dataflow failure, not a reason to disable provenance
checks or add another tool-specific quota. The later nativeHTTP500/JSONHTTP400
causes remain unknown because error bodies were not retained.

Next implement an explicitly model-selected source checkpoint alternative. The
model chooses registered source_ids to preserve actual input observations without
first transcribing their facts into record fields. Persist only those selected,
redacted, same-scope sources, with exact bytes/view versions and hash pins. Do not
extract names, choose recipients, infer progress, repair quotes, or fabricate keys.
Keep the existing record-key path. Neither prose alone nor unknown source handles
may retire observations. Expose the valid create operation when actual observed
sources can be selected, with clear distinction from listing old checkpoints.

Define the source selection and readback budget before implementation from the
configured context budget and serialized source-view size. Preserve headroom for
instructions, tools and continued work. Source reads must remain individually
bounded and paged. Before UI resumes, require explicit successful readback of all
selected pinned source views, tracking real returned coverage and integrity; empty,
partial, unrelated or failed reads cannot count as full retrieval. No automatic
read, source selection, context summary or factual completion.

| Requirement/risk | Source | Runnable check to add | Independent pass criterion | Result |
| --- | --- | --- | --- | --- |
| Preserve input without fabricated literals | Actual10 three rejected CSV joins | New test_browser_source_checkpoint.py before code | Model-selected registered source can be checkpointed and reloaded with exact bytes/hash even without a parsed work record; joined literals still reject | Pending |
| Scope, privacy and atomicity | Existing notebook source policy | Same file plus existing work suite | Unknown/foreign/corrupt/private/oversize selection fails without new checkpoint or partial archive; unselected sources are not persisted | Pending |
| Explicit bounded retrieval | Existing readback invariant and context limit | Paged native/JSON integration | Every selected pinned view actually read before UI resumes; coverage/hash accounting cannot be bypassed | Pending |
| Exact protocol | Existing sole checkpoint retirement | Context/JSON replay tests | Ordered source IDs, args, receipt and original logs preserved; failed/mixed/forged groups never retire history | Pending |
| Compatibility | Current443browser plus117eval gates | Existing affected suites plus new cases | Record-only checkpoints and direct current reads retain behavior; no caller permission broadening | Pending |
| Honest diagnostics | Actual10 missing provider error bodies | Fake local HTTP400/500 fixture | Bounded redacted operator-only error details retained; no hidden feedback, changed old evidence or source-data disclosure | Pending |
| Real capability | User one-prompt/no-help requirement | New frozen SMALL11 after all owners freeze |12/12exactly once, truthful genuine final, no extras, one post-stop grade and independent audit | Pending |

Start with the first failing source-preservation regression, not a new model run.
Model-selected arrays of separately cited literal values remain another possible
generic memory improvement; do not silently split old CSV arguments into facts.
Parent integration of the verified isolated Python executor and task_finish-v1
remain separate backlog work. Keep all05/10failures and private graders unchanged.
