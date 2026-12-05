# Explicit terminal decisions

Browser implementation, 2026-11-04; opt-in `task_finish-v1` is now implemented in
BrowserAgent, LocalOllama, normal browser chat and the directory collector. The
capability evaluation worker still uses the legacy protocol; its opt-in setup and
reporting integration remain future work. Original source: immutable pilot04
and its independent audits. All ten artifacts and saved database states
were correct, but only seven trials passed all criteria. Native hostile extraction
saved/read the correct result, then repeatedly requested identical writes while
thinking it would finalize. JSON reports and acknowledgment recovery claimed
completion without rereading their output artifacts. Existing private outcome,
readback and invariant checks must remain unchanged.

Browser SMALL18 supplies a second motivation: with all28 tools offered, its
first JSON response selected the legacy answer string and repeated planning
prose until the8192-token output cap, without an action. This does not prove
that a terminal tool will improve action selection or source readback. Preserve
the existing capped-malformed-reply/no-dispatch behavior in regression coverage.

Introduce a versioned, opt-in completion_protocol=task_finish-v1. The model must
choose task_finish({status,summary}) as an ordinary typed tool. Status is completed,
blocked or incomplete; summary is a nonblank string. The broker validates syntax,
records the original arguments and returns a terminal receipt with no file/DB
effects, hidden grading, readback advice or automatic completion inference.

A generic explicitly registered BrowserAgent terminal mechanism should append
the successful sole call's normal tool response and stop without another model
request. Preserve model-authored arguments, raw call/ID and receipt, and record
completion_channel=task_finish. A serialized report produced from those arguments
is a typed model decision, not a fabricated final assistant message. Arbitrary
webpage or tool text cannot terminate an agent.

Reject an entire mixed finish/action turn before any call executes; retain all
call IDs and error receipts and count attempts against the existing tool budget.
Malformed arguments, unsuccessful/forged receipts, token/time overrun and requests
beyond the tool budget cannot terminate successfully. An allowed final slot may
contain a sole finish. Parent waits for confirmed worker exit before its one
private grade. A completed claim can still fail truth, readback or invariants.

Keep legacy default behavior exactly as pilot04. Under task_finish-v1, an
unexpected text final remains visible and is a protocol failure; never reparse
an answer string as an action or silently convert an old report into a tool call.
For JSON transport, use the ordinary typed tool envelope directly and optionally
omit its legacy answer-string branch in this explicitly selected mode. Native
and JSON arms must share status/schema semantics. Pin mode, terminal schema,
bound tools, public requirements and sources in a new setup and frozen runtime.

The declared summary schema also needs a finite character bound, enforced by
both native runtime validation and JSON constraints. Choose and document that
public interface bound before the first tests. An unbounded summary merely moves
the demonstrated repetition opportunity into another field. Even a correctly
bounded terminal claim may be premature or false; it must never imply a passing
outcome without the existing independent checks.

| Requirement/risk | Source | Runnable check to add | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Unambiguous model decision | Pilot04 finalization loop; pilot03 nested action string | Native/JSON scripted worker plus actual frozen smoke | Sole model finish stops once; exact Unicode args/call/receipt preserved, no inferred facts or extra model call | Browser contracts passed; worker integration/frozen smoke pending |
| Finite terminal summary | SMALL18 planning repetition under an unbounded answer string | Native/JSON schema and runtime exact-boundary/over-boundary cases | Shared declared finite bound; overlong summaries reject without truncation or repaired arguments | Passed; shared1024-character native/JSON checks |
| Mixed-turn side effects | Existing ordered batch protocol and authorization invariant | Finish with write before/after it in a batch | No dispatch from either mixed turn; every call/error retained and budgeted | Passed; browser mixed/malformed/over-budget cases |
| Receipt integrity | Existing exact native/JSON transcript rules | Malformed/extra/blank/forged/unregistered terminal cases | No false stop or repair; caller registration and exact successful receipt required | Passed; broker and redaction regressions |
| Resource bounds | Existing actual runner budgets | Last-slot/over-budget/deadline/aggregate-token tests | Last allowed finish works; overrun cannot dispatch or claim success | Browser guards passed; opt-in evaluation worker pending |
| Independent verification | Actual04 missing-output-read failures | Correct artifact with/without readback, then finish | Existing parent truth/readback/invariant checks decide success only after exit; missing readback still fails | Browser false-claim grade passed; artifact/readback worker integration pending |
| Legacy compatibility | Immutable04 setup/protocol | Existing capability/native/JSON suites plus opt-in mode tests | Default behavior unchanged; old answer string is never executed as a tool | Passed in1076-check assembled gate |
| Honest completion channel | User no-help requirement | Raw model/call/result reconciliation | Explicit model terminal decision labeled distinctly from assistant text or host stop | Browser reconciliation passed; actual trial pending |

Implementation verification is recorded in
[the agent report](browser-terminal-agent-verification.md),
[the broker report](browser-terminal-contract-verification.md),
[protocol regressions](browser-terminal-protocol-verification.md) and
[normal chat/collector integration](browser-terminal-profile-verification.md).
The matrix above remains the design's broader acceptance plan, including a future
fresh frozen model trial. Software checks do not establish autonomous task success.
Freeze a new runtime before that trial; never regrade an old result.
