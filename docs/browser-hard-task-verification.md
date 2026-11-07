# Hard browser tasks: memory, context and progress

Plan before implementation,2026-11-03. User asks to improve Ledger so it can
complete the hardest tasks. Acceptance target is the existing largest lab:
100unique people,135directory listings across14pages,125chat conversations,
25incoming messages per conversation, one exact greeting per intended person,
no duplicates/wrong recipients/other messages, and a genuine final answer.

Earlier frozen small03 collected all12emails but achieved8clean completions,
one three-message duplicate and three missing people. Its72ndmodel request
filled32768contexttokens (32078prompt+690generated). Preserve all previous
artifacts, cohorts and graders. Improving runtime must not make the website
select targets, suppress duplicate messages or report completion automatically.

Design: generic local model-managed notebook with exact UI-source provenance,
explicit model-written plans/records/status/checkpoints, and bounded context
retirement only after a successful sole checkpoint call. Sources come exclusively
from redacted/truncated real tool text shown to the actor. Persist explicitly
cited sources and model records, not an automatic full browsing archive.
Notebook claims remain unverified model claims; exact quotations prove source
support rather than semantic correctness. No notebook record can satisfy grading.

Preserve original user/system instructions, visible finals, recent complete
assistant/tool groups and exact checkpoint receipt during retirement. Preserve
thinking/actions until explicit checkpoint; no hidden target extraction or
task-specific summaries. All notebook calls go through production Browser.call
and must match model decisions in dispatch auditing. Generic system guidance
may teach notebook/checkpoint use, not this lab's identities or answer key.

Normal chat must handle long tasks without special flags: raise its fixed
default and strict configuration ceiling to1000actions before execution; keep
standalone browser default30. The agent cannot extend its own budget. Test
profiles stay fixed before each attempt: baseline80/300s, small160/600s,
medium400/1200s, large1000/3600s, all120000chars and one local route call.
Notebook calls count against the same tool budget. No new model or cloud backend.

| Requirement / risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Exact durable memory | User storage/retrieval and actual lost progress | New notebook unit/SQLite tests | Model-chosen literal fields require real immutable source quotations; forged/changed/cross-task sources reject atomically; close/reopen returns exact records/citations | Pending |
| Local privacy | Existing private-login/main-backend isolation | Notebook scope/credential and chat regression tests | Only model-visible redacted UI becomes a source; uncited observations not persisted; credential origin boundaries survive retrieval; no browser content reaches coding backend/journal | Pending |
| No automatic task assistance | User prompt-only constraint | Notebook/API tests and source review | No emails/recipient selection/status inference/browser sends in notebook; model explicitly writes every item/status/checkpoint; grade never reads notebook | Pending |
| Bounded faithful context | Actual small03 context exhaustion and native protocol contract | New compaction/checkpoint tests, native/JSON replay regressions | Compact stale refs/DOM metadata without rewriting source values; only explicit sole successful checkpoint may retire thinking/actions; original instructions and recent complete tool groups survive, no orphan roles/IDs | Pending |
| Durable explicit progress | Actual duplicate sends | Scripted production actor + notebook retrieval | Model reads its stored statuses/evidence after checkpoint/reopen; no fabricated completion or automatic duplicate suppression | Pending |
| Checkpoint reminders cannot be ignored until failure | Actual04 received13cues but used0worktools, stopped at120565chars | Production browser admission tests + real-model retry | In managed agent contexts, pause browser operations after8UI observations,30knew UIchars or softcontextpressure; all attempted calls logged; only an explicit sole validated checkpoint retires history and resumes; notes/facts/actions never selected by framework | Pending |
| Normal launch supports hard task | User no flags/chat routing request | Actual1000/1001call cap and invalid-config tests | Normal default1000, strict int1..1000, standalone30; no mid-run increase; exhaustion stays incomplete | Pending |
| Honest scalable collector | Existing frozen-run audit contracts | Probe scripted full100 HTTP/SQLite outcomes and boundary tests | All model tools including notebook match dispatch; new modules hashed; grade once after close; missing/duplicate/wrong/no-final fail; notebook state cannot produce success | Pending |
| Regression compatibility | Existing browser/login/image/transport/lab contracts | Relevant final runtime and lab gates | Existing privacy/source/outcome assertions remain enabled and pass; no grader weakening | Pending |
| Unaided small holdout | Existing failed03 as baseline | Frozen small04 one-prompt real-model trial |12/12exact once, genuine final, no human hints or live grade; independent UI/source/checkpoint/DB audit | Pending |
| Increasing difficulty | User hardest-task request | Frozen medium then large real-model trials after gates |30then100exact unique greetings, no extras, genuine final; one prompt each, fixed profile, source freeze and post-stop independent audit | Pending |

