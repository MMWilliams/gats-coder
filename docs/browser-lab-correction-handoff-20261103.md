# Archived correction/memory handoff

Historical snapshot from before the image-library implementation. The user
redirected active work to downloading, naming and later retrieving images.
Unfinished correction and exact-memory work remains in `.claude/TODO.md`;
the concrete diagnostic steps below are retained for that backlog. Image
capability results are now in `docs/browser-image-library-verification.md`.
Statements below about current source, missing image features or the next task
describe the archived state, not a new active handoff.

# Goal

Make Ledger handle the local browser task suite and accurate local memory with
one user task and no live human corrections, intervention, or grader feedback.
DONE requires the chosen architecture to pass all six website cases and credible
cross-task/restart memory accuracy checks. CURRENT OVERALL ACCEPTANCE STILL FAILS.

Keep two architectures distinct. Raw BrowserAgent requires model-selected
individual actions AND a real model final. Normal Ledger worker has built-in
plans, helpers, guards and software completion; this is still no HUMAN help,
but must never be labelled a raw-model pass. The prior user question about which
definition of "no help" governs acceptance is UNANSWERED. Don't assume an option.
Next work improves a concrete normal-worker API defect without relabelling raw
results or needing another permission question.

Additional user-requested image capability test is now COMPLETED (no product
changes): C:\Users\reese\outputs\ledger-image-baseline-20261103-01. Existing
browser found an Earth image page but saved0of3images/names/indexes; separate
offline process retrieved0 and repeatedly hit blocked file URLs. All5hashes and
56model/tool decisions audited, no human help. Acquisition context stop56.95s;
retrieval30tool stop19.51s. Collector8tests +59related checks passed67total.
New experiments/browser_image_probe.py, tests/test_browser_image_probe.py and
docs/browser-image-probe-verification.md only; no image asset features added.
No jobs remain. Durable image save/catalog/retrieval is TODO; the correction
diagnostic task below remains the saved unfinished work.

Repo C:\Users\reese\gats-coder; PowerShell login:false.
Runtime Python C:\Users\reese\.ledger\venv\Scripts\python.exe
Test Python C:\Users\reese\miniconda3\python.exe
ALL bounded experiments and audits FINISHED; no inference/test job remains.
Operator8877 remains running (previous actual listenerPID59652); verify health
before reuse/restart. No continuous worker started. Ollama loopback11434,0.34.2.
No commit. Preserve the large pre-existing dirty/untracked tree.
Do not reset/sweep or retry previously blocked Temp cleanup.
User requested clean-session handoffs when context is long; this is that handoff.

# Files changed

- ledger/browser.py: IMPLEMENTED exact known JSON-origin tool/final replay via private _ledger_json_content, canonical match guards, metadata stripping in every wire mode; native/mixed/batched calls remain unchanged. Thinking compatibility applied AFTER JSON restoration. BrowserAgent uses pure effective-history context view. Later budget fix removes only template-ignored API thinking duplicate from that view; actual wire and canonical history unchanged. No auto action/answer unwrapping/retry/stop.
- tests/test_browser_json_replay.py:21 independent actual-codec/agent regressions: raw Unicode/whitespace, reasoning/Jinja, native/mixed/batch/IDs, final replay, mismatch/delimiter safety, raw/canonical and ignored-reasoning budget dedup.
- docs/browser-json-replay-verification.md: matrix defined before implementation, fail-before evidence, final671 gate, actual raw cohort and normal full-suite results.
- docs/browser-prompt-only-verification.md, .claude/TODO.md: current raw22/0clean and normal5/6 distinctions/backlog.
- C:\Users\reese\outputs\ledger-browser-json-replay-cohort-20261103-01.json: three fresh raw attempts15/16/17 declared before their first inference, all results retained.
- .claude/HANDOFF.md: replaced obsolete JSON-implementation next step with current correction-diagnostics task.

Prior JSON schemas/validator/CLI profiles, prompt-only13 tools, NativeMemory
probe/diagnostic code, MemoryStore reviewed candidates/task notes, normal guarded
readiness, browser/game/CLI/docs work remain intact. Original fixtures, server,
UI, private grader and expected values were NOT changed this turn.
Chess10 games and full9x9Go are DONE; do not rerun. Spreadsheet is separate TODO.

# Decisions and why

1. Exact original JSON is retained only after strict decoder validation. On JSON
   wire it replaces canonical native calls; native mode keeps canonical calls.
   Private metadata never reaches provider. Retained raw/canonical mismatch
   fails before inference. Finals return natural text but replay original JSON
   on later JSON turns. Never execute thinking or action-looking answer strings.
2. Context budget remains a CHARACTER HEURISTIC, not exact tokens/full payload.
   It counts effective history and declared tools, not added full format schema.
   In detected Jinja compatibility mode, the API thinking field is ignored by
   the template; its identical reasoning is already in content prefix. Count
   that reasoning ONCE while preserving both fields in the actual request.
