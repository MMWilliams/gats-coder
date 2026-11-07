# Explicit browser terminal protocol verification

Scope: new tests only in test_browser_terminal_protocol.py. Root owns BrowserAgent
and provider integration; the broker owner implements ledger.browser_terminal.
No live provider, browser, container, private grader or actual capability trial
is part of these tests. The terminal decision remains a model claim, not a truth
or readback certificate.

Agreed before baseline: completion_protocol is strictly `legacy` (default) or
`task_finish-v1`. The opt-in tool is task_finish with exact status/summary fields;
status completed/blocked/incomplete, summary nonblank and at most1024characters.
Schema uses minLength1/maxLength1024; runtime/shared JSON semantic validation
rejects whitespace. No regex schema expansion. Opt-in rejects check_complete and
browser-owned duplicate task_finish declarations. Hook signature is
before_tool_dispatch(name,arguments), including the registered terminal call.

The agent owns a fresh TaskFinishBroker for each ask. A sole accepted finish
appends the model's original call and a normal tool receipt, sets
completion_channel/terminal_decision/terminal_receipt/terminal_call, then returns
the JSON-serialized model decision. It never makes another model request or
appends a synthetic assistant final. The broker's receipts are instance-issued,
identity-bound and immutable for acceptance; equal forged copies are invalid.

| Requirement/risk | Source | Runnable checks | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Sole explicit native/JSON terminal decision | Design; SMALL18 prose loop | Scripted Agent plus real LocalOllama loopback HTTP | Exact args/Unicode/call IDs/raw JSON/receipt preserved; one finish, no extra model call | 74 focused / 452 affected passed |
| Strict finite bounded arguments | Root API; design finite summary | Broker/parser/Agent boundaries, invalid values and1024/1025Unicode | No coercion/truncation/extras/nonfinite values; blank rejects both modes | Native, broker and JSON boundaries passed |
| Mixed finish/action batches cannot act | Design ordered-effect boundary | Action/finish in both orders and repeated finish batch | Entire turn rejects before hook/broker/browser effects; all IDs/errors retained and tool attempts counted | Initial/review failures retained; final passed |
| Forged/unregistered text cannot terminate | Broker registration requirement | Equal/mutated/foreign receipts, ordinary tool output, unsolicited native text | No fabricated success; text remains visible and raises opt-in failure | Identity, redaction and forged-output checks passed |
| Existing resource limits still govern terminal calls | Root API; existing provider limits | Last slot, zero/consumed tool budget, timeout hook, context/token rejection | Finish only within limits; hook checks terminal; no retry or automatic completion | All resource-boundary cases passed |
| Required readers/recovery cannot be bypassed | Existing readback invariants; root refinement | Empty required-reader/recovery menus and legitimate finish-only empty normal menu | Required/recovery empty stays incomplete; normal completed action list may expose finish alone | Empty-menu cases passed |
| Bound contracts and ownership remain intact | Caller-owned dynamic schemas | Agent bound-menu test, duplicate namespace rejection, legacy named tool | Broker appended after caller binding; no browser tool mutation or namespace override | Bound menu, collision and full28-menu admission passed |
| Provider protocol and output length evidence | Existing raw HTTP logging and capped malformed response | Real LocalOllama prepare/decode, JSON tool-only format,8192length malformed raw | No legacy answer branch opt-in; length stops before decode/dispatch, raw provider response retained | Real loopback native/JSON/fallback/length cases passed |
| Legacy compatibility | Existing native/JSON behavior | Explicit default/legacy and existing suites | Native text and legacy JSON answer unchanged; no prose reparsing into action | Selected existing compatibility passed |

Run from C:/Users/reese/gats-coder:

```powershell
C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_terminal_protocol.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-terminal-protocol-20261104-01/fail-before.xml
```

Retain the fail-first XML before production edits; use new report filenames for
final checks. Appropriate subsequent compatibility includes existing transport,
JSON contract/replay, provider budget/recovery, context/pinned-source and normal
chat tests. Root owns the final assembled gate and any fresh actual trial.

## Executed evidence and review additions

