# Native Ledger memory protocol verification

The isolated probe03 uses a reconstructed system/user context on each request.
This new probe tests the same memory fixture through the actual
`BrowserAgent.ask` and `LocalOllama.chat` conversation loop, including the
installed model template's thinking replay compatibility. It does not replace
or edit the previous probe, fixture, or grader. No model call is authorized
until the root agent schedules the frozen run.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Real Ledger loop with model-owned history | User requests prompt only; transport diagnostic | `python -m pytest tests/test_browser_memory_native.py -q --tb=short` | Real BrowserAgent and LocalOllama.chat run against scripted HTTP responses; assistant thinking and tool IDs persist; only one user request per phase | Passed |
| Original acceptance remains independent | Root instruction; existing probe contract | Same command | Imported fixture, prepare_store and grade_probe functions retain identity and established source hashes; original grader is called once after both phases | Passed |
| No memory answers in fresh context | User's persistence/retrieval accuracy request | Same command with real SQLite reopen | Phase2 starts with no old values, source IDs, incoming text or phase1 transcript; explicit history recall is required | Passed |
| Tools never force completion | User's autonomous-control constraint | Same command | All tools remain static; answer only records fields; early final, tool limit, model token limit and missing final fail acceptance | Passed |
| Limits are real and recorded | Original 12-decision/90-second probe limits | Same command | At most 12 model decisions and 12 tool dispatches per phase; deadlines block late actions; no automatic budget extension | Passed, including nonfinite budget rejection and late-response suppression |
| Literal persistence remains exact | Existing MemoryStore contract | Same command | Explicit proposals/commits survive reopen with scoped citations; no backend normalization or expected values enter tool results | Passed |
| Actual model extraction improves | User acceptance | `python -m experiments.browser_memory_native --output NEW_DIRECTORY` after freeze | Original exact grader plus both model-final checks and native transport checks pass | Pending; root schedules GPU |

The new probe declares actual native defaults of 32768 context / 8192 generated
tokens, rather than the prior direct probe's 16384 / 4096. This is a protocol
integration test, not a controlled claim that transport alone changed results.
SQLite is reopened inside the same Python process, not an OS-process restart.

The store tool set is statically remember/commit_memory/cancel_memory; retrieval
is recall/read_source/answer. Customer-memory schemas are imported directly from
the actual Ledger primitive adapter, including contact_handle descriptions.
No browser, notebook, grader, or code tool is exposed. The answer tool records
structured data and leaves the actual BrowserAgent running. A real natural
store final creates a transparent history entry with `decision={action: done}`
and `origin=model_final` for compatibility with the unchanged original grader.
Both real model finals and native transport without JSON fallback are additional
acceptance checks. Early completion or a tool/resource limit cannot produce a
synthetic model-final pass.

Final CPU command from `C:\Users\reese\gats-coder`:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest tests/test_browser_memory_native.py tests/test_browser_memory_recall.py tests/test_browser_transport.py tests/test_browser_memory_review.py tests/test_browser_task_notes.py -q --tb=short
```

**97 passed in 7.13s, exit 0**, including 22 native-harness checks. All inference
responses were scripted at the HTTP boundary, and manifests label the injected
transport. BrowserAgent, LocalOllama.chat, thinking replay, native tool/message
processing, and SQLite persistence ran unchanged. No GPU/model call was made.
The old probe and shared runtime files were not edited for this harness.

An independent read-only review found no default-path oracle leakage, scope
escape, software completion callback, or grader feedback. Its nonfinite-time
finding was fixed and regression-tested before source freeze. Two limits remain
explicit: HTTP error logs retain the generic exception without consuming the
body needed by the original parser fallback; semantic grading covers structured
answer data, while the final-prose check establishes genuine termination, not
independent semantic grading of every closing sentence.

Actual scheduled command, using a new output directory:

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_memory_native --output 'C:\Users\reese\outputs\ledger-browser-memory-native-20261103-01'
```

Actual model acceptance remains pending. Prior failed probes are preserved and
must not be replaced with these scripted component results.

## Optional caller-declared field kinds

