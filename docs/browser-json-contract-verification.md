# JSON tool-decision contract verification

This change concerns transport validation in the actual Ledger LocalOllama client.
The model still selects every action, argument, and final answer. No task plan,
expected browser value, retry, success callback, or additional user instruction is
introduced. This does not establish browser task success or memory extraction
accuracy.

Failure evidence: the first tiny transport diagnostic's preserved JSON arm ended
with `{"browser_snapshot":{}}` instead of its declared envelope. The pre-change
adapter rejected that form, but its broad `anyOf` accepted both `tool` and `answer`
simultaneously and declared every tool's arguments as an unrestricted object.
Its semantic decoder accepted unknown keys/names and arguments without validating
the selected tool's schema. These are independent protocol-integrity gaps even
when a particular browser backend later rejects an action.

Sources: `ledger/browser.py:LocalOllama._json_chat`, `function_tool`, `DATA_TOOLS`,
and `experiments/browser_lab/prompt_only.py:tool_contract` (13 static primitive
browser/memory tools). Tests use those actual schemas and synthetic values;
there are no model, browser, network, or grading calls.

Run from `C:\Users\reese\gats-coder`:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_json_contract.py --tb=short
```

| Requirement / risk | Source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- | --- |
| Tool and final-answer envelopes are mutually exclusive | Existing broad anyOf and first diagnostic's invalid envelope | Envelope/schema and dispatch-boundary tests | One branch per declared tool plus one final answer; mixed/unknown outer fields rejected before dispatch | Passed |
| Raw JSON must have one unambiguous interpretation | Duplicate JSON keys otherwise overwrite prior values; Python accepts nonstandard NaN/Infinity | Raw-provider response tests | Duplicate keys at any depth and nonfinite constants rejected before semantic decode or dispatch | Passed |
| Each action retains its exact declared argument contract | Actual 13 strict tools and DATA_TOOLS | Schema preservation test | Required fields, types, enums, bounds, array items and additionalProperties preserved without mutating tools | Passed |
| Runtime decoding enforces required/unknown arguments | Existing decoder accepts unrestricted dictionaries | Invalid-argument matrix | Missing/extra fields fail in semantic decoder and BrowserAgent dispatch count stays zero | Passed |
| Exact scope identifiers retain their JSON types | Memory citation/candidate schemas | Integer/boolean/minimum tests | String/bool/nonpositive IDs fail; bool/string history mismatch fails | Passed |
| Valid arguments and values remain model-authored | One-prompt requirement; Unicode memory contract | Valid strict-tool examples and lossless transport test | All 13 valid actions accepted unchanged; Unicode/newlines remain exact | Passed |
| Dataset arrays enforce declared item types | Actual DATA_TOOLS contracts | Dataset positive/negative cases | Valid arrays pass, non-string entries or wrong containers fail | Passed |
| Empty tool list and duplicate tool declarations are unambiguous | Tool registry identity invariant | Empty/duplicate/empty-name tests | Empty registry permits only final answer; duplicate/empty tool names rejected | Passed |
| Embedding a tool schema cannot change local reference meaning | JSON reference resolution against document root; requested compatibility check | Local-definitions/literal-property/reference tests | Local references resolve within the original tool schema; a property named $ref remains ordinary data; unsupported validation or recursive/external refs fail explicitly | Passed |
| Existing role/thinking continuity is preserved | Previous transport regression and one-prompt contract | Actual LocalOllama + BrowserAgent stub integration | Valid call then genuine final, one user prompt, unchanged tool roles/thinking, no extra inference on rejected output | Passed |
| A strict attempt uses an explicit recorded transport profile | User one-prompt/no-intervention criterion; native client can fall back to JSON | Normal CLI plus prompt_only profile/manifest/fallback tests | Native default retained; --json-tools selects JSON before preflight; actual request modes recorded; unexpected fallback cannot clean-pass | Passed |

The semantic validator is checked against the schema features actually used by
these tools. This is not a claim of complete JSON Schema specification support.
Regex `pattern` is explicitly unsupported: Python and ECMA-262 character classes
can disagree, so using Python's regex engine could weaken a declared contract.
The installed Playwright MCP's 32 actual browser/data tools compiled into 33
branches; the existing real-browser integration also checks that live registry.
Pre-change result: **36 failed, 1 passed in 0.46s**, exit 1. Fifteen integration
failures reproduced actual acceptance of invalid decisions: thirteen could
dispatch and two invalid answer envelopes were accepted as final; the other failures reflect the missing schema/decoder helper APIs.
The already-rejected `{"browser_snapshot":{}}` envelope remained the one pass.
Final implementation checks passed as recorded below.

Five additional configuration checks were added after the initial baseline at
the implementation owner's request: local reference scope/reuse, literal `$ref`
property names, and explicit rejection of external/recursive references or an
unsupported validation keyword. These are not counted in the 37-case baseline.

The strict runner transport profile was implemented separately. Its eight
profile checks failed before implementation, then **8 passed, 22 deselected in
0.36s** (exit 0) with:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_lab_prompt_only.py -k 'transport or selected_local_model' --tb=short
```

