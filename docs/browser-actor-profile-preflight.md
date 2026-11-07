# Browser actor profile preflight

Read-only model/history review, 2026-11-04. Initial preflight used only sealed
files and primary documentation. The later focused software review is recorded
below; no real model generation, live-evidence edits or runtime edits occurred.
The proposed experiment compares the existing supported Ledger actor profiles on
the same local weights and full browser task; it does not establish a cause for
the earlier reasoning/action mismatch.

## Local authority and observed requests

The sealed `outputs/ledger-source-trials-20261104-01/small11-preflight.json`
contains the installed uncensored9B metadata and its7756-character Jinja template.
Template SHA256:
`a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715`.
Capabilities include tools, thinking, completion and vision. The saved metadata
has no separate top-level thinking-controls object.

The template reads `message.reasoning_content`, otherwise extracts tagged
reasoning from content; it does not read `message.thinking` directly. It keeps
assistant reasoning during the current multi-step tool sequence after the latest
real user query. Its generation prefix has an explicit disabled-thinking branch.
These markers match Ledger's existing `thinking_content_compat` detection.

Actual SMALL11 contained30actor chat requests and one router request. Each role
had one consistent request profile:

| Setting | Actor11 | Router11 | Proposed non-thinking actor |
| --- | --- | --- | --- |
| think | true | false | false |
| temperature |0.6|0.7|0.7|
| top_p |0.95|0.8|0.8|
| top_k |20|20|20|
| min_p |0|0|0|
| num_ctx |32768|32768|32768|
| num_predict |8192|512|8192|
| format | Native tool transport initially | Routing JSON schema | Same actor transport as11 |

The actor setting therefore changes a supported profile, including temperature
and top-p. Calling it a one-field experiment would be inaccurate. The router must
retain its original profile and512-token generation cap.

The first follow-up actor payloads contain the exact previous thinking field and
one matching tagged content prefix, with no `reasoning_content` key. This agrees
with the existing compatibility adapter's intent. The inner server-rendered
prompt was not captured, so API payload inspection alone does not prove how every
server-side field was mapped. No template/parser fault or causal explanation for
the observed action choices is established.

Ollama's primary tool-calling documentation instructs callers to carry thinking,
content and tool calls together into subsequent requests. Removing historical
reasoning would be a separate experiment, not a verified repair. [Ollama tool
calling](https://docs.ollama.com/capabilities/tool-calling)

Ollama documents false as a request to disable thinking when the model permits
it. The local template has that branch, and the same installed model already
accepted the non-thinking router requests. Whether the actor actually emits no
thinking must still be observed in the real trial; do not strip unexpected
response fields to make the profile appear compliant. [Ollama thinking](https://docs.ollama.com/capabilities/thinking)

## Profile boundaries

The current upstream Qwen3.5-9B card distinguishes general thinking, precise
coding and non-thinking sampling profiles. Its general recommendations include
a presence penalty; Ledger currently sets neither presence nor repetition
controls explicitly, and its0.6thinking temperature matches the coding-style
recommendation rather than the general-task recommendation. This upstream card
is context for the base family, not proof of optimal settings for the locally
modified GGUF. Preserve those other controls in the planned comparison; tuning
them is a separate future experiment. [Qwen3.5-9B model card](https://huggingface.co/Qwen/Qwen3.5-9B)

No `/think` or `/nothink` prompt hint is needed. The upstream Qwen3.5 card uses an
API/template parameter and does not officially support those older soft switches.
Keep the public task prompt unchanged. [Qwen3.5-9B non-thinking mode](https://huggingface.co/Qwen/Qwen3.5-9B#instruct-or-non-thinking-mode)

## Required implementation/review checks

1. `BrowserChat(actor_thinking=None, router_model_factory=None)` retains existing
   default behavior; explicit false affects actor construction only. The router
   factory defaults to the original factory and routing remains non-thinking.
2. Normal terminal configuration forwards only an optional boolean actor override.
   Invalid values must fail before model creation; no new task instructions or
   private source content enter routing.
3. Probe attribution must identify actor/router explicitly. Existing LoggedModel
   infers router from `thinking=False`, which would otherwise mislabel the actor
   and apply the one-request routing budget. Legacy direct test construction may
   retain its old inference only when an explicit purpose is absent.
4. Model-owned history, tool arguments, errors and finals remain unchanged. The
   experiment changes no source-selection, grading or automatic completion policy.
5. Freeze new sources and unused output IDs only after software tests/review.
   Record exact actual role-specific profiles and generated thinking fields.
   Preserve06/11and every earlier failed cohort unchanged.

This preflight supports testing the opt-in profile. Actual end-to-end performance
and any claimed improvement remain unproved until the new unassisted trial and
independent saved-state/raw-history audit finish.

## Independent implementation review

The minimal diff against frozen06 changes production BrowserChat construction,
normal CLI profile forwarding and directory-collector instrumentation. The actor
override is strict bool/None; explicit None keeps prior capability selection.
The separate router factory defaults by an explicit None check, and routing
remains false with its original512-output cap. Directory factories label purpose
explicitly, so a false actor retains actor request limits and result accounting.
No public task prompt, goal, tool-selection rule, source-history adapter, private
acceptance criterion or final-answer interpretation changed in that diff.

Independent command from the repository:

```powershell
& C:/Users/reese/miniconda3/python.exe -B -m pytest -q tests/test_browser_actor_profiles.py --tb=short -W error --junitxml=C:/Users/reese/outputs/ledger-actor-profiles-20261104-01/independent-profile-review.xml
```

18passed, zero failures/errors/skips,3.70seconds. These use a real local HTTP
transport with scripted responses and a read-only browser double. The collector's
full12-person fixture still rejects an unsent task despite its scripted final
claim. This is software/profile evidence, not real model capability. No remaining
implementation blocker was found in this scoped review; a new frozen actual
profile trial and independent audit are still required.