Native probe01 ended naturally in both phases and used exact source-backed
memory, but failed the unchanged exact grader: the address was correct, while
the model classified the delivery preference as a field fragment and removed
its own sentence period. The next, explicitly separate trial can declare field
kinds in the caller's initial request. This changes a stated format requirement,
not the fixture, source values, punctuation acceptance, or grader. Default None
must preserve the previous untyped request. No general extraction fix is claimed.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Types are caller intent known before inference | Root instruction after native01 | `python -m pytest tests/test_browser_memory_native.py -q --tb=short` | Optional mapping appears in initial prompt and manifest before first chat; only known requested keys and supported kinds accepted | Passed |
| Fresh retrieval context contains types, not answers | Existing isolation contract | Same command | Phase2 has declared keys/kinds but no old source IDs, values or transcript | Passed |
| Commit kind conforms without automatic value changes | Static format constraint requested by caller | Same command | Contradictory kind is rejected without facts; matching kind preserves exact caller-model value even if punctuation is semantically wrong | Passed |
| Untyped behavior and independent grading remain intact | Root instruction; preserved native01 | Same command | Default None leaves prior prompt content unchanged; fixture/setup/grader identity and hashes still match | Passed |
| Typed and untyped trials remain distinguishable | Verification integrity | CLI/input tests and manifest checks | CLI JSON/file input is validated; manifest records typed request status and exact type map | Passed |
| Actual typed-request acceptance | User accuracy goal with clarified format | New frozen native probe02 after root GPU schedule | Original exact grader plus natural finals/native transport checks pass; no inference feedback | Pending |

The new API is `run_probe(..., requested_value_kinds=None)`. A supplied mapping
is validated before any service call or output creation, copied into the initial
task data and manifest, and labeled `request_mode=typed_fields`. Default None
is labeled `untyped_fields` and leaves the previous initial prompt text intact.
`NativePhase` accepts the same optional argument. Its commit constraint compares
only the model's declared value_kind against the caller's type for that
candidate's key; it does not select a source span, add/remove punctuation, or
change the value. All tools remain static and model-selected.

CLI callers can use `--field-kinds '{"Delivery address":"field_fragment",
"Delivery preference":"sentence_text"}'` or `--field-kinds-file PATH`, where
PATH contains that UTF-8 JSON object. These options are mutually exclusive.
The file may have a UTF-8 BOM. The map contains field names and types only.

The final command above, rerun after this addition, passed **110 checks in
7.49s, exit 0**, including 35 native-harness checks. These include validation
before service access, caller-map isolation, typed fresh-context checks, static
schema preservation, and a deliberately wrong literal sentence value accepted
unchanged under the correct type. That last check prevents a hidden punctuation
repair from masquerading as model extraction. All model responses were scripted;
actual typed-request acceptance remains pending.

Native01's independent audit is saved at
`C:\Users\reese\outputs\ledger-browser-memory-native-20261103-01\independent-audit.json`.
It verifies all six tool dispatches were model-authored, each phase used one
initial user prompt, effective thinking replay persisted, both natural finals
were real, and fresh retrieval contained no earlier answers. Exact bytes and
citations were preserved. The runtime reports seven source hashes unchanged
during its run; prompt_only.py changed afterward for subsequent browser work,
so the audit explicitly does not claim all current files match that old run.
The original untyped attempt remains a failed exact-memory acceptance result.

## Optional non-thinking profile

The next controlled profile keeps the model weights, fixture, caller field
types, tools, and grader unchanged while allowing `thinking=False`. Default
None continues to let LocalOllama select thinking from model capabilities.
This is a separately reported inference profile, not a retry disguised as the
previous run. The core non-thinking options are temperature 0.7/top_p 0.8,
32768 context and 8192 generated tokens; effective options belong in manifest.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Explicit profile reaches actual transport | Root-controlled profile request | `python -m pytest tests/test_browser_memory_native.py -q --tb=short` | Optional false flag appears in manifest and every actual LocalOllama.chat payload; core non-thinking options preserved | Passed |
| Invalid configuration cannot begin inference | Local configuration integrity | Same command | Non-boolean, non-None override rejected before service access or output creation | Passed |
| CLI opt-in preserves default behavior | Root instruction | Same command | --no-thinking forwards false; omitted option remains None; existing auto-profile tests continue to pass | Passed |
| Actual extraction under new profile | User accuracy acceptance | New frozen native probe03, root schedules GPU | Original exact grader and model-final/native-transport checks pass | Pending |

Native typed probe02 also failed exact acceptance. The model respected the
declared kinds but stored the address's prose-closing period and included
`My delivery preference is:` in the preference value. Both values were already
present in its proposals and were committed unchanged. All seven hashes matched
the frozen manifest at the independent audit; original fixture/setup/grader
remained unchanged. Initial typed requirements, exact persistence/retrieval,
scoped citations, one user prompt per phase, effective thinking replay, and both
genuine model finals passed. This demonstrates that type labels alone did not
establish correct semantic boundaries. The independent audit is preserved at
`C:\Users\reese\outputs\ledger-browser-memory-native-20261103-02\independent-audit.json`.

