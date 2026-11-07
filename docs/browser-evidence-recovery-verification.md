# Browser evidence views and bounded notebook recovery

Plan before behavior changes, 2026-11-04. Source: actual failed small05,
`independent-audit.json`, user requirements for accurate durable memory,
verification/recovery and a single prompt without human coaching. This change
does not infer contacts, choose facts/status, suppress duplicate sends or relax
the unchanged lab grader. The future mobile app was added to `.claude/TODO.md`.

Observed defect: original `- generic [ref=e35]: 16 listings` becomes
`- generic: 16 listings` in historical context. Actual tool18 cited that visible
historical quote, which the raw-only notebook rejected. Other rejected quotes
were invented aggregates/counts or came from a different page and must remain
invalid. Repeated invalid stores then exhausted context without a source read
or explicit checkpoint.

| Requirement/risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Visible historical quote is usable | Actual small05 tool18 | New browser integration and evidence-view regressions | Same-source compacted quote accepts with identified canonical version/hash linked to immutable raw text/hash; reopen returns both exact views | Software passed; actual06/07 model did not use this citation branch |
| No fabricated or cross-source facts | Existing raw-source invariant; actual05 invalid joins/counts | Negative evidence tests + notebook suite | Invented counts, joined cells, altered whitespace/case and wrong-page quotes fail atomically; literal bracket text preserved | Passed negative/atomicity and literal-preservation checks |
| Reduce redundant transcription | User accurate store/retrieve request; actual repeated quote errors | Optional field-quote schema and runtime checks | Omitted quote means exact MODEL-PROVIDED value, not inferred source/fact; explicit invalid quote still rejects | Passed schema and runtime checks |
| Integrity/privacy/bounds | Existing notebook lazy persistence, credential scope and paged-read contracts | Raw/canonical tamper and paging tests; notebook/private integration suites | Verify raw bytes and versioned canonical derivation; no uncited disk writes, alternate full text in metadata, secret disclosure or unbounded response | Passed source/view tamper, legacy read immutability, paging and privacy checks |
| Useful validation diagnostics | Actual05 identical unlocated errors | New structured error tests | Error identifies record/field/evidence location, cited source and reason, recommends source read without selecting corrected facts; batch stays unchanged | Passed located-error/private-identifier tests |
| Bounded error recovery | Actual17failed stores with no source/checkpoint | Managed admission/dispatch regressions | After two failed stores during maintenance, store unavailable until successful source read or explicit checkpoint retirement; failed read does not unlock; source read does not resume UI/reset meter | Passed scripted actual BrowserAgent plus Chromium; actual model use unverified |
| No protocol/allowlist regressions | Existing native/JSON replay, caller roster intersection and credential isolation | Context, notebook integration, browser transport/JSON and probe suites | Complete tool groups and caller filtering retained; sole validated checkpoint is still required to resume paused UI | Final93+183checks passed; independent07replay matches97histories/menus and12retirements |
| Actual independent improvement | User no-help acceptance; fixed small profile | Fresh SMALL06/07 after source freeze | 12exact once, no extra/wrong sends, genuine final, one prompt/no live hints, one post-stop grade and independent source/dispatch/state audit | FAILED acceptance:06zero;07ten clean of12, one missing+one duplicate, false completion |

Working directory `C:\Users\reese\gats-coder`; existing test Python
`C:\Users\reese\miniconda3\python.exe`. New checks are added and run against
the old behavior before implementation. Then run affected notebook/context/
integration/probe and native/JSON/credential regressions with `-W error`.
Do not run inference while runtime, prompt, harness or graders are changing.
The evaluation-runner work is independent and must also freeze before trials.

Only successful model-authored sole checkpoints retire transcript groups.
Source reads can repair a validation-error phase, never manufacture a summary
or declare the website task complete. Raw citations remain backwards compatible;
the canonical view is a deterministic rendering of registered source bytes,
not fuzzy matching or normalization of a model-supplied quote.

Software results before inference: the original runtime produced **8 failures /
6 passes** in the new regression file. The source mismatch, required redundant
quote, missing structured diagnostics/view integrity and unbounded retry phase
were all reproduced. The first implemented 84-case gate found three unclosed
SQLite connections in the new tamper test; explicit connection closing fixed
that test defect without changing assertions. The 84 cases then passed.

Independent review reran the first 14 new cases successfully. Added checks cover
legacy-source read immutability, private identifiers and an actual BrowserAgent
plus Chromium recovery sequence: two bad writes, direct retry denied, failed
source read still blocked, successful exact source read, repaired explicit write,
mixed checkpoint still paused, sole checkpoint retires history and resumes UI.
The 27-case evidence/integration gate passed in 17.05s.

