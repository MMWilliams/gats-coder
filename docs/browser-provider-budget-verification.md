# Provider request budgeting verification

Matrix recorded before implementation. Scope: `ledger/browser_budget.py` and
LocalOllama's upper section only. Browser/BrowserAgent recovery belongs to the
other owner. No inference, Docker, tokenizer endpoint, source/result edits in old
snapshots, sampler change, automatic checkpoint or history truncation.

Saved SMALL12 evidence: prompt counts31203/31640/32077/32514, generated192;
the next exact provider rejection reported32951 against32768. Initial native
wire JSON was30677 UTF-8 bytes with6568 measured prompt tokens. These saved
counters motivate the tests; no changed future request has an exact local count.

| Requirement/risk | Source | Runnable check | Independent pass criterion | Result |
| --- | --- | --- | --- | --- |
| Counter pressure despite small character history | SMALL12 saved provider counts | new provider-budget suite, saved-counter regression | Recovery before known overflow; unsafe ordinary request never dispatched | Passed |
| Single actual preparation | Provider-context preflight plan | native/JSON payload identity and mutation tests | Assessment and actual effective wire share detached payload, including protocol/schema/history | Passed; ordering and downstream limits checked |
| Honest per-instance usage | Provider counters describe completed request | missing/invalid/router/profile/epoch tests | Validated actual counts separate from uncertain next estimate; unknown stays unknown | Passed; outer metering rejection also retains actual wire counters |
| Changed Unicode/schema/template | Equal-size text can tokenize differently | identity/uncertainty tests | No exact next-count reuse or zero-growth claim for substitutions | Passed |
| Reserve and emergency bounds | Root-approved8192 output+2048 recovery envelope | scripted recovery/failure/fallback tests | Normal preserves sampler; recovery bounded to2048 generated tokens/two dispatch attempts per epoch; unknown failure exhausts it | Passed; hidden second wire call rejected |
| Native/JSON/fallback share admission | Existing native parser fallback | scripted and fake-local HTTP tests | JSON overhead independently assessed; no unsafe automatic fallback/retry | Passed |
| Typed provider rejection | Saved SMALL12 HTTP400 body | fake-local HTTP fixture | Valid requested/limit metadata only; raw error body remains operator-only; no blind retry | Passed |
| Compatibility | Existing transport/profile/privacy contracts | affected existing tests | Legacy chat APIs, role/history, raw logs and HTTP public strings preserved when possible; __new__ construction works |194-case gate passed before final counter-boundary fix; root final shared gate covers final integration |

Run new checks with existing test Python:

```powershell
& C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_provider_budget.py --tb=short -W error
```

Proposed interface: `prepare_request(messages,tools,transport=None,recovery=False)`
returns a detached immutable PreparedRequest; `context_assessment(...,recovery=False)`
returns `{state,admitted,telemetry}`. Ordinary pressure is `recovery/false`.
An explicitly bounded recovery request is `normal/true` or `insufficient/false`.
`new_context_epoch()` is called only after the controller validates and commits
actual sole checkpoint retirement; it never edits history itself.

## Implemented boundary and limitations

`PreparedRequest` stores an order-preserving immutable JSON snapshot. Accessing
`payload` returns detached data. Native tool declarations, role/history ordering,
JSON protocol expansion, format schema and original sampling options are prepared
once through the same builder used by assessment and dispatch. Nested declaration
and property ordering is preserved to avoid an unrelated template/prompt change.
Request identities bind ordered payloads; provider/profile identities bind model,
endpoint, known template metadata, thinking, mode and effective context/options.
Contract identities separately bind ordered tools/format/protocol. A downstream
wrapper may lower only `num_predict`; its actual effective payload is reassessed
and recorded. Other history/schema/context/output increases are rejected before
the HTTP request. Each prepared dispatch permits at most one generation wire call.

Per-instance `ProviderUsage` retains structurally validated nonnegative integer
`prompt_eval_count`/`eval_count` with request/profile/contract/mode/epoch and actual
limits. Missing, boolean, negative or unrelated cache fields remain unknown.
Actual counters are retained even when an outer cumulative-metering wrapper rejects
a received response. The raw provider response/logs are not modified or hidden.
`budget_telemetry()` exposes safe numeric/identity metadata for operators, not raw
messages or provider error bodies. Router/actor instances do not share state.

The next count is always an estimate, never an exact token count:

- With a matching same-epoch contract, use the last actual prompt and output
  counts plus conservative added serialized-segment bytes. Removed segments earn
  no exact token credit. Replaced equal-sized Unicode/text is still new content.