Profile API: `run_probe(..., thinking=None)` and `NativeModel(..., thinking=None)`
forward to the actual LocalOllama constructor. `--no-thinking` supplies False.
`thinking_override` and effective `think`/options are recorded in the manifest.
Three new CPU checks exercise False through real LocalOllama.chat payloads,
invalid types before any service access, and CLI default/opt-in behavior.

After the corresponding core LocalOllama change, the final combined CPU command
above passed **121 tests in 7.69s, exit 0**, including 38 native-harness tests.
No model/GPU call was made by these checks. The future native03 command keeps
the same `--field-kinds-file` as typed02 and adds `--no-thinking`; it must be
reported as a distinct inference profile. Actual non-thinking model accuracy
remains pending.

## Optional local model selection

The caller can select a different installed small local model for a separately
reported trial. The default remains the original MODEL constant. This changes
no field-kind defaults, source values, fixture, grader, or autonomy checks.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Selected model fixed before preflight/inference | Root request for an installed eligible alternative | `python -m pytest tests/test_browser_memory_native.py -q --tb=short` | Both /api/show and every /api/chat request use the selected model; manifest records the effective name before inference | Passed |
| Invalid names do not access the service | Configuration integrity | Same command | Empty/non-string names fail before output or service access | Passed |
| Local GGUF/tool capability checks remain mandatory | Existing LocalOllama contract | Same command | Original preflight rejects non-GGUF, remote and no-tools responses; no inference follows rejection | Passed |
| CLI preserves original default | Root instruction | Same command | --model forwards explicit name; omission uses original MODEL | Passed |
| Actual alternative-model memory accuracy | User small local model goal | Root-scheduled frozen probe with selected model | Original exact grader and real model-final/native checks pass | Pending |

The new optional parameter is `model_name=MODEL` on NativeModel and run_probe;
`--model` is its CLI equivalent. Effective name is fixed in both phase models
before preflight, then copied to manifest/report. The original preflight runs
unchanged. Four new CPU checks cover forwarding, invalid names, mandatory
preflight rejection, and CLI defaults. The combined CPU command above passed
**125 checks in 7.99s, exit 0**, including 42 native checks. No GPU call was made.
The alternative model's actual extraction ability is not established by these
scripted plumbing checks.

The completed non-thinking native03 trial remained a formal failure: the address
was exact but the preference lacked its sentence period. Both proposals already
contained their final values, and all persistence/retrieval bytes and citations
matched. All six actual HTTP requests used think=false and the declared native
options; responses contained no nonempty thinking. Both natural finals were
real, all seven frozen hashes matched at audit, and fixture/grader remained
unchanged. The audit is at
`C:\Users\reese\outputs\ledger-browser-memory-native-20261103-03\independent-audit.json`.
This outcome is preserved independently of any subsequent model-selection trial.

## Explicit JSON tool transport

The caller may choose a separate `transport='json'` profile using the actual
LocalOllama JSON encoding and BrowserAgent loop. Native remains the default.
Neither encoding may silently substitute an automatic completion or changed
grading. The original native unexpected-fallback regression remains mandatory.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Declared transport is fixed before preflight/inference | Root instruction for a controlled explicit JSON trial | `python -m pytest tests/test_browser_memory_native.py -q --tb=short` | JSON flag is set before preflight; every phase request uses declared encoding; manifest/report distinguish the profile | Passed |
| Unexpected native fallback remains failed acceptance | Existing native protocol protection | Same command, existing fallback test unchanged | Unexpected switch may be logged but cannot pass the native profile | Passed |
| Intentional JSON still needs model-owned completion | User strict one-prompt requirement | Same command | Actual LocalOllama JSON loop commits and retrieves through model calls; answer tool alone, limits or missing final cannot pass | Passed |
| Invalid profiles cannot reach service/output | Configuration integrity | Same command | Only native/json accepted; CLI --json-tools opts into JSON while omission remains native | Passed |
| Original oracle and source boundaries unchanged | Existing acceptance invariant | Same command | Fixture/setup/grader hashes and scoped source/commit checks remain intact | Passed |
| Actual explicit JSON capability | User goal | Fresh root-scheduled 8B JSON probe after core freeze | Original exact grader, both true model finals and declared-transport checks pass | Pending |

