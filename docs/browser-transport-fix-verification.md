# Preserve Ledger's model-owned conversation state

Source evidence: completed prompt-only trials contain native Ollama assistant
`thinking` on every model response, but BrowserAgent reconstructed tool-call
messages without that field. Ollama's official tool loop appends the full
response message. The installed model template retains reasoning across tool
turns since the last real user query. Dropping it is a transport defect; whether
preserving it fixes autonomous behavior needs separate real-model evidence.

Sources: [official tool loop](https://github.com/ollama/ollama/blob/main/docs/capabilities/tool-calling.mdx),
[installed-version chat request](https://github.com/ollama/ollama/blob/v0.34.2/api/types.go),
[installed-version prompt truncation](https://github.com/ollama/ollama/blob/v0.34.2/server/prompt.go).

Prior HTTP500 server logs report `No user query found in messages` near the
32,768-token window. Client requests still contained the initial task; server
front truncation can remove that user turn. This explains those faults, not all
earlier repetitions. Both issues must be fixed together, with no silent loss of
instructions or model-owned state.

| Requirement / risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Preserve full model-owned assistant state | Official append-message loop and installed template | `python -m pytest tests/test_browser_transport.py -q` | Thinking, content, tool calls and provider IDs reach the next request unchanged | Pending |
| JSON transport preserves the same thinking field | Existing alternate serializer | Same checks | Tool-call and final-answer conversion retain raw thinking | Pending |
| Tool data does not reset the real user query | Installed model template and JSON adapter role conversion | Same checks | Original tool roles/calls survive JSON transport; no synthetic user turns | Pending |
| Memory tools cannot erase still-current UI controls | Completed logs contain54 requests with no control array | Same checks | Latest actual UI observations remain intact across non-browser tool results | Pending |
| Context accounting includes reasoning and tool definitions | Long-trial token counts and lost-user fault | Same checks | Oversized reasoning/tool schema stops before another inference, preserving original task | Pending |
| Server cannot silently prune task/history | Installed v0.34.2 API and prompt truncation | Same checks | Native and JSON payloads specify truncate=false and shift=false | Pending |
| Existing tools, budgets and error recovery remain intact | BrowserAgent public behavior | `python -m pytest tests/test_browser.py tests/test_browser_lab_prompt_only.py tests/test_browser_transport.py -q` | Existing checks pass, no success callback/coaching added | Pending |
| Actual autonomous improvement | User's one-prompt requirement | Independent native/legacy/JSON diagnostic, then fresh bounded original intake | Correct save/send once and model-issued final; no runtime help or post-run oracle feedback | Pending |

Before fixes, seven new transport checks failed; after the first fixes they
passed. Two additional reproductions then failed for JSON role conversion and
UI controls aging out after memory calls. All nine subsequently passed, along
with57 existing browser/primitive checks: **66 passed in2.83s**. A tenth native
snapshot counterpart was added afterward. These checks establish transport/data
retention behavior, not autonomous task success.

Full provider assistant messages are retained, including thinking and tool IDs.
JSON transport now changes output encoding while preserving original history
roles/tool calls. Context accounting includes reasoning and tool definitions;
native/JSON requests disallow server truncation and context shifting. Character
accounting is conservative bookkeeping, not an exact token count. Oversize
requests may fail at a resource bound; they must not lose the original task.

The compactor protects the latest two actual UI observations. Memory, source
reads and errors cannot age them out merely by being more recent tool results.

## Installed template compatibility

The first real diagnostic's native arm completed cleanly, but that alone was
not causal proof. Its token counts matched the arm dropping thinking. An actual
server render-only check then proved that the installed Jinja template ignored
the API thinking field: with/without that field the rendered bytes were identical.
The template reads reasoning_content and has an explicit content fallback using
think delimiters. A detected-template compatibility path now serializes only
existing model-owned thinking through that fallback, preserving stored messages,
roles and tool calls. It adds no outside reasoning or task answers. Other
templates retain native-field serialization.

Two new checks failed before that compatibility change and passed afterward;
the full affected browser/transport/adapter group passed70 checks in3.01s.
Actual LocalOllama preflight/chat plus server render-only output now contains the
sentinel model state, with input messages unchanged. Evidence is
`outputs/ledger-browser-transport-render-proof-20261103-02.json` under the user's
output directory. The fresh three-arm diagnostic is separately versioned02.
Template delimiter ambiguities fail closed instead of silently changing state.

## Explicit generation profile

Longer original tasks now save/reply correctly but can continue reasoning until
the context fills. The next controlled trial selects the installed model's
non-thinking profile explicitly, without changing weights or task data. This
is not an automatic retry or switch inside a run. Defaults remain auto-detected.
Native non-thinking sampling defaults already exist in LocalOllama (temperature
.7/top_p .8); thinking uses .6/.95. Both use32k context/8192 maximum output.

| Requirement | Source | Check | Pass criterion |
| --- | --- | --- | --- |
| Honor explicit mode after capability preflight | Caller profile and observed context exhaustion | test_browser_transport.py | thinking=false survives preflight and reaches both transport payloads; auto defaults remain |
| Do not invent unsupported thinking capabilities | Existing preflight contract | Same checks | Explicit true on a model without thinking fails before chat |
| Profile is fixed and reviewable | User no-intervention requirement | Fresh manifest/request audit | One declared mode for the whole attempt, no runtime switch or task/grade changes |

Final scoped software result after optional local-model selection:
**571 passed in59.75s**, no failures or skips. Native/JSON message replay,
capability/profile validation, current-UI retention, exact storage, candidate
commits, notebook isolation and existing web checks all passed.

Actual longer tasks still fail clean completion. Non-thinking9B repeated saves;
the installed8B variant fabricated a request and never used its form. These
failures do not invalidate the proved transport repairs, and the repairs do not
establish broad task acceptance. Ledger's normal guarded worker separately
passed one intake component in18decisions with software completion and built-in
helpers; that result must not be relabelled a raw-model pass or six-case success.