All CPU/site/profile changes finish before inference. Archive every run's frozen
sources and outcomes. Never alter files, provide hints or inspect private grading
while its actor is running. If a round fails, preserve it and diagnose an actual
runtime/model limitation before changing software for a fresh attempt.

## Executed checks and failed04

Initial upgraded-runtime gate:975passed in266.91s, warnings treated as errors.
Collector/profile/budget gate:97passed in52.53s. Notebook-only checks include
exact immutable quotations, atomic writes, origin/credential isolation, lazy
storage (no file/row for uncited observations), and bounded source/record reads.
Actual same-browser memory persistence/retrieval and sole-checkpoint retirement
were exercised through real Chromium. Caller-retained scopes reopen exactly;
automatic prior-task discovery in a new ordinary Browser is not implemented.

Frozen small04 **failed**:4/12clean greetings,8missing, no duplicates/incorrect
text/wrong recipients,33tools/33actor calls in110.27seconds. All12emails were
collected before chat. The actor received13checkpoint reminders but made0work
calls. The exact next context was120565characters, above120000. There was no
genuine final. All23source hashes matched and were archived; independent replay
verified the complete raw model/tool history, no live help/grader and one grade
after stop. Original artifacts remain at
`C:\Users\reese\outputs\ledger-directory-greetings-20261103-04`.

The next revision enforces generic context maintenance in Browser.call only when
managed by BrowserAgent. At8UI observations,30000newUIcharacters or soft context
pressure, UI operations pause before side effects. The model must explicitly
store relevant state and call its own work_checkpoint alone. The framework does
not write its summary, choose facts/recipients or mark completion. A bookmark in
a batch does not retire history or resume the browser. Unmanaged library/UI
test callers retain primitive browser behavior.

During maintenance, only notebook/read-only credential/close tools are advertised.
Dynamic admission is intersected with the caller's original tool registry, so a
wrapper's UI-only boundary cannot be widened by an inner Browser. This projection
regression failed before the fix and passed after it. All calls, including denied
attempts, remain in production dispatch logs. Actual BrowserAgent plus Chromium
checks show an action denied before RPC, a model-authored checkpoint, authorized
retirement and resumed UI. These are built-in runtime constraints, not live
human coaching. The unchanged user prompt is retried against this changed runtime.

After enforcement,237affected checks passed76.05s. The final registry-projection
delta is undergoing its focused integration/collector rerun before attempt05.


Final pre05focused gate:92passed60.30s, including productionChromium admission,
checkpoint recovery and wrapper-tool projection; no grader/assertion weakening.
Frozen05 FAILED:0/12messages,22tools/23actor calls,165.81seconds. Dynamic maintenance
began at call5 after34239observed UIchars and no UI operation ran afterward.
The model made18work_store calls:17failed raw-source quote validation; one saved
four count16records marked done/unverified and all four exact cited pages. No
per-person fields, source reads or checkpoint occurred. It exhausted32768tokens
(32472prompt+296generated), without a final, although admitted chars100414<120000.

Independent audit confirms all23histories/23frozen hashes, changing rosters,
22actions, exact source registrations, onepoststopgrade and no added help.
Several rejected quotes were present in the compacted historical view but not
in immutable raw text after structuralrefs removal; others were invented or
wrong-page quotes. The source registration/validator followed its contract, but
this representation mismatch and repetitive error recovery prevent useful model
progress. Do not relax independent outcome checks or accept invented quotations.
Artifacts and23archived source files:
`C:\Users\reese\outputs\ledger-directory-greetings-20261103-05`.

Hardest-task acceptance remains FAILED/unachieved. This long session ended with
a current `.claude/HANDOFF.md`; exact next step is a failing representation/
citation regression and a simpler strictly sourced storage/recovery interface,
then a fresh fixed-profile SMALL06. Medium/large actual trials have not run.

Current continuation (2026-11-04): source-view/error-recovery repairs and the
subsequent close quota are documented in
`docs/browser-evidence-recovery-verification.md`. Actual06failed0/12 with a
repeated-close loop. Quota-fixed07completed10/12clean with one missed person,
one duplicate and a false completion. Its12checkpoints stored prose only,
zero structured records. Independent histories/rosters/sources/DB audits are
saved for both. These are failed autonomous acceptances despite passing software
gates. Do not repeat the historical next-step instructions above without reading
the current HANDOFF; medium/large actual acceptance remains pending.