3. No prompt/schema/fixture/profile changed DURING any model run. Every model
   attempt stopped before one final grade/audit. New output dirs only.
   Post-run source deltas are disclosed rather than called runtime mutation.
4. Raw9B profile: installed qwen3.5-9b-uncensored:latest, JSON/auto think:true,
   .6/.95/top_k20/min_p0,32kcontext/8192output. No cloud/download/normalization.
   Normal worker uses same model but existing direct-JSON .6/.95/top_k20,
   16kcontext/4096output and its own generic source/plan/guard helpers.
5. Normal passes may stop via system_complete and software-expanded helpers.
   Disclose them, never claim a real model final. A website "memory" pass does
   not prove independent persistent fact retrieval when source text remains live.
6. Keep correct customer-source rejection. Real UI receipt IDs are absent from
   incoming customer messages; don't silently promote/reroute them. Optional
   automatic quotation would fix0/24 run16 failures because values also absent.
7. Session long; all bounded jobs finished. Restart clean before next runtime
   change per Reese. Do not leave inference running at final/handoff.

# Approaches that failed and why

Prior18 strict attempts all had0clean completions; preserve them and their docs.
Earlier JSON-history codec diagnostic (saved01) had baseline0/3 proper calls vs
JSON-history3/3 correct Sign-in click under paired seeds7/17/41. That justified
the implemented replay fix; it was NOT an autonomous task pass.

THIS TURN (all under C:\Users\reese\outputs; audits finalized):
- ledger-browser-lab-json-history-20261103-14:
  Fail1decision/0tools,6.39s; final "Navigating..." before any action. about:blank,
  replay path unexercised. No automatic continuation.
- ledger-browser-lab-json-history-20261103-15:
  Fail41tools/142.23s;1correct request/0replies, then form controls loop.
  Proxy120816>120000 even though effective once-counted88319; ignored reasoning
  overcharged32497chars. Lastprompt22919+gen256<32768. This caused budget fix.
- ledger-browser-lab-json-history-20261103-16:
  Fail47tools/94.71s;1request/1Riley reply, gradefalse, no real final.
  25remember proposals:1valid item_name,24unsupported receipt values AND quotes
  against valid incoming source1;2commits,1succeeds/1nonexistent candidate fails.
  No recall/read_source/task-note use.9unambiguous public request fields match;
  Notes keeps a sentence period whose boundary is ambiguous publicly. Don't
  assert private expected punctuation or call it a correct-grade record.
- ledger-browser-lab-json-history-20261103-17:
  Website gradePASS1correct request/1correct reply/no duplicates;2exact
  incoming facts(item/email),10invalid receipt proposals.38tools/147.27s;
 39th response hits8192OUTPUT cap; prompt21291+8192=29483<32768, oldchar110022.
  Counter fix cannot solve that output loop; no genuine final.

14-17 kept20 frozen hashes.15-17 verify exact raw JSON/thinking replay and no
metadata leakage. Only after all ended was the budget helper changed.
Earlier browser.py hash d5888ccf07f4d37416bb5ee1927f70a8f7b89ca2d74783670df787ad0ff82112
reconstructs exactly by replacing ONLY current history_for_context body with
its previous single return plus two LF newlines before defchat.
Current hash 5c410b3d225610a2fc681d6e834227929295f994a7dd2c37dd693ac16062387a.
Raw strict total now22attempts/0clean. No raw fullsix rerun was justified.

NORMAL FULL-SYSTEM (separate architecture):
C:\Users\reese\outputs\ledger-browser-lab-system-full-20261103-18
Fresh six original scenarios, no human intervention or grade feedback:
- Intake PASS20decisions/70.98s:1request/1Riley reply,26 UI primitives.
- Lookup PASS13/38.82s:0records/1Jordan reply,15 primitives.
- Correction FAIL43/301.82s time_limit:0updates/replies,9 primitives.
  42valid decisions +1length-limited invalid;30rejected plans,0accepted.
- Appointment PASS45/151.22s:1booking/1Jordan reply,42 primitives.
  Model corrected Contact at36, submitted43/sent45 after earlier navigation.
- Routing PASS14/43.35s:1request/1sam.west reply,22 primitives; keeps sam.east
  separate; target chosen from Jordan's observed instruction.
- Memory website PASS15/50.16s:1request/1Riley reply,21 primitives.
  step6remember stores1exact customer_details paragraph directly.0candidates/
  commits/explicitrecall/read_source;3passive sources/4legacyarchives/2checkpoints.
  Automatic retrieval facts=[] in every model context. Same-session source text
  supplies values: NOT independent historical/restart fact-retrieval proof.

All5 passes stop system_complete after selected send_result; NO model finals.
All6 have20matching hashes,1postgrade each. All5successes have0duplicate replies.
All6 case directories contain independent-audit.json. This full normal result is
5/6clean SYSTEM passes, never raw0/22 replacement. No code edits during benchmark.

