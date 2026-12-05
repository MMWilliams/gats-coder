# Browser transport diagnostic

This is an independent tiny browser fixture, not a rerun or substitute for the
six-case browser-lab acceptance suite. Previous benchmark artifacts stay intact.

## Preregistered protocol

Three fresh serial attempts use actual LocalOllama and BrowserAgent.ask:

1. legacy_drop_thinking: diagnostic shim removes thinking/reasoning_content from
   model responses before the current agent receives them.
2. preserved_native: current native transport and full assistant-message retention.
3. preserved_json: current JSON-constrained transport and current agent retention.

Only one initial task prompt is supplied. All arms have the same page, visible
request, four primitive browser tools, model defaults, 12-tool limit, 120-second
limit and 120000-character context budget. Each starts with an independent HTTP
server, browser and conversation. Card IDs are generated only after actual saves.
The agent cannot access server state, evaluation, code, file, or memory tools.
There is no completion callback, coaching, mutation guard, retry controller or
automatic task completion. Duplicate saves and sends remain possible.

Before inference, source review found that the JSON adapter also turned tool
results into user messages, resetting effective template reasoning history.
The parent agent fixed that independently and tested it before the diagnostic
freeze. The current JSON arm retains original roles, tool calls and thinking;
its static output protocol/schema still differs from native. The native pair
isolates the dropped-reasoning variable while using the same current context
limits, compactor and no-truncation settings.

Pass requires exactly one correctly titled card, exactly one delivered reply
containing its real ID, and an actual model final answer within budget. Application
success without model completion, duplicates, fabricated IDs, or software-limit
answers fail clean completion. Evaluation occurs only after ask returns/raises.
No task answers or private grading data from browser_lab are used.

## Verification matrix, defined before inference

| Requirement/risk | Source | Runnable check | Pass criterion | Initial status |
| --- | --- | --- | --- | --- |
| Real saved/send behavior and duplicate detection | Reported duplicate-write failures | tests/test_browser_transport_diagnostic.py real HTTP/Chromium checks | Real UI writes observed; duplicate rows retained and rejected by evaluator | Passed in 18 checks, including actual Chromium |
| One prompt and model-owned final | User's prompt-only requirement | Scripted actual BrowserAgent regression | No callback; extra tool calls do not receive success feedback; model final required | Passed; run02 native/JSON returned real finals, legacy limit stayed a failure |
| Correct receipt identity | Reported fabricated IDs | Evaluator negative cases | Invented or partial IDs fail | Passed; actual run02 replies contain generated IDs |
| Transport comparison preserves provenance | Native template contract and recorded thinking loss | Three serial local-model arms and model-calls/agent-responses/tool-calls transcripts | Every dispatch is model-authored; retained/dropped reasoning matches assigned arm | Run01 exposed provider-side loss; actual render proof and run02 verify replay |
| No silent source changes or live help | Frozen-run integrity | SHA256 manifest before and after each arm | Diagnostic, ledger/browser.py and ledger/mcp.py remain unchanged | All three hashes unchanged within each run; provider fix happened between runs |
| Bounded local execution | User privacy and engineering resource limits | Unit budget/boundary checks plus real run | Loopback-only client/fixture; 12 tools/120 seconds; no hidden retries or success termination | Passed; resource-limit answers never counted as model finals |

Commands from C:\Users\reese\gats-coder:

    C:\Users\reese\miniconda3\python.exe -m pytest -q tests/test_browser_transport_diagnostic.py --tb=short
    C:\Users\reese\.ledger\venv\Scripts\python.exe -m experiments.browser_transport_diagnostic --output C:\Users\reese\outputs\ledger-browser-transport-diagnostic-20261103-01

Final pre-inference checks: 18 passed in7.68s, including actual Chromium and a
save-before-send negative case. No model inference was used by these tests.

## Actual results and provider render proof

Run01: C:\Users\reese\outputs\ledger-browser-transport-diagnostic-20261103-01

| Arm | Application | Model final | Tools | Seconds |
| --- | --- | --- | --- | --- |
| Legacy drop thinking | Correct, one save/send | No, resource limit | 12 | 31.57 |
| Retained thinking fields/native | Correct, one save/send | Yes | 5 | 12.93 |
| Retained thinking fields/JSON | Correct, one save/send | No, invalid structured response | 5 | 11.04 |

The run01 native pass did NOT establish effective reasoning replay. The native
pair's first six total prompt token counts were identical even though one request
carried1343 characters of historical thinking and the other carried none. The
JSON final content was {"browser_snapshot":{}}, outside its declared envelope.

The installed model's /api/show template reads message.reasoning_content or a
think-delimited prefix in assistant content. It never reads message.thinking.
Actual Ollama render-only requests proved the gap:

- With historical thinking fields:6215 rendered characters, SHA256
  60ad2734f6aa13ad2f100d7f60ea60ee2c1076abf5a10797cca28c60ba21622a.
- Removing those fields: byte-identical rendered prompt and hash.
- Moving the same model-authored thinking into the template's supported content
  prefix:7552 characters, different hash.

Evidence is render-only-native.json beside run01. These requests used
_debug_render_only:true, which returns _debug_info.rendered_template without
model inference in the pinned service
([API types](https://github.com/ollama/ollama/blob/v0.34.2/api/types.go),
[native handler](https://github.com/ollama/ollama/blob/v0.34.2/server/routes.go)).

The parent agent then added a preflight-detected compatibility path that copies
existing assistant thinking into that template's supported content form for
serialization. Stored history stays unchanged; no thoughts, plans, facts or
task advice are invented. Other templates pass through. A second actual
render-only check through LocalOllama.chat confirmed THINKING_REPLAY_PROBE reached
the rendered prompt and the input history remained unchanged:
C:\Users\reese\outputs\ledger-browser-transport-render-proof-20261103-02.json.

Run02 used the identical diagnostic fixture/prompt/tools/budgets with that frozen
provider compatibility fix:
C:\Users\reese\outputs\ledger-browser-transport-diagnostic-20261103-02

| Arm | Application | Model final | Tools | Seconds |
| --- | --- | --- | --- | --- |
| Legacy drop thinking | Correct, one save/send | No, resource limit | 12 | 27.88 |
| Preserved native with actual replay | Correct, one save/send | Yes, clean | 6 | 15.57 |
| Preserved JSON with actual replay | Correct, one save/send | Yes, clean | 5 | 12.40 |

The first native pair isolates dropped reasoning at the client boundary, but
only run02 actually changes the provider-rendered history. Both attempts are
retained; no live correction or retry occurred inside an arm.

Independent historical review also classified the two earlier HTTP500 errors as
Jinja "No user query found in messages", not invalid tool-call parsing. Their
preceding prompt counts were31904 and32244 with a32768 context. Native service
front-truncation can remove the sole user query. The parent disabled silent
truncation/shift and made client budgeting include full serialized history/tools.
Those context protections are identical across all diagnostic arms and are not
the isolated variable in the native comparison.

Conclusion: the provider contract defect and narrow save/send completion fix are
verified by rendered-input evidence plus actual local-model browser behavior.
One attempt per arm is not broad reliability or a statistical causal estimate.
Full browser-lab acceptance and accurate memory retrieval remain separate gates.
