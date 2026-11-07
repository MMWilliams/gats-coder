# Ollama JSON grammar accounting

SMALL17 used JSON actor transport, but the normal full-menu request was refused
before dispatch. The existing request estimator counted both the JSON action
protocol inside the system message and the output `format` grammar. The protocol
is prompt input; the reviewed Ollama 0.34.2 / llama.cpp b10969 implementation uses
`format` for output grammar rather than adding it to the model prompt.

This change separates those accounting inputs. It does not remove the protocol,
change the wire request, alter the task or grader, increase context/output/recovery
budgets, or claim exact token counts. Unknown `PreparedRequest.create` callers
remain conservative. Native tools, images and all effective message text remain
counted. Full request and contract hashes must retain the grammar.

| Requirement / material risk | Source | Runnable check | Explicit pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Saved full MCP JSON menu should not be refused solely for grammar double-counting | SMALL17 saved 28 declarations/public prompt; parent diagnosis | New test_browser_grammar_budget.py offline saved-payload case | Ordinary admission with original messages/tools/wire and reserves8192+2048; estimate remains inexact | Raw and real bound-menu cases pass |
| Unknown adapters remain conservative | Parent compatibility requirement | Explicit/default/unsupported accounting-policy cases | Default counts format; unknown policy cannot opt into exclusion | Pass |
| Prompt versus grammar accounting is explicit | Pinned provider contract | Prepared request field/segment and grammar-only mutation cases | Grammar is excluded only under the declared Ollama policy; full hashes still change | Pass |
| Calibration uses the same basis and old anchors cannot transfer | Existing measured-usage contract | Ratio/contract/policy-change cases | Ratios divide by prompt-input bytes; policy identity invalidates matching old usage | Pass |
| Native protocol/images are still bounded | Existing provider safety contract | Native equivalence and JSON image-heavy refusal | Text, native schemas and images counted; large unknown prompt refuses without dispatch | Pass, native and JSON |
| Removing prompt double-counting does not remove grammar resource bound | Parent resource requirement | Separate grammar-only boundary cases | Grammar beyond the previous uncalibrated byte ceiling refuses; small prompt cannot conceal unbounded format | Pass, normal/recovery exact boundary plus one byte |
| Actual HTTP wire and downstream sealing remain unchanged | Existing prepared-request contract | Loopback HTTP success, grammar mutation and provider400 cases | Same serialized payload; mutated grammar rejects before HTTP; provider context rejection remains typed/no retry | All three actual loopback HTTP cases pass |