`--json-tools` selects JSON before preflight. Native remains the default.
Each attempt records its declared transport, actual request modes, final
effective mode, and whether a switch occurred. The native client's existing
parser fallback is retained, but such an unexpected switch cannot receive a
clean pass. Application grading stays unchanged and only happens after the run.


Final combined command:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_json_contract.py tests/test_browser_lab_prompt_only.py --tb=short
```

**80 passed in 3.44s**, exit 0, no skips: 50 JSON contract/CLI checks plus
30 strict-runner checks. The latter include the existing real Chromium control
reference/native-validity test. No model inference was used. The raw JSON and
normal CLI checks were added after the original baseline; their requirements
come from unambiguous parsing and preserving the declared transport profile.

Verified scope: exact disjoint envelopes, declared parameter schemas and their
supported validation subset, lossless model-authored values/state, and explicit
transport accounting. A model's correct choice of task values or actions is not
established by these software checks. Live trials remain bounded, frozen, and
free of per-step corrections or grading feedback.

## Frozen live results, 2026-11-03

The final contract includes 52 JSON checks (including finite exponent/large
integer boundaries and explicit regex rejection), and the live MCP registry
check. The scoped command in HANDOFF passed **635 tests in 59.19s** before the
following trials. The original graders and fixtures were unchanged.

| Output under C:\Users\reese\outputs | Profile | Actual outcome |
| --- | --- | --- |
| ledger-browser-memory-json-20261103-05 | Installed 8B, JSON, typed fields, seed20261103 | PASS: two exact model commits, historical recall/structured answer, two genuine finals |
| ledger-browser-memory-json-20261103-06 | Same profile, holdout seed20261104 | FAIL: address separator period, unrequested east-contact write; correct answer re-extracted from archived source, zero recalled facts |
| ledger-browser-memory-json-20261103-07 | Same profile, holdout seed20261105 | FAIL: extra address period stored and repeated in retrieval |
| ledger-browser-lab-json8b-20261103-11 | Installed 8B, JSON, original intake | FAIL: login/chat only, zero records, two replies including invented ID; genuine false final |
| ledger-browser-lab-json9b-20261103-12 | Installed 9B, JSON, original intake | FAIL: entered credentials, final says it is clicking Sign in; no actual click/login/records/messages |

All artifacts have independent audits. Requests stayed on the declared local
model/JSON profile; no schema violations, fallback, live coaching or grader
feedback occurred. The validator never executed thinking or JSON embedded in
an answer. This verifies transport integrity, not correct task decisions.
Memory is **1/3** in this profile; the first success is not general accuracy.

After these completed trials, four static JSON API clarification lines were
added: only a tool object executes an action; answer immediately ends the entire
request and must not announce future work. No history/schema/tools/fixture or
grader changed. The new full gate first found an intermittent pre-existing
browser evidence-test failure (second identical chat not observed):634 passed,
1 failed in66.88s. The unchanged test passed alone in3.89s; unchanged full rerun
passed **635 in58.69s**. Keep that intermittent failure visible as an open issue.

`ledger-browser-lab-json9b-terminal-20261103-13` then failed in8.72s: three tools,
four decisions, zero records/messages. Its genuine final answer was a string
containing `{"tool":"browser_click","arguments":{"target":"p3"}}`; it did not
execute the click. The clarification did not solve this boundary. A proposed
postmortem then compared only assistant-history encoding; it performed no browser
actions and cannot turn the failed intake into a pass. All three paired seeds
chose terminal progress answers with baseline history, while JSON-encoded
historical actions produced the correct browser_click p3 in all three. This
narrow finding justifies a wire-history fix next; no production change or fresh
task test has yet followed. See `docs/browser-json-history-diagnostic.md`.