`NativeModel(..., transport='native')` and `run_probe(..., transport='native')`
accept only native/json. `--json-tools` selects the latter. Each model sets its
encoding before preflight; both fresh phases receive the same profile. Manifest
and report use `transport_profile` and distinct native/json mode names. Phase
results expose declared/effective transport and unexpected_transport_switch.
`json_fallback` means an unexpected native-to-JSON switch, not an intentional
JSON request. A native fallback remains failed acceptance even if its values
and real finals otherwise pass the original grader.

The legacy `native_model_final` result key is retained for compatibility and
means an actual BrowserAgent model completion under the declared encoding.
For JSON, LocalOllama converts the model's explicit answer object to its normal
assistant message; no callback or software-generated success ends the loop.
The original structured-memory answer tool still merely records values, and a
separate model completion is required.

Five new scripted HTTP checks cover explicit JSON success through the actual
core decoder, preflight configuration, a correct answer without final, invalid
profiles, and CLI defaults. The existing unexpected-fallback failure test was
retained unchanged. The combined CPU command above passed **130 checks in
8.21s, exit 0**, including 47 harness checks. No model/GPU call was made. Final
core JSON-schema integration checks and the actual frozen JSON capability probe
are scheduled by the root agent; this component result alone is not model
acceptance.

## Installed8B alternative, native04

The final model-selection trial used the already-installed local
huihui_ai/qwen3-abliterated:8b, auto thinking/.6/.95 and the same declared field
kinds. Both initial prompts/profile were fixed before inference; no download,
runtime intervention, fallback or grader feedback occurred.

Formal acceptance **failed**. Store returned a thinking-only response with empty
content and no actual tool calls; BrowserAgent correctly rejected it. There
were zero model proposals, commits or stored facts. Do not execute commands
mentioned only in reasoning or reinterpret that output as a successful action.

Retrieval corrected its own missing-query error, then read the scoped historical
source and answered both values exactly with a genuine final. Those values came
from automatically archived incoming text, not model-written facts. Correct
source retrieval is narrower than successful store-and-recall acceptance.

All six HTTP requests used the selected8B profile; all four retrieval dispatches
matched model calls, scopes/citations/bytes were exact, all seven frozen hashes
matched, and the original fixture/grader remained unchanged. Independent audit:
`C:\Users\reese\outputs\ledger-browser-memory-native-20261103-04\independent-audit.json`.

Across native01–04, all formal memory acceptance checks remain failed. The
infrastructure preserves exact submitted data, but model extraction or action
generation still fails. No semantic-normalization workaround is counted as a pass.

## Explicit JSON actual results and holdouts

The fixed JSON profile with the installed8B model completed three unassisted
typed-field probes. Outputs under `C:\Users\reese\outputs`:

| Output | Seed | Result |
| --- | --- | --- |
| ledger-browser-memory-json-20261103-05 | 20261103 | PASS: two exact facts, recall/structured answer, both actual model finals |
| ledger-browser-memory-json-20261103-06 | 20261104 | FAIL: address includes separator period, extra east-contact write; recall returns source only, zero facts |
| ledger-browser-memory-json-20261103-07 | 20261105 | FAIL: wrong address period is stored and retrieved unchanged |

Both holdout seeds were declared before their execution. No retries or adjusted
expected values were used. Independent audits in each output verify model call
authorship, local8B/JSON/think:true profile, byte-exact persistence/provenance,
fresh retrieval conversations, original grader/fixture, two genuine finals and
one final grading call. Seven frozen hashes matched at runtime. A later four-line
browser JSON protocol edit is explicitly documented; removing those lines in
memory reconstructs the earlier frozen source hash.

05 used eight HTTP calls/six tool calls and committed fact IDs3/4 itself. Its
rendered final prose retains preference punctuation outside the bold markers;
the structured answer remains exact.06 used eleven calls/nine tools, made four
proposals/three commits, and falsely claimed an uncommitted east preference was
stored. Its correct structured answer was source re-extraction, not accurate
stored-fact recall; its final prose also omitted preference punctuation.07 used
eight calls/six tools; both its structured answer and prose repeat the wrong
stored address. There were zero tool errors or transport switches in all three.

This is **one pass and two failures**, not verified general memory accuracy.
The JSON contract fixes malformed action acceptance but does not determine
semantic field boundaries or which contacts the user requested.
