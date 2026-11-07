# Hard browser task improvement - current state,2026-11-03

## 1. Goal

User: "Improve ledger to be able to complete the hardest tasks." Current concrete
acceptance is the largest existing outreach lab:100unique people across14source
pages/135listings,125chat threads with25incoming messages each. Ledger must read
all source pages first, search each unique email in the separate chat UI, send
exactly `Hello, good evening.` once per target, send nothing else, and produce a
genuine final. One normal-chat user prompt, same local9B, no live coaching or
grader feedback. The task is NOT finished until actual largest-case acceptance
is achieved; CPU/site capacity checks are not autonomous model evidence.

## 2. Files changed

- `ledger/browser_work.py`: new generic WorkNotebook/BrowserWork, four tools
  work_store/read/source/checkpoint, exact caller-registered redacted UI evidence,
  model-authored unverified fields/status/notes, task+origin scope, atomic SQLite,
  bounded JSON/paged sources, lazy disk creation only on valid explicit writes.
- `ledger/browser_context.py`: new exact native UI compactor and explicit
  checkpoint retirement. Removes stale structural refs/DOM metadata from old UI,
  preserves exact source strings/provenance; deduplicates identical observations.
  Retirement validates actual sole checkpoint args/result/registered receipt and
  keeps system/user/finals, latest2complete UI groups and exact checkpoint group.
- `ledger/browser.py`: production integration, generic notebook/progress/current
  recipient instructions, source registration+source_id tail inside Browser.call,
  checkpoint retirement inside BrowserAgent; strict historical-work_source recency
  fix; mandatory context-maintenance admission and dynamically admitted tools.
- `ledger/browser_chat.py`: normal default/max1000tool actions, strict int1..1000.
- `ledger/cli.py`: normal chat default1000, standalone browser remains30.
- `experiments/browser_directory_greetings_probe.py`: fixed baseline/small/medium/
  large profiles; UI+exact notebook tool allowlist, all work calls logged and
  budgeted,23source hashes inclCLI/new modules, post-stop unverified work summary.
- `tests/test_browser_work.py`:36notebook privacy/persistence/rollback/bounds checks.
- `tests/test_browser_context.py`:26context/protocol/replay/checkpoint checks.
- `tests/test_browser_work_integration.py`:8integration checks, actual Chromium,
  redaction, exact sources/reopen, early pressure cues, historical-source recency,
  managed admission+actual Agent recovery and wrapper-tool projection.
- `tests/test_browser_chat_budget.py`:13default/configured/strict cap+CLI checks.
- `tests/test_browser_directory_greetings_probe.py`:84collector checks inclscripted
 100target positive andmissing/duplicate/wrong/no-final/false-notebook-done negatives.
- `docs/browser-hard-task-verification.md`: pre-implementation matrix, actual04
  failure and current design. Update results as actual trials finish.
- `docs/browser.md`, `README.md`: new default1000and explicit scoped notebook,
  no automatic discovery/resume of old work scopes in fresh Browser/chat sessions.

The lab site/scenarios/graders were NOT changed for this hard-task improvement.
Existing earlier scale site changes remain. Huge dirty tree: do not reset,
sweep, commit or retry blocked Temp cleanup.

## 3. Decisions and why

- Repo `C:\Users\reese\gats-coder`; PowerShell login:false. Runtime Python:
  `C:\Users\reese\.ledger\venv\Scripts\python.exe`; test Python:
  `C:\Users\reese\miniconda3\python.exe`. verify-engineering skill applies;
  its matrix is written before behavior changes. Keep assertions/graders intact.
- Generic capability only: no contact/target extraction, automatic status or
  completion inference, duplicate suppression or hidden roster/grader calls.
  Model writes every note/field/status/summary and chooses every UI action.
- Notebook immutable sources come only from actual redacted UI text shown to
  actor. Browser.call registers <=17000char prefix, then adds bounded source_id/
  observation-count suffix; whole returned text fits Agent18000cap. UIBrowser logs
  this exact actor-visible result. Uncited sources stay in256-entry memory cache.
  Model-selected citations persist sources; reads/observe create no files/rows.
- WorkNotebook(path,scope,redact=...,allowed_origins=...). Caller scope is random
  perBrowser, not model-controlled. Exact caller-retained scope reopening works;
  automatic old-notebook discovery after ordinary CLI restart is NOT implemented.
