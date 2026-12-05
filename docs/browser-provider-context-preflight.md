# Provider-aware context recovery: next implementation

Planning only, 2026-11-04. This review used local source, saved SMALL12 logs and
primary documentation. No model requests, endpoint probes, tests, installations,
model/package downloads, grading or runtime changes were performed.

## Observed gap and available measurements

LocalOllama currently returns only the response message, discarding provider
usage counters. BrowserAgent meters serialized JSON characters. JSON transport
also appends protocol/tool definitions inside the system message, beyond its
current history-only calculation. Thus the client character ceiling is not the
provider's token ceiling.

SMALL12's last four successful actor prompts reported 31,203, 31,640, 32,077 and
32,514 tokens, each generating 192 tokens. The next request was rejected at
32,951 tokens against 32,768. With an illustrative 8,192 output reserve plus
2,048 recovery headroom, the 22,528 soft threshold would already have been crossed
by request 37 (prompt 22,900), well before failure 60. These are saved provider
measurements, not estimates.

Ollama documents prompt_eval_count and eval_count on completed responses; they
describe the request already executed, not an exact count for a changed future
request. [Chat API](https://docs.ollama.com/api/chat)

The reviewed 0.34.2 public route table has no tokenize/count route. Internal
llama-server exposes apply-template/tokenize on its runner port; those are not
the public Ollama API and should not be discovered through ephemeral log ports.
[Pinned public routes](https://github.com/ollama/ollama/blob/v0.34.2/server/routes.go),
[internal runner implementation](https://github.com/ollama/ollama/blob/v0.34.2/llm/llama_server.go)

The implementation-specific _debug_render_only flag returns rendered text and
image count, not token count. It was not probed. Do not assume num_predict:0 is
a certified zero-generation counting API. A future exact adapter needs a verified
provider counter or identical renderer/tokenizer; none is established here.
[Pinned request/debug types](https://github.com/ollama/ollama/blob/v0.34.2/api/types.go)

## Proposed API and recovery contract

1. Add a pure prepare_request(messages,tools,transport) representation used by
   both actual chat dispatch and budgeting. Include native tool definitions,
   effective template/think profile, JSON protocol/system expansion and schema.
   Reassess before native-to-JSON fallback; it cannot bypass admission.
2. Retain per-model ProviderUsage: request identity/hash, transport/template/model
   identity, context limit, output limit and validated provider prompt/output
   counts. Keep missing/invalid counters unknown; never substitute router usage
   or silently label zero/missing data as measured. Preserve raw responses/logs.
3. Expose context_assessment(prepared_request) with separate fields for last
   measured prompt, next-request estimate/quality, output reserve, recovery
   reserve and state(normal/recovery/insufficient). Estimates must account for
   added/replaced messages and changed schemas. A character ratio or length delta
   is not exact: equal-length Unicode, code and schema replacements can tokenize
   differently. Native/JSON/template changes invalidate the matching anchor.
4. Trigger early pressure using actual prior prompt counts plus reserved output
   and recovery capacity. In bounded recovery, narrow to valid checkpoint
   creation when the existing observed-source/record preconditions permit it.
   The model still chooses the call, summary and IDs; retain the exact registered
   receipt, explicit readback and independent grading. No automatic checkpoint,
   argument repair, source selection, facts, task action or success claim.
   The recovery declaration must describe valid current preconditions too: after
   observed UI, a nonempty chosen record/source selection is required. Narrowing
   names alone while advertising both selections as optional repeats the existing
   contract gap. Preserve caller restrictions; do not fill those arguments for
   the model or introduce task-specific selectors.
5. Keep enough capacity for a checkpoint call/result. If the model does not make
   a valid checkpoint within that capacity, stop explicitly incomplete before
   dispatching another unsafe request. Do not silently truncate instructions,
   lower the task to fit, raise context or add a tool-specific quota.
6. Successful explicit retirement begins a new context epoch. Do not keep the
   old large prompt count as the current floor, nor claim removed-token counts
   are exact. Reassess new instructions/tools/pins and calibrated uncertainty.
   A typed provider context rejection(requested,limit) is an exact rejection of
   that request; it does not authorize blind retry or hidden history removal.

This can prevent the observed unbounded approach to capacity. Without an exact
next-request counter it is still conservative admission, not a universal proof
that every first request, changed template, image or unusual text fits. Refuse
unassessable large requests rather than mislabel estimates as exact. Initial
recovery budgets should be justified and frozen before the next real trial.

## First runnable regressions to add

| Case | Independent pass criterion |
| --- | --- |
| Saved12-style increasing usage with small character counts | Enter recovery before the known overflow; unsafe request is not sent |
| Missing/boolean/negative counters and cache metadata | Unknown/invalid values never become fabricated exact capacity |
| Native versus JSON protocol/tool/template change | Prepared payload includes actual overhead; fallback is independently admitted |
| Equal-sized high-density Unicode/schema replacement | Estimate uncertainty remains explicit; no zero-growth exact-count claim |
| Valid sole checkpoint and pinned readback | Model authorship/args/receipt unchanged; new epoch resumes without stale high-count poisoning |
| Failed/mixed checkpoint or exhausted recovery reserve | No history retirement, UI action or false completion; bounded observed failure |

Run these first with scripted local providers and the existing context/source/
native/JSON suites. Preserve the full user task and private outcomes. Then freeze
new sources for one unassisted real trial and independent audit. Nothing in this
note is implemented or evidence of improved model completion.
