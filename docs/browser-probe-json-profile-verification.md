# Directory probe actor JSON opt-in verification

Scope: only the collector's explicit actor transport selection and truthful
requested/resolved transport evidence. BrowserChat/CLI implementation belongs to
the controller owner. Public task text, seed, budgets, site, sampler, private
grading, native scripted fixtures and every existing assertion stay unchanged.
No live model, MCP browser, Docker or actual trial belongs to these checks.

API agreed before implementation: `run_probe(..., actor_json_tools=False)` accepts
only bool. Invalid values fail before creating output or starting a lab. Forward
`actor_json_tools=True` to the production controller only when selected, preserving
legacy default/False call shapes. The router uses its existing separate factory.
The internal collector CLI adds `--actor-json-tools`; omission changes no kwargs.

| Requirement/risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Strict opt-in before side effects | Root task; BrowserChat strictbool API | New invalid-value cases in test_browser_directory_greetings_probe.py | None, numbers, strings and containers reject without output/serve/model calls | Pass; focused-final.xml |
| Preserve default/native call shapes | Existing collector CLI and fixture contracts | New default/False forwarding + four CLI combinations; all old collector tests | New False kw omitted; only explicit True forwarded; old assertions untouched | Pass; focused and affected-final.xml |
| Actual JSON actor path, unchanged router | Root task; LocalOllama JSON transport | New loopback scripted HTTP integration through real LocalOllama preparation/decoding, BrowserChat/Agent, collector and isolated lab SQLite | Router same schema/512 cap; JSON actor format/protocol and exact raw arguments dispatch; native remains native | Pass; scripted loopback integration |
| Honest requested/initial/final metadata | Native fallback can switch to JSON | Same integration with native parser HTTP500 fallback | Actor request mode and first observed flag separate from final actual mode; router never mislabeled by format/thinking | Pass; all three transport paths |
| Same task/limits/grading and no success inference | Existing full12 private acceptance | New false-completion integration | Original prompt/seed160tools/600seconds/120000chars; no outreach still fails; exactly one grade after actor/browser stop | Pass; all four unsent fixtures fail grading |
| Preserve raw model/provider evidence | Existing LoggedModel boundary | Inspect new integration JSONL/raw HTTP records | Raw JSON replies remain recorded, exact decoded args match one UI call, no transcript hints or rewritten requests | Pass; raw/decoded reconciliation |
| Compatibility | Existing collector/profile/transport suites | pytest files listed below with warnings as errors | Nonzero relevant cases, zero failures/errors/skips | Pass;253 affected checks |

Run from C:/Users/reese/gats-coder with
`C:/Users/reese/miniconda3/python.exe -B -m pytest -q` and `--tb=short -W error`.
New fail-first/final XML belongs under fresh
`C:/Users/reese/outputs/ledger-actor-json-probe-20261104-01`.
Focused selection: `tests/test_browser_directory_greetings_probe.py -k probe_actor_json`.
Applicable compatibility: the full collector file plus
`tests/test_browser_actor_profiles.py`, `tests/test_browser_transport.py`,
`tests/test_browser_json_contract.py`, `tests/test_browser_json_replay.py`,
`tests/test_browser_provider_budget.py`, and `tests/test_browser_provider_recovery.py`.
Root owns the later assembled final gate and actual SMALL17 acceptance.

The loopback provider and UI double are scripted engineering evidence, not an
autonomy score. Schema-constrained generation improving real stale-ID selection
remains an untested hypothesis until a new frozen, unassisted full task runs.

## Evidence captured

- `fail-before.xml`:12 failures,2 passes,84 deselected,3.52seconds,exit1.
  This was before changing the probe: the option/strict validation/CLI/metadata
  were absent. The two existing CLI call shapes already passed.
- First implementation gate retained as `focused-first.xml`:12 passes,2 failures.
  JSON opt-in awaited the controller API. A new scripted fixture also mistakenly
  authored `{final:...}`; the established provider protocol requires `{answer:...}`.
- `focused-protocol-corrected.xml` retains the next12-pass/2-failure run: the
  missing controller keyword remained, and the new fixture incorrectly expected
  a root object schema. Existing `json_tool_schema` defines disjoint `oneOf`
  tool/answer envelopes. The fixture was corrected to assert those exact public
  branches. No production parser or old test assertion changed.
- `focused-final.xml`:14 passes,84 deselected,2.99seconds,exit0, warnings as errors,
  after the controller owner's API landed. Real loopback HTTP exercised native,
  explicit JSON, and native parser500 fallback to JSON. Recorded raw JSON and
  decoded arguments match one UI call; all four unsent full12-person fixtures
  fail the unchanged private grade once after actor/browser stop.
- Independently reconstructed the old collector test-file prefix, including its
  original trailing newline. SHA256 remains
  `3a17e177b4cde87d25bb1eb5827f98837c86952c2611d18e67bb159ebe95c352`,
  identical to the frozen11 gate's original84-test file. New tests are append-only.

Fields: manifest/result `actor_json_tools` is the requested bool and
`initial_transport` declares the requested actor mode. Each explicit model role
records `requested_json_tools` (actor bool; router null),
`initial_json_transport` (the model's actual flag at its first preflight/API
request, null if never requested), and existing `final_json_transport` (actual
final flag). Thus native requested/initial False with fallback final True remains
visible. The router's own JSON route schema does not mean JSON tool transport.
No extra provider call is added to capture these fields.

`affected-final.xml`: **253 passed**,0 failures/errors/skips,132.88seconds,
exit0, warnings as errors. This includes all98 collector checks (84 original,
14 new), existing actor-profile, native/JSON transport/replay, provider-budget
and provider-recovery checks. `affected-before.json` and `affected-after.json`
confirm the probe/tests/controller/CLI/LocalOllama/budget source bytes stayed
identical throughout this gate. XML SHA and executed counts are retained there.

Exact command:

```powershell
C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_directory_greetings_probe.py tests/test_browser_actor_profiles.py tests/test_browser_transport.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py tests/test_browser_provider_budget.py tests/test_browser_provider_recovery.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-actor-json-probe-20261104-01/affected-final.xml
```

Conclusion: probe opt-in plumbing, raw evidence and selected compatibility are
verified on these source bytes. Full native and scripted-JSON false-completion
criteria are preserved. The later root assembled gate/actual SMALL17 remain
separate; no autonomous success is claimed by these scripted checks. Subsequent
actual SMALL17/18 results are recorded in
[the trial report](browser-readback-trials-20261104.md); both failed0/12 before
any tool action and did not exercise stale-source selection.