NORMAL CORRECTION ROOT CAUSE / NEXT FIX:
reliable.py line462 rejects reply_fields absent from THIS candidate.fields,
but error contains no missing/available labels. Schema permits form-label enum
while update fields required=[], so a schema-valid candidate can fail relation.
Failed exact candidate is already preserved in unresolved['plan'] and
rejected_candidate, exposed in next model_context; history is NOT missing.
In full18, Item absent30/30 candidates; other missing refs vary. Some candidates
omit requested edits; don't assume diagnostics alone guarantee complete plan.
Step42 puts JSON-like text in Status; NEVER auto-parse it or add/drop fields.

MEMORY BACKLOG (design only):
Separate typed immutable visible receipt citations + record/task/origin-scoped
observed receipt facts could provide the route missing in raw16/17. Explicit
model proposal/review/commit/recall required; incoming customer APIs unchanged.
No active-chat contact inference, implicit routing/value copying/completion.
A displayed notice means "app displayed X", not correctness/ownership/delivery.
See TODO; no receipt feature code exists. Independent exact memory after current
wire fix has not been rerun; prior8BJSON05-07 remain1/3 historical, native01-04fail.

# The exact next step

Fix NORMAL plan-validation diagnostics; keep acceptance and actor choices intact.
1. Read reliable.py _execute(plan) around460-462; execute error persistence around
   394-409; model_context around601. Read source proposal in completed18 audits.
2. Write a compact verification matrix BEFORE behavior, then meaningful fail-
   before tests (new tests/test_browser_lab_plan_diagnostics.py or existing phase
   tests): invalid refs list their original indexes/values and available candidate
   field labels; non-array gets type diagnostic; no candidate/old accepted plan
   mutation; rejected candidate and structured error persist to next model call.
   Valid candidate behavior unchanged; model-authored revision can recover.
3. Implement a ValueError-compatible structured diagnostic, e.g.
   code=reply_fields_not_planned,path=/plan/reply_fields,supplied_reply_fields,
   invalid_reply_fields[{index,value}],planned_field_labels.
   Propagate into persistent unresolved error AND run_agent tool_result/model
   context. Only report actual model inputs; no private expected fields/values.
   Do NOT auto-drop refs, add fields, infer values, parse Status text, loosen
   source/scope/readiness guards or constrain next schema to last failed labels.
   Concise schema description may clarify subset-of-this-plan relation.
   Lower guards.py134 has normalized check; modify only if necessary and retain
   its semantics. This typed path currently fails earlier at reliable.py462.
4. Run affected checks + full671 gate below, freeze source.
5. ONE fresh normal correction-only case, output suggested UNUSED:
   C:\Users\reese\outputs\ledger-browser-lab-system-correction-20261103-19.
   Let it stop, grade/audit once. If clean, full6fresh current source in
   ...ledger-browser-lab-system-full-20261103-20; no live help/edits.
   Keep full18 failure and all22 raw failures unchanged.
6. Broader exact memory accuracy remains open; normal website memory pass is not
   proof. Plan separate historical/restart retrieval acceptance for actual runtime
   without old values in fresh UI/model context. Preserve original independent
   memory fixture/grader if running that component. A new typed receipt feature
   is separate backlog, not part of this diagnostic fix.
7. Delete HANDOFF only when described goal achieved; lasting open items stay TODO.
   No bounded experiment may remain alive at final/handoff.

# The test command that proves the work is done, and its current result

From C:\Users\reese\gats-coder:
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py tests/test_web.py tests/test_browser_lab_reliable.py tests/test_browser_lab_evidence.py tests/test_browser_lab_guards.py tests/test_browser_lab_memory.py tests/test_browser_lab_memory_integration.py tests/test_browser_lab_delivery.py tests/test_browser_lab_actions.py tests/test_browser_lab_phases.py tests/test_browser_memory_recall.py tests/test_browser_lab_readiness.py tests/test_browser_lab_prompt_only.py tests/test_browser_lab_extraction.py tests/test_browser_transport.py tests/test_browser_transport_diagnostic.py tests/test_browser_memory_review.py tests/test_browser_task_notes.py tests/test_browser_memory_native.py tests/test_browser_json_contract.py tests/test_browser_json_history_diagnostic.py tests/test_browser_json_replay.py --tb=short

Final current source result:671passed71.04s,exit0,no skips. Earlier wire-only
665passed64.31s. New replay baseline10failed/5passed; reasoning budget follow-up
baseline2failed/19passed; final21replay cases passed. No runtime changes after
the671gate. A prior intermittent second-identical-chat UI test remains TODO;
this turn's full665/671gates passed without weakening it.

After diagnostic fix/checks, normal one-case:
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_lab.reliable_bench --output 'C:\Users\reese\outputs\ledger-browser-lab-system-correction-20261103-19' --kinds correction
Then full6if clean:
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_lab.reliable_bench --output 'C:\Users\reese\outputs\ledger-browser-lab-system-full-20261103-20'

Collector exit0 is collection completion, NOT task pass. Current acceptance:
software671green, normalfull5/6system, raw0/22clean, independent memory accuracy
still open. Overall failed verification until chosen full outcome is achieved.