- API WORK_TOOLS/WORK_TOOL_NAMES, notebook.observe(text,tool_name,origin)->ID,
  notebook.call(name,args)->dict, validate_checkpoint(receipt) requires exact last
  actual receipt in same instance plusDB; persisted receipt alone cannot authorize.
- BrowserAgent source helpers: compact_native_observations(messages) and
  retire_checkpoint(messages,receipt,validate=browser.work.validate_checkpoint).
  Never retire reasoning/actions before an explicit sole successful checkpoint.
  Mixed checkpoint batches can save a bookmark but do not retire/reset/resume.
- Mandatory maintenance is active ONLY after Agent calls Browser.set_context_usage.
  Direct unmanaged primitive Browser/UI test clients keep previous behavior.
  Pause threshold:8UI observations OR30000new UIchars ORsoft context pressure
  (default90000of120000chars). Browser.call rejects before side effects; work_*
  plus browser_close/credentials remain allowed. Model must checkpoint itself.
- context_tools() advertises admitted tools; Agent INTERSECTS returned names with
  its own caller-filtered browser.tools and preserves original schemas/order.
  Critical: wrapper __getattr__ delegates to inner Browser; directly passing raw
  inner.context_tools would leak broader advertised data/evaluate/image tools.
  Regression failed before intersection fix and now passes.
- Full native/JSON tool groups and Jinja thinking replay are preserved. Old UI
  sources remain exact; after checkpoint only model-selected retained state+
  recent UI remains active. Generic SYSTEM changed intentionally; new trials test
  upgraded runtime, not an identical old system prompt/raw-LLM setup.
- All model/work actions remain inside normal Browser.call and exact dispatch
  equality auditing. Notebook claims NEVER satisfy or stop grading. Grade once
  only after actor/browser close. No source edits during actual inference.
- Profiles fixed BEFORE run: baseline80tools/300s; small160/600s; medium400/1200s;
  large1000/3600s. All120000chars, one route call, native local
  `qwen3.5-9b-uncensored:latest`,32768token context. Notebook calls use same budget.
- Normal user launches `ledger` and chats naturally, no per-task browser flags.
  Harness command below is operator verification, not user workflow. Public fake
  practice credentials may be supplied through normal hidden intake if router
  requests it; disclose this, no human task hints or recipient selection.
- Live expanded site is `http://127.0.0.1:8878/`, data
  `C:\Users\reese\.ledger\browser-lab-outreach`, selectedSmall12. Old8877server
  remains intact because automatic review blocked its restart. Do not retry kill
  command;8878was safe separate hidden process with8copied rounds+newround9.
  Visible browser computer-use helper is unavailable (native pipe missing).

## 4. Approaches that failed and why

- Original small03:8/12clean, one target3greetings,3missing;32ktoken context filled,
  no final. Existing source/audit at outputs/ledger-directory-greetings-20261103-03.
- New small04:4/12clean,8missing,0duplicates/wrong messages;33actions/33actor calls,
 110.27s, next context120565>120000chars, no final. All12emails were observed.
  Notebook tools+full guidance WERE present,13cues delivered; model used0worktools.
  Guidance alone did not make it checkpoint. No durable notebook file created.
  Output `C:\Users\reese\outputs\ledger-directory-greetings-20261103-04` has
  independent-audit.json,23archived matching files+post-stop-source-proof.json.
  Original failed artifacts untouched. This motivated mandatory admission/menu.
- Small05 with mandatory maintenance FAILED:0/12,0messages,22tools/23actor calls,
 165.81s, model context32768filled (32472prompt+296generated), no final. It made
 18work_store attempts,17rejected and one successful batch storing four page-count
 records('16 listings') marked done/unverified, no contact emails. No work_read,
 work_source or checkpoint calls. All23source files archived/matching under05.
 SourceIDs were valid. Several rejected quotes matched the model-visible
 compacted historical source (e.g.'generic: 16 listings') but not original raw
 source because structural [ref] annotations were removed. Other quotes were
 invented ('5 articles'/synthetic page summaries) or from the wrong page. This is
 an actual raw-vs-compacted citation UX mismatch plus failed error recovery, not
 permission to relax source/grade checks. Independent audit is COMPLETE at05/
 independent-audit.json:23histories,22actions,23hashes and all4rawsourceprefixes
 byte-exact inSQLite; dynamicrosters correct; onepoststopgrade/main0/nohelp.
 Maintenance began call5 after34239UIchars. No UI operation ran after it began.
 Final admitted-character count100414was below120k but actual tokenctxfull.