- `fail-before.xml`:42 initial cases,26 failures/16 passes,1.31seconds,exit1,
  before root edited BrowserAgent. All26 failures were its absent protocol API;
  the unchanged legacy text path and the broker owner's already-landed strict
  validation/identity implementation passed. Root's subsequent initial98-case
  union (these42 plus56 broker cases) passed.
- `first-full.xml`:60 passes,1.93seconds after root's initial integration.
  Added independent JSON semantics, exact-bound Unicode, caller-bound menus,
  reset/empty-recovery/context limits and actual loopback LocalOllama native/JSON
  call history. The8192length-stop fixture preserves malformed raw response and
  proves no decode/dispatch/accepted terminal decision.
- Review found receipt acceptance before redaction could trust altered terminal
  text and retain unredacted result text in events. `review-fail-before.xml`
  records that failure plus malformed mixed batches in both orders and a
  nondictionary call:4 failures,0.45seconds. Exact call IDs/no effects/tool counts
  are required; no raw fixed-protocol value may leak through redacted tool/event
  results. These are additional reviewer regressions, not changed expectations.
- `shared-provider-fail-before.xml`:1 failure,0.31seconds; sequential agents
  sharing a provider inherited the last constructor's mode. The test requires
  each ask/clear to restore that agent's explicit protocol, without extra calls.
- `sole-malformed-fail-before.xml`:4 failures,0.86seconds; two remaining native
  checkpoint predicates crashed on function:null or a nondictionary call in
  normal/recovery paths, losing the normal error receipt. The new cases preserve
  the same IDs, count attempts and permit no effect or terminal acceptance.
- New criterion requested after the initial core gate: use the existing public
  full28-tool SMALL17 fixture with raw declarations and actual Browser binding,
  the new Agent system/protocol and registered finish declaration. Both must
  retain normal first admission at32768context/8192output/2048recovery reserve,
  with no provider request, DB creation, budget relaxation or checkpoint-only
  workaround. Both current cases pass. Native parser500 to JSON fallback also
  preserves the tool-only terminal grammar. Three-case XML
  `offline-admission-fallback-first.xml`:3 passes,0.92seconds. This new admission
  criterion was already satisfied; no failing baseline is claimed for it.

Root implemented fixes against these regressions. Final evidence below was
captured after core source freeze; actual task success remains pending.

## Final verified software evidence

- `focused-final.xml`:74 passes,2.53seconds,exit0, warnings as errors. All original
  contracts and reviewer failures now pass. Two further native encoded-argument
  cases reject duplicate JSON keys and NaN before the dispatch hook, preserving
  their raw call and counted error before a later valid terminal call.
- `affected-final.xml`:452 passes,0 failures/errors/skips,12.71seconds,exit0,
  warnings as errors. Includes these74 and56 broker cases plus existing native
  transport, JSON contract/replay, provider budget/recovery, context, pinned-source,
  source-controller/source-context/checkpoint coverage. These counts overlap the
  focused result; they are not526 unique cases.
- `affected-before.json` / `affected-after.json` prove the seven relevant core,
  broker, budget/context/work and test source hashes stayed unchanged during this
  gate. Root's frozen browser core SHA is
  `e65086531130d338b0f67c7930f87f0b24c943e658b25c763f657fa3cfd818f0`.
  The XML hash and exact executed counts are in the after receipt.

Exact affected command:

```powershell
C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_terminal_protocol.py tests/test_browser_terminal_contract.py tests/test_browser_transport.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py tests/test_browser_provider_budget.py tests/test_browser_provider_recovery.py tests/test_browser_context.py tests/test_browser_pinned_source_contract.py tests/test_browser_source_controller.py tests/test_browser_source_context.py tests/test_browser_source_checkpoint.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-terminal-protocol-20261104-01/affected-final.xml
```

Conclusion: the explicit terminal core and selected compatibility are verified
on these frozen sources. Normal chat/probe wiring is owned by the other source
owner and excluded from this selected gate; root owns the assembled final gate.
No live inference, actual browser episode, private grader
or autonomous completion was run or claimed by this verification.
