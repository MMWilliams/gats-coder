# Browser actor profile verification

Scope: opt in to the current Ledger non-thinking generation profile through
normal `BrowserChat`, without rewriting the task, router decision, tool policy,
memory behavior, or private grader. No model inference belongs to these checks.
The full 12-person SMALL task remains the subsequent actual acceptance test.

## API agreed before implementation

`BrowserChat(..., actor_thinking=None, router_model_factory=None)` preserves the
capability-selected actor default. The actor override is strictly `None`, `False`,
or `True`. The router remains explicitly non-thinking. Its optional separate
factory defaults to the existing model factory, preserving old callers while
allowing collectors to record the creation role without guessing from the flag.
Normal CLI configuration forwards `browser.actor_thinking`. For example,
`{"browser":{"actor_thinking":false}}` selects the non-thinking actor; omit the
setting or use JSON null for the unchanged capability-selected default. Router
behavior stays fixed. The collector uses `--no-thinking` explicitly; omitting it
also preserves the previous `run_probe(output, difficulty=...)` call shape.

The directory collector gains `run_probe(..., actor_thinking=None)` and
`--no-thinking`. It passes that profile through the production constructor and
uses explicitly labeled actor/router logging factories. A non-thinking actor
must retain the actor request cap and actor response classification. Requested
profile metadata is saved in the manifest/result; resolved model flags and actual
generation options remain recorded per model and in every request.

Existing `LocalOllama` profiles differ in `think`, temperature (0.6 to 0.7), and
top-p (0.95 to 0.8). Top-k 20, min-p 0, context 32768 and actor output 8192 stay
fixed; router output remains 512. This is a supported profile comparison, not an
experiment changing only one wire field or an upstream-recommended Qwen profile.
The historical sampler is unchanged by this patch. Installed model weights, public task,
seed 1103, SMALL 160-tool/600-second/120000-character budget and grading stay fixed.

| Requirement or risk | Source | Runnable check | Pass criterion | Evidence |
| --- | --- | --- | --- | --- |
| Normal actor opt-in with unchanged router/default | HANDOFF next step; existing BrowserChat hardcodes actor `thinking=None` | New `tests/test_browser_actor_profiles.py` production controller/CLI tests | Default and explicit None remain capability-selected; False reaches actor provider; router stays False with same request and 512 cap | Baseline failures; final 102-case gate passes |
| Invalid values cannot silently coerce or start work | LocalOllama strict bool/None contract | New invalid constructor, CLI and collector cases | Strings, integers and collections fail before factory calls/output creation | Baseline failures; final 102-case gate passes |
| Non-thinking actor is not mislabeled router | Existing LoggedModel conflates role with False | New explicit role/request-cap tests | Two actor requests allowed with route_calls=1; logs/finals/accounting use actor; router still bounded to one request | Baseline failure; final 102-case gate passes |
| Real provider wire and retained history | Existing native/JSON transport and template contracts | New local scripted HTTP provider test plus `tests/test_browser_transport.py tests/test_browser_json_replay.py` | Production HTTP, preflight, controller and agent retain exact calls/receipts and requested profile; only expected actor profile options change | New checks in final 102; unchanged transport/replay checks passed in preceding gate |
| Manifest/result declare request and resolved options without extra prompts | Task's controlled full-task comparison | New collector orchestration and command-line tests | Same public prompt/seed/limits; requested profile recorded; exact actor actions match logged dispatch; no inferred hints | Final 102-case gate passes, including default CLI compatibility |
| Acceptance and stop/grading boundary unchanged | Existing directory collector verification | `tests/test_browser_directory_greetings_probe.py` and new non-thinking false-completion case | Unsent full 12-person task fails despite genuine final; existing success/missing/duplicate/no-final cases retain verdicts; one grade after stop | Final 102-case gate passes |
| Normal chat compatibility/privacy | Existing production routing and credential contracts | `tests/test_browser_chat.py tests/test_browser_chat_budget.py tests/test_browser_chat_provenance.py tests/test_chat_browser_dispatch.py` | Existing routing, reuse/clear, budget, provenance and private-input behavior pass | All passed in preceding gate; relevant production code unchanged since that run |

From `C:/Users/reese/gats-coder`, use
`C:/Users/reese/miniconda3/python.exe -B -m pytest -q` with the listed files,
`--tb=short -W error`, and XML reports under the new
`C:/Users/reese/outputs/ledger-actor-profiles-20261104-01` directory. First save
new regression failures against original production code, then implement.

Mock/scripted provider checks establish plumbing and collector integrity only.
They cannot establish local-model autonomy, correct model-generated reasoning,
or reliable completion. Actual inference requires a new full frozen runtime and
root's explicit GO; no prior snapshot or result may be overwritten.

## Executed evidence

- `fail-before.xml`: **17 failed, 1 passed**, exit 1, 3.46 seconds, before production
  source edits. The default shared factory already passed. Missing production
  profile keywords, explicit logging role, configuration forwarding and collector
  opt-in failed. This is retained as baseline evidence.
- `focused-first.xml`: **18 passed**, exit 0, 3.71 seconds, warnings as errors.
  Real loopback HTTP exercised LocalOllama preflight/request, BrowserChat routing,
  BrowserAgent native call/receipt history, and the resolved sampler options.
  A UI double supplied the visible page. Collector cases used the actual isolated
  lab SQLite/private grader; a scripted final with no sent messages still failed.
- First `affected-final.xml`: **252 passed, 4 failed**, exit 1, 91.19 seconds.
  All failures were the existing CLI fixtures accepting only `difficulty`;
  forwarding a redundant default `actor_thinking=None` broke their call shape.
  The CLI now passes the new keyword only for `--no-thinking`. Existing tests
  remain untouched. The new command-line assertion was changed to require the
  established default call shape; requested opt-in behavior remains asserted.
- Independent source review found no blocker and separately reran all 18 profile
  checks successfully (3.70 seconds, warnings as errors). Template/sampling
  provenance is recorded separately in `browser-actor-profile-preflight.md`.
- Final `profile-collector-final.xml`: **102 passed**, zero failures/errors/skips,
  exit 0, 64.98 seconds, warnings as errors. All changed profile/collector cases
  and the four previously failing CLI cases reran successfully. The other 154
  chat/transport/privacy/HTTP checks from the prior gate apply unchanged: the final
  change touched only the directory collector's default CLI call and its new test.
  Thus all 256 distinct selected checks have passing applicable evidence; this is
  not a claim that the earlier 256-case XML was green.

Exact final affected command:

```powershell
C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_actor_profiles.py tests/test_browser_directory_greetings_probe.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-actor-profiles-20261104-01/profile-collector-final.xml
```

The preceding broader command added `tests/test_browser_chat.py`,
`tests/test_browser_chat_budget.py`, `tests/test_browser_chat_provenance.py`,
`tests/test_chat_browser_dispatch.py`, `tests/test_browser_chat_probe.py`,
`tests/test_browser_transport.py`, `tests/test_browser_json_replay.py`, and
`tests/test_browser_http_diagnostics.py` with the same flags, writing
`affected-final.xml`. No further code changes followed the final affected run.

Conclusion: profile plumbing and applicable compatibility checks are verified.
Actual SMALL12 non-thinking model acceptance is unexecuted and remains separate.