- Early notebook constructor created empty SQLite on uncited UI. Unchanged
  credential privacy test correctly failed; lazy staging fixed it, original
  assertion preserved. New invalid first writes also leave no file/dir.
- Legacy structured recency code matched any '### Snapshot' substring, so
  work_source JSON aged actual controls. Strict browser-tool/header detection
  fixed it; new regression failed before and passes after.
- Dynamic roster initially exposed raw inner Browser.tools through wrapper
  delegation. Intersection with caller roster fixed it before05inference.
- Do not weaken graders, claim notebook done means website done, or quietly
  extend a run. Preserve failed original cohorts. No new model/downloads used.

## 5. Exact next step

**Actual small05 HAS STOPPED and FAILED.** Exec session5356completed, output
`C:\Users\reese\outputs\ledger-directory-greetings-20261103-05`.
Root archivedall23files+post-stop-source-proof.json BEFOREanyruntimeedits; allmatched.
No source edits have been made after05stop; only notes/docs changed. No model or
test job remains running; the persistent lab servers are intentional.

1. Read05independent-audit.json and raw work_store errors/source IDs. Reconstruct
   native histories with frozen compaction helper and changing admitted rosters.
2. Add a failing regression reproducing05: a historical snapshot strips structural
   refs, retains source_id, model copies that visible quote, original immutable
   source rejects it. Fix representation/provenance coherently: preserve raw bytes
   and link a deterministic canonical/rendered evidence representation actually
   shown to the actor; do not accept invented summaries or wrong-page quotes.
   Decide exact API with tests before implementation. A simpler compatible field
   API may make quote optional and use the MODEL-PROVIDED literal value itself as
   quote (still require exact occurrence in cited source); separate per-item fields
   rather than joining many source cells into one fabricated literal. This must
   reduce redundant quoting, not weaken factual support or independent grading.
3. Improve generic validation errors: identify offending record/field/evidence and
   sourceID; recommend work_source for exact original evidence, avoid revealing
   a selected correct answer. Add recovery tests for repeated invalid writes so
   model can explicitly checkpoint before burning context. Consider maintenance
   tool-phase narrowing after repeated validation errors (allow source/checkpoint)
   rather than automatically writing a summary or choosing task facts/status.
4. Finish CPU/privacy/context/probe checks on final source, freeze everything,
   then fresh SMALL06 (output suffix06 now reserved for nextsmall, not medium).
   Same160tools/600s/120kchars/9B32k/oneprompt for controlled software retry. Only
   after small passes advance medium30 then large100 in fresh unused outputs.
   No human hints, live grade or source edits during inference. Archive/audit each
   afterstop. Largest100needs real100/100+final, not scripted/site evidence.
5. Update matrix/docs/TODO with exact tested-version results/limits. If long context
   becomes bloated, overwrite this HANDOFF with current state and ask new session
   per userrule. Delete only when hardest acceptance actually finished; persistent
   open items belong in TODO.

## 6. Test command proving done and current result

Initial upgraded runtime gate975passed266.91s -Werror (alllab+browser/privacy/
transport/CLI/image/chat). Collector/budget97passed52.53s. After mandatory policy,
237affectedpassed76.05s. Final roster-intersection focused gate:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_work_integration.py tests/test_browser_directory_greetings_probe.py --tb=short -W error
```

**92passed60.30s exit0** on final05source. Actual05failed asabove. No test/model
job remains active; only intentionally persistent lab servers. Code owners frozen.

Hard acceptance operator commands, from repo (verify output UNUSED first):

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_directory_greetings_probe --difficulty small --output 'C:\Users\reese\outputs\ledger-directory-greetings-20261103-06'
```

Do NOT run a fresh trial before fixing/proving the observed gap. Probe exit0 alone does
not prove success: require result.passed plus independent audit, exact raw
messages/workflow/source integrity and model_final. Current hardest acceptance
is pending;04and05failed. The next session should fix the citation/recovery gap,
then try SMALL06, not blindly rerun05or jump to100.