- With prior matching profile calibration but changed contract/epoch, use the
  observed high-water token/byte ratio with a20% margin and512 framing allowance.
- Without calibration, use wire bytes/2 plus512. All paths add uncertainty of
  at least1024 tokens or5% of the estimate. These are declared heuristics, not
  certified upper bounds or an exact tokenizer/template renderer.

Ordinary requests reserve their unchanged output limit (normally8192) plus2048
for recovery. Recovery requests cap actual `num_predict` to the remaining2048-token
emergency envelope and allow at most two dispatch attempts per epoch. A failure
without counters exhausts the allowance conservatively. Telemetry distinguishes
`recovery_generated_tokens:null` when actual use is unknown from the separately
charged budget; it never invents2048 measured tokens. A wrapper's attempted hidden
wire retry is refused. Native-to-JSON fallback is separately prepared/admitted;
unknown failed recovery cannot use fallback to bypass exhaustion.

A typed provider context rejection carries only validated requested/limit numbers
and safe identity metadata. Its public HTTP string and chained HTTPError remain;
raw body prose is not model/tool feedback. The rejected epoch stops rather than
blindly retrying a changed payload. Only a controller-confirmed valid retirement
calls `new_context_epoch()`. That clears stale prompt floors and emergency charges,
retains honest prior metadata/calibration, and makes no claim about exact removed
tokens. Pending pinned readback is ordinary budgeted continuation after reset.

Initial/unusual requests can still be underestimated because no exact provider
tokenizer is available. Large unassessable requests may instead be refused even
if a narrower checkpoint could theoretically fit; no unsafe retry is used to
discover that capacity. `wire_bytes` includes image/base64 payloads, so image-heavy
first requests may conservatively refuse although image embeddings are not text
tokens. No exact image accounting or unchanged universal visual capability is
claimed. The actual browser profile planned next uses text UI.

The legacy low-level `request()` API without declared context/output options
remains unassessed, with unknown limits; this preserves metadata/error collectors
and does not pretend those calls have proven capacity. Every `chat()` native/JSON/
fallback path and the declared router request is governed. Per-instance calls are
sequential, as in the existing actor; no concurrent-client safety claim is made.

## Recorded verification

Before behavior edits, all15 initial regressions failed, including the saved12-style
counter test under a small character history. XML:
`C:/Users/reese/outputs/ledger-provider-budget-before-20261104.xml`.
The first implementation passed those15; further tests added actual fake-local
HTTP dispatch, ordering, downstream mutation, typed rejection, images and wrapper
failure/retry boundaries. No real model was contacted.

The broader owned compatibility gate passed194 tests in19.08 seconds before the
last actual-counter boundary fix:

```powershell
& C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_provider_budget.py tests/test_browser.py tests/test_browser_transport.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py tests/test_browser_actor_profiles.py tests/test_browser_http_diagnostics.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-provider-budget-final02-20261104.xml
```

Final focused gate after that fix, exit0:

```powershell
& C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_provider_budget.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-provider-budget-sealed-20261104.xml
```

**28 passed in5.15 seconds**, XML5.081 seconds, zero failures/errors/skips.
The controller owner's real LocalOllama integration also reports15 native/JSON
checkpoint/epoch/readback cases passing. Root's final browser/worker gates are the
integration authority after all owners freeze; the earlier194 result is not
silently presented as a full run on the final counter-boundary revision.

Coordination found an existing subclass scalar named `_budget` in the capability
worker colliding with the new method. Its owner renamed that scalar to
`_token_budget` and added a focused regression. The observer/wire interface stays
shared; no model, source checkpoint, private grade or coding availability behavior
was modified by this owner.

Frozen owner hashes:

- `ledger/browser_budget.py`: `a0401840a33597a6a05750c182c886201d6ffab8d05d2fb2358ddd7cb5111240`
- Shared `ledger/browser.py`: `60e240e835247177d830c7edea58abc84a66452c3ab20cf0a556750181d44c94`
- `tests/test_browser_provider_budget.py`: `7b01ffa6fd336c175177924915bebf21335136620745c022ab14ab9f44e43263`

Conclusion: **Verified for the focused provider-budget contract; final shared
integration gate remains root-owned.** No inference, Docker workload, tokenizer
endpoint, hidden action selection, raw error feedback, old-result update or
regrading occurred. Improved real task completion remains unproved until a new
frozen unassisted trial and independent audit.