The broad native/JSON/login/privacy/collector run executed 477 cases:476 passed,
one existing private-session test failed because its partially initialized
Browser had no UI meters. The runtime now defaults absent meters to zero; the
privacy assertions were unchanged. All 133 affected login/browser/context/new
evidence/integration cases then passed on final source in180.81s, no skips,
warnings treated as errors. Other broad-run initialized-browser paths retain
the same counter semantics; their 476-pass evidence is retained explicitly rather
than reported as a new 477-pass execution.

Artifacts: `C:\Users\reese\outputs\ledger-evidence-recovery-20261104-01`,
including `fail-before.xml`, `notebook-context-integration-final.xml`,
`recovery-protocol-final.xml`, `affected-regression-final.xml` and
`private-session-compatibility-final.xml`. Actual SMALL06 is a separate capability
test and has not been counted among these deterministic/software checks.

## Diagnosed SMALL06 and next recovery check

Actual SMALL06 failed:0/12 greetings, no final,160tool calls,216.62s. Its
independent post-stop audit reconstructed159actor histories, all rosters and
dispatches,23frozen source hashes and seven exact UI sources. All four directory
pages were read, but no notebook tool was used. After maintenance began, the
model made148consecutive browser_close calls, mostly returning no open tabs.
The new citation interface was therefore not exercised; this is not a claim
that source-backed memory now works independently.

Before the next implementation: add a regression requiring at most one admitted
browser_close attempt per managed maintenance phase, including failed RPCs and
multiple calls in one model turn. Further closes must disappear from the offered
tools and fail before RPC. Successful notebook/source reads or a saved mixed
checkpoint must not replenish the allowance; only explicit sole checkpoint
retirement resets it. Unmanaged/outside-maintenance close and actual resource
cleanup remain unchanged. Runnable checks are the new evidence tests and an
actual BrowserAgent+Chromium close/batched-denial/checkpoint/navigation sequence.
No task facts, status, summaries, recipients or completion are selected by this
generic action limit. A fresh SMALL07 will retain the same original prompt and
small profile after source freeze; failed06 and unused eval setup01 are retained.

Quota regressions reproduced two failures before implementation (successful and
failed close RPCs both remained advertised/repeatable). Final notebook/context/
integration gate:93passed20.62s. Final transport/native/JSON/CLI/private-session
compatibility gate:183passed2.81s. Both use -W error with no skips/failures.
The new real Chromium check includes a two-close batch, confirms only the first
reaches RPC, then a sole model checkpoint and successful fresh navigation.
The same phase quota does not restrict ordinary close or resource cleanup.
Independent source review found no blocking defect. Actual SMALL07 remains a
separate model capability test; the runtime quota does not claim model planning
or notebook use will succeed.

Actual SMALL07 stopped after231.19s,96tools/97actorcalls. It sent12messages to
11recipients:10of12clean,one missing andone duplicate, no wrong text/recipient.
Its genuine final falsely reported13unique people/13messages and incorrect page
counts. No medium/large trial followed this failed small acceptance.

The independent audit verified all97histories/menus,96dispatches,12validated
retirements,23frozen source hashes,49exact raw/canonical source prefixes, the
single post-stop grade and read-only SQLite outcomes. All4pages/16listings were
read before the first send. One normal hidden intake supplied the public practice
account; no additional task hints or grader feedback were supplied.

The close quota worked: three closes occurred in three distinct phases, with
the close menu removed after each and checkpoint retirement restoring navigation.
The model used12prose checkpoints and ZERO work_store/read/source calls. All
checkpoint record counts were zero; no durable contact/source records were saved.
This is not actual proof of reliable structured memory or source retrieval.

Checkpoint39's summary retained Avery .001 as remaining, while its thinking had
already jumped to Sam .002. After resume Avery was skipped, then later falsely
promoted to completed. Alex .003 was actually sent at tool65, reintroduced as a
fabricated13thunique person in checkpoint90 and sent again at95. These are raw
model-authored state contradictions; the runtime preserved them faithfully.
Retiring checkpoint-phase thinking and requiring explicit source-backed retained
record keys/readback are next design candidates, not implemented or claimed fixes.
Full evidence: `C:\Users\reese\outputs\ledger-directory-greetings-20261103-07`,
including `independent-audit.json` and23archived source files.

Conclusion for the user's complete autonomous task: **failed verification**.
The evidence/protocol/recovery software checks passed in their tested scope;
the real local model still missed a person, repeated a send and falsely claimed
completion. Keep those outcomes separate from the unit/integration results.
