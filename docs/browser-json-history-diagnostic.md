# JSON history codec postmortem

This diagnostic compares representation at the final saved request of completed
attempt `ledger-browser-lab-json9b-terminal-20261103-13`. It cannot change that
attempt's failed result and is not another browser task run. In that attempt an
answer string containing JSON-shaped action text is a valid answer envelope,
not a dispatched action. Another completed attempt emitted a valid click under
the same schema, so an unreachable click grammar has not been established.

The obligations below were written in the new module's docstring before its
behavior was implemented; this separate matrix records them after the first
CPU test run. No inference was used to develop or verify this diagnostic.

| Requirement and basis | Verification | Result |
| --- | --- | --- |
| Isolate only the history codec: preserve every original role, value, thinking field, existing content byte, tool result, task, schema and option. Parent's diagnostic scope. | Exact nested payload equality after restoring the one changed assistant; paired requests equal their source with only seed added. | Pass |
| Encode each previous single-call assistant action as deterministic JSON appended to its existing content; remove only that assistant's `tool_calls`. Preserve multiple-call and nonassistant records. Parent's comparison definition. | Exact content and input immutability assertions; untouched-record equality. | Pass |
| Default three paired seeds 7, 17, 41; one completion per arm per seed, fixed before calls. No retry, dispatch, browser, feedback or grader. Parent's bound. | Stub captures exactly six requests in declared order; each remains independent of previous responses. Errors do not add requests. | Pass |
| Report actual strict decoder acceptance without repairing or unwrapping output. Observed answer-string ambiguity. | Valid answer containing JSON stays an answer; malformed envelopes, duplicate keys and mixed branches remain invalid; original response is unchanged. | Pass |
| Preserve source artifacts and expose experiment provenance. Existing frozen-run policy. | Source hashes checked before/after calls; drift stops requests; existing output directory rejected before any request. | Pass |
| Select the last saved chat request, not a later metadata request. Saved request-log format. | Appended `/api/show` fixture is ignored. | Pass |

CPU command: `C:\Users\reese\miniconda3\python.exe -m pytest -q tests/test_browser_json_history_diagnostic.py --tb=short`

Result: **15 passed in 0.13s**. These are injected-request CPU tests, not model
performance results. No source runtime file is modified by this diagnostic.

The manifest is written before the first request. `completions.jsonl` contains
every exact request payload and returned raw response, including invalid output.
`report.json` contains contract classification and token counts, with zero actions
dispatched and zero grader calls. The default run makes six serial completions
with a maximum 90-second request timeout each. It bypasses `chat` and preflight
so no additional codec adaptation or request is introduced. All original model
options remain unchanged except the preregistered seed.

Executed from the repository root after independent review and CPU checks:

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_json_history_diagnostic --input 'C:\Users\reese\outputs\ledger-browser-lab-json9b-terminal-20261103-13\01-intake\model-calls.jsonl' --output 'C:\Users\reese\outputs\ledger-browser-json-history-diagnostic-20261103-01'
```

Interpretation is limited to this frozen conversation state. Contract validity,
a returned tool choice, or a model final answer does not prove task correctness,
successful browser action, recipient correctness, memory accuracy or completion.

## Actual six-completion result

The collector finished all six in9.9s, exit0. All four frozen source/input
hashes remained unchanged, all responses had done_reason=stop, and no browser
action or grader call occurred. Neither output arm was fed back into another
request. Default seeds7/17/41 were committed in the manifest before inference.

| Seed | Baseline mixed historical encoding | Historical actions encoded as JSON |
| --- | --- | --- |
| 7 | Terminal answer announces clicking | Tool browser_click, target p3 |
| 17 | Terminal answer announces clicking | Tool browser_click, target p3 |
| 41 | Terminal answer narrates intended login | Tool browser_click, target p3 |

Only assistant indexes2/4/6 changed; all original thinking/content prefixes,
tool observations, system/user text, schema and model settings were preserved
apart from the paired seed. Actual source13 has no native call IDs or extra
call metadata. Input token counts were3941 vs3904 as expected from the codec
change. The selected p3 is the actual observed Sign-in control in this saved
state, not an invented target.

This supports a representation effect at one frozen transition:0/3 proper tool
decisions in baseline versus3/3 in the JSON-history arm. It is not an autonomous
task pass, proof of general causation across sites, or permission to execute
action-shaped final-answer text. The production wire-history change and a fresh
full browser trial remain unimplemented/unrun at this handoff.
