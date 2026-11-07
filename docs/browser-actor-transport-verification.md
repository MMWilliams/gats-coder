# Normal browser actor transport opt-in

Source: current handoff and SMALL16's saved native stale-source selection failure.
The next experiment uses the existing JSON action protocol through normal
BrowserChat. Default native behavior, router, thinking/sampling, context limits,
task prompt, callback and grader must not change. JSON schema overhead remains
subject to the existing provider admission and model-authored recovery contract.

| Requirement / risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Native remains default; explicit actor JSON uses existing provider path | Parent API contract | New tests/test_browser_actor_transport_profiles.py real loopback HTTP | Omitted/False use native tools; True uses JSON format; actor opts/thinking unchanged | 6 parameter cases pass |
| Strict bool before side effects | Parent API contract | Invalid values and lazy CLI/controller cases | None/numbers/strings/containers reject before root resolution/factory/files; no eager model/browser | 8 invalid + 2 lazy cases pass |
| Router unchanged, factories compatible | Existing production role split | Actual route payload and strict factory signatures | Router same schema/system/options512; factories receive only existing thinking keyword | 6 wire cases pass |
| Normal bare-chat config opt-in preserves old call shape | Existing CLI _browser_session callers | Constructor capture for omitted/False/True config | Omitted config has no new keyword; explicitly present field forwarded without coercion | 3 call-shape cases pass |
| Dynamic JSON tool declarations and raw history retained | Existing JSON contract | Two model-selected controls through actual HTTP/controller/Agent | Current enum changes; exact raw JSON replays without native tool-call duplication; dispatch arguments exact | Both JSON thinking profiles pass |
| First JSON payload can require planning recovery | Reviewer provider-overhead preflight | Actual LocalOllama/BrowserAgent/SQLite bootstrap integration | No automatic checkpoint/IDs; registered model planning receipt resets epoch; actual usage determines further admission | Both measured-usage boundary cases pass |

Matrix established before runtime edits. Evidence only in NEW
C:/Users/reese/outputs/ledger-actor-json-profile-20261104-01. Use
C:/Users/reese/miniconda3/python.exe -B -m pytest -q --tb=short -W error from
C:/Users/reese/gats-coder. No actual inference; scripted HTTP is plumbing evidence,
not model acceptance. Probe owner implements separate actor_json_tools plumbing.

Normal configuration: `.ledger/config.json` can explicitly select
`{"browser":{"actor_json_tools":true}}`. Omitted or false retains native actor
transport. This is a transport selection only; router payloads, actor thinking,
sampling, output/context budgets and normal task routing remain unchanged.
Both true and false are forwarded when explicitly present in config; an omitted
field keeps the exact legacy constructor call shape. No coercion of numbers,
strings, null or containers is allowed. The actor model factory still receives
only its existing `thinking` keyword; transport is assigned before preflight.

Evidence, 2026-11-04:

- Before runtime edits: `normal-fail-before.xml`, exit 1, 21 collected, 18 failed
  and 3 passed, no errors/skips. Failures identify the absent constructor option,
  missing config forwarding or missing stored profile; default wire cases pass.
- First after implementation: `normal-first-after.xml`, exit 0, 21 passed in
  3.98 seconds, no errors/skips. No test corrections were needed.
- Affected gate: `normal-affected.xml`, exit 0, 241 passed in 34.50 seconds,
  no failures/errors/skips. Exact command:

```powershell
& C:\Users\reese\miniconda3\python.exe -B -m pytest -q tests/test_browser_actor_transport_profiles.py tests/test_browser_actor_profiles.py tests/test_browser_chat.py tests/test_browser_chat_budget.py tests/test_browser_chat_provenance.py tests/test_browser_json_contract.py tests/test_browser_json_replay.py tests/test_browser_provider_budget.py tests/test_browser_provider_recovery.py tests/test_browser_pinned_source_contract.py tests/test_cli.py --tb=short -W error --junitxml=C:\Users\reese\outputs\ledger-actor-json-profile-20261104-01\normal-affected.xml
```

The bootstrap check deliberately uses a large declaration and actual provider
admission logic, then a scripted provider response with measured usage. Before
any observations, the model authors a planning checkpoint without source/record
arguments. Its registered exact receipt retires history and starts a new epoch.
A low measured ratio allows a subsequent ordinary request; a high measured ratio
ends incomplete without unsafe dispatch. No source IDs, checkpoint arguments or
task facts are supplied by the host. These checks establish transport plumbing
and governance compatibility; they do not establish real model task performance.

Runtime scope: only BrowserChat constructor/start and CLI `_browser_session`.
No `browser.py`, provider, prompt, sampler, task, callback or grader changes.