Before behavior edits, preserve the first failing XML under NEW
`C:/Users/reese/outputs/ledger-grammar-budget-20261104-01`. Test command from
`C:/Users/reese/gats-coder`:

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_grammar_budget.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-grammar-budget-20261104-01\fail-before.xml
```

Only scripted providers / offline preparation are permitted in this phase.
No model inference, private grading, historical-output mutation or Browser
controller changes. Broader gates follow the new focused regression checks.

The primary-source review supplied by the independent reviewer traces prompt
construction through [Ollama v0.34.2 prompt.go](https://github.com/ollama/ollama/blob/v0.34.2/server/prompt.go#L21)
and [routes.go](https://github.com/ollama/ollama/blob/v0.34.2/server/routes.go#L2517),
then output grammar handling in [llama_server.go](https://github.com/ollama/ollama/blob/v0.34.2/llm/llama_server.go#L1436).
The pinned runner version is b10969; its [grammar documentation](https://github.com/ggml-org/llama.cpp/blob/b10969/grammars/README.md#L120)
distinguishes output grammar from prompt text, with native tool definitions an
explicit exception because templates use those tools. This accounting policy is
specific to the Ollama adapter; it is not inferred for unknown providers.

`PreparedRequest.create` defaults to `conservative-wire-v1`. LocalOllama explicitly
passes `ollama-format-grammar-v1`. New fields are `accounting_policy`,
`prompt_input_bytes`, `prompt_segments`, `grammar_bytes` and `full_wire_bytes`.
The existing `wire_bytes` and `segments` retain their meaning: the serialized
messages/tools/format sections used by the old heuristic. `full_wire_bytes` counts
the complete default JSON serialization actually sent by the HTTP method,
including options and envelope. `grammar_bytes` counts the format-field envelope.
All estimates and learned ratios now use the declared prompt-input basis. Policy
is part of provider identity, so old full-wire calibration cannot transfer to the
new basis. Every request hash still seals the full payload; contract identity
still includes format. A format-only change changes both seals but does not add
prompt bytes under the explicit Ollama policy. Uncertainty remains nonzero and
provider prompt/output totals remain actual validated counters, never grammar
heuristics or inferred usage.

The separate grammar-resource guard preserves the previous cold-admission byte
ceiling by solving the same inequality for a grammar-only serialized envelope:
`ceil(bytes/2)+512 + max(1024,ceil(estimate*.05)) + output + reserve <= context`.
At context32768 this is41886bytes for normal output8192/reserve2048, or57490bytes
for recovery output2048/reserve0. It never borrows a small measured prompt ratio.
This is a bounded serialization/compilation-input heuristic, not a tokenizer,
compiler-cost measurement or guarantee against every pathological grammar. No
larger arbitrary schema cap was substituted. Unknown policies still count format
within their conservative prompt estimate.

The portable fixture `tests/fixtures/browser/first-json-menu-17.json` contains ONLY
the public saved28-tool declarations, public task prompt and provenance hashes.
No provider response, private database, target roster or grade is included.
It rebuilds from unchanged `SYSTEM`, not a previously expanded JSON system
message. Both the raw menu and real `Browser.bind_context_tools` empty-catalog
projection are checked. Raw relevant wire50229bytes splits into prompt32101 and
grammar18129 (one shared envelope delimiter); the actual bound menu is49939,
prompt31939, grammar18001. Bound uncalibrated prompt estimate16482 + uncertainty1024
+ output8192 + recovery2048 =27746, versus the unchanged context32768. The full
request hash before and after is identical, and these remain estimates.

Evidence under `C:/Users/reese/outputs/ledger-grammar-budget-20261104-01`:

- `fail-before.xml`: exit1, 8 failures/4 passes, no errors/skips, 2.32seconds.
  Both raw and actual bound full-menu cases fail ordinary admission before edits.
- `first-after.xml`: exit0, 12 passes, no errors/skips, 2.31seconds.
- `affected-first.xml`: exit0, 271 passes, no errors/skips, 20.59seconds.
- Four additional normal/recovery exact grammar-ceiling boundary cases were added
  to test the resource policy with a small measured prompt ratio. No runtime or
  previous test expectation was changed after the first passing gate.
- `affected-final.xml`: exit0, 275 passes, no errors/skips, 23.21seconds. Command:

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_grammar_budget.py tests/test_browser_provider_budget.py tests/test_browser_provider_recovery.py tests/test_browser_provider_seals.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py tests/test_browser_actor_transport_profiles.py tests/test_browser_pinned_source_contract.py tests/test_browser_source_controller.py tests/test_browser_actor_profiles.py tests/test_browser_chat_budget.py tests/test_browser_chat_provenance.py tests/test_browser_transport.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-grammar-budget-20261104-01\affected-final.xml
```

Runtime scope is `browser_budget.py` plus the policy import/argument in
LocalOllama `_prepared_payload`. Browser/BrowserAgent/SYSTEM/parser/main ASTs
match frozen12 exactly. No existing test assertions were edited. All model
responses in this verification are scripted; no actual task/model capability
claim follows from these checks. Independent review and root assembled gate
precede any new actual trial.

The subsequent root assembled gate passed614 checks, with zero failures, errors
or skips, in146.29seconds. Evidence is
`C:/Users/reese/outputs/ledger-json-grammar-budget-20261104-01/browser-final.xml`
(SHA256 `7bef8e2c0a364cacc966a7a2b939e9aa8b5973fe76d1803da1e5a6659562dd9e`).
Before/after receipts seal114 runtime files and22 test inputs:21 test modules plus
the public fixture. Frozen runtime13 differs from12 only in browser.py and
browser_budget.py; its manifest SHA256 is
`6d88ce6dda4a4471697e2ed18baa25cc6f77515c158d6ad1479bdd07d22b9b5d`.

Actual SMALL18 admitted the full28-tool JSON menu at the ordinary8192-token output
cap. The actor selected the legacy answer-string branch and repeated planning
prose until that cap, with7120 prompt tokens and context headroom. It dispatched
zero tools and failed0/12. Thus the accounting fix worked for first-menu admission;
it does not establish successful browser operation or source selection. Details
and independent audit evidence belong to [the trial report](browser-readback-trials-20261104.md).
