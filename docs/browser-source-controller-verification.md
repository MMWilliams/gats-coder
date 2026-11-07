# Source checkpoint controller verification

Pre-implementation matrix, 2026-11-04. Source: actual SMALL10, the explicit source
checkpoint plan, and existing record/pin/privacy/caller-authority contracts.
Backend and context helpers have separate owners; this covers Browser integration.
No model trial runs while sources change. Existing private outcome graders remain
unchanged. Source selection and every read are model actions, never automatic.

| Requirement/risk | Source | Runnable check | Independent pass criterion | Result |
| --- | --- | --- | --- | --- |
| Create source checkpoint before parsing records | SMALL10 no valid record and no create tool | New test_browser_source_controller.py | Actual registered UI makes create available; chosen source IDs persist; prose-only still rejected | Pending |
| Bounded source and record readback | Source plan/context120k | Same file and backend tests | Host binds half-context joint budget with48k source/12k record caps; model cannot override | Pending |
| Full actual selected view required | Existing record readback invariant | Paging/Unicode/overlap/out-of-order/unrelated/current-read tests | Exact pin/ID/raw/page hashes and reconstructed full coverage required; no partial, prior or failed read unlocks UI | Pending |
| Mixed retention keeps both gates | Existing record pins plus new sources | Joint selection test | Records and every selected source must be read; other views or writes cannot bypass | Pending |
| No runtime authority widening | Existing caller-owned schema projection | Reference/native/JSON tests | Both read tools narrow only caller parameters and source-capable scoped IDs; pending source checkpoint remains readable | Pending |
| Archive integrity and peer changes | Source/pin provenance | SQLite corruption test and backend suite | Pinned read uses saved bytes, not cached observation; corruption blocks progress | Pending |
| Real integration and legacy behavior | Production Chromium/controller contract | Existing integration and new actual BrowserAgent sequence | Sole registered retirement followed by explicit reads before navigation; cleanup and record-only behavior preserved | Pending |

Run from `C:/Users/reese/gats-coder` with
`C:/Users/reese/miniconda3/python.exe -m pytest -q tests/test_browser_source_controller.py -W error`.
The broader affected gate includes existing work, checkpoint, phase, reference,
context, native/JSON, credentials, probe and integration tests. Preserve baseline
failures and classify fixture defects separately. Final model acceptance requires
a new frozen SMALL11 and independent post-stop audit; software checks are narrower.

## Final software evidence

The initial controller cases failed7/8before the source alternative; the existing
literal-quote rejection case passed. The first eight functional cases then passed.
A separate resource regression showed overlapping reads retained600characters
from a128-character source; interval merging fixed that without removing the
assertion. Ten final controller cases pass, including empty record/EOF responses
remaining blocked. A real Chromium + BrowserAgent scripted integration verifies
explicit checkpoint, partial read, denied navigation, full read, then navigation.
The first integration invocation had reversed constructor arguments in the new
test fixture; the fixture was corrected, with the behavioral assertions retained.

Independent review found a real archived-source/cache gap for selected records
and subsequent writes. Nine failing regressions were preserved; persisted reads,
archive/cache consistency and assembled-record transaction validation now reject
that corruption without publishing a record/revision or repairing the archive.
The independent original reproduction and85focused backend checks passed.

Final combined browser/protocol gate: **554 passed**, zero failures/errors/skips,
153.33seconds. Final capability regression: **117 passed**, zero failures/errors/
skips,21.93seconds. Warnings are errors. XML and fail-before evidence are under
`C:/Users/reese/outputs/ledger-source-controller-20261104-01`.

The only changed older menu assertion now permits the explicitly selected source
alternative and additionally rejects prose-only checkpoints; literal records
still require exact provenance. No private grader/outcome assertion was relaxed.
HTTP checks are documented separately in browser-http-diagnostics-verification.md.
Snapshot06was created only after all owners froze and imports/hashes were checked.
SMALL11subsequently failed0/12after81.37seconds,29tool dispatches/30actor requests,
with no login, outgoing message or genuine final. The new source checkpoint
operation was available but never selected, so actual model use of source pins
and readback remains unverified.21work_store attempts included19successful writes
to18records; these were unverified data/action claims, not performed sign-in actions.
The final HTTP500diagnostic reported an unexpectedly stopped model runner; a
local server log corroborated an unresponsive inner endpoint, without identifying
the underlying cause. No inference retry or old-result regrading occurred.

Independent audit replayed every actor request/menu/binding/dispatch, all112frozen
files and23archives, and one post-stop grade. All42original artifacts stayed
unchanged and no SQLite sidecars appeared. Evidence:
`C:/Users/reese/outputs/ledger-directory-greetings-20261103-11/independent-audit.json`,
SHA256`b76b083e5c6c038038bd90227e8141b73f8cb381cb2523a8712ff6f0e90e5ff8`.
Software verification remains distinct from failed autonomous acceptance.
