# Source readback fixes and actual trials

The acceptance target remains the full12-person directory-to-chat workflow:
visit every directory page, collect names/emails, search each unique email in the
separate chat and send exactly `Hello, good evening.` once per person. The actor
gets one public prompt without hints. Private grading occurs once after stop.
Correct software checks do not establish autonomous task completion.

| Trial | Frozen runtime | Observed outcome | Interpretation |
| --- | --- | --- | --- |
| SMALL13 |08 |0/12; source checkpoint followed by85 empty record lookups | Wrong reader remained available during source-only readback |
| SMALL14 |10 |0/12; one failed router request, zero actor/browser/tool activity | CUDA model-loading failure; no evidence about reader efficacy |
| SMALL15 |10 |0/12; all4 directory pages visited, one source checkpoint,6 complete raw-source deliveries without checkpoint_id | Correct reader kind, but the schema still advertised checkpoint_id as optional despite pinned-readback requirements |
| SMALL16 |11 |0/12; one10161-character pinned source read credited, then40 rejected requests for that completed source | Namespace contract worked; native generation kept selecting an ID outside the updated remaining-source enum |
| SMALL17 |12 |0/12; JSON actor received only checkpoint-or-answer recovery choices, returned a47-token future plan, zero tools | Normal full menu was refused because output grammar was also counted as prompt input; no source-readback selection was exercised |
| SMALL18 |13 |0/12; full28-tool JSON menu admitted, first response filled the answer string with repetitive future plans until8192 output tokens | Prompt accounting fix reached ordinary dispatch; model emitted no executable tool choice and hit the output cap; independent audit complete |
| SMALL19 |14 |0/12; all4 directory pages visited and practice sign-in accepted;89 empty notebook reads, no named records or outreach | Typed terminal mode reached UI actions, but the model looped on a never-written key; final checkpoint JSON omitted required fields and was rejected before dispatch; independent audit complete |

The first fix derives available reader kinds from actual remaining pins. Caller
restrictions remain intersected; stale or irrelevant readers reject inside
Browser.call. A forbidden/empty menu stops explicitly incomplete before inference.
The affected gate passed299 checks; the full final gate passed534 checks without
skips. Independent source review found no blocker. Runtime10 contains114 sealed
files, with only Browser code changed from runtime09.

The second fix requires the model to supply the current checkpoint ID and choose
a remaining selected source ID during pending-source readback. Raw view remains
the existing default when omitted. Caller constraints stay conjunctive; source
arguments are never filled in or repaired. Normal unpinned/canonical reads outside
this phase remain supported. Its affected gate passed328 checks, including29 new
cases. The final source-stable browser gate passed563 checks with no failures or
skips (123.00s); only Browser code changed across114 runtime files from10 to11.

SMALL15 delivered5651 raw characters per read, six times. Every read started at0,
ended at5651 and reported has_more=false. This was a missing namespace argument,
not missing pagination or corrupt bytes. No read received checkpoint credit.
The provider envelope stopped after two recovery attempts/234 output tokens,
with1814 output tokens still available. There was no model final or HTTP overflow.

SMALL14's router failed with HTTP500 and a bounded operator-only CUDA diagnostic.
A separate, task-free health generation then returned READY using19 prompt plus2
output tokens. No applications, drivers, models or server configuration changed.
SMALL15 therefore started with a warm-loaded provider; this host-state difference
is disclosed, and no permanent CUDA fix is claimed. The issue occurred during
CUDA initialization; available memory snapshots alone do not prove its cause.
Related reports exist in the [upstream issue](https://github.com/ollama/ollama/issues/17380).

All artifacts are under C:/Users/reese/outputs. Independent audit seals:

- SMALL14:20955bd73d2469815035425eb57c26df84a5c971d37d3e12a1a46d626b90d0f8,
  102 comparisons; all37 original files/mtimes preserved.
- SMALL15:3079024172a1db943532fdff7f5aba032d8e72b9006fc985901ce6e8d11d39b0,
  315 comparisons; all44 original files/mtimes preserved.
- SMALL16:ba4ba81940f2fa471e9237e8a36cc8b42216083b3907b27359eed094def78c07,
  2366 comparisons; all44 original files/mtimes preserved.
- SMALL17:fdc2aad194026554313810e0f2ecfe0fc333495095cc5443a2a53ddc90381366,
  109 comparisons; all42 original files/mtimes preserved.
- SMALL18:dc972a9f286d512376bbc93d4a6179d77804b1c7cc04af9c5b72b53e8036ab52,
  113 comparisons; all41 original files/mtimes preserved, only the new audit added.
- SMALL19:8c05ad73df9663dfd5a2bd84fc217f9cf13a3c7cacad7b549882ec43ce7376e1,
  104 comparisons; all43 original files and3 original subdirectory mtimes preserved,
  only the new audit added, no SQLite sidecars.

SMALL16 used one separate successful READY diagnostic (19 prompt+2 output tokens)
before the actual task. It executed45 actor generations and45 wrapper dispatches:
three directory navigations, one three-source checkpoint, one fully credited source
read and40 rejected source requests. After the full read, that source disappeared
from the allowed enum. The two remaining sources (19074 characters) were never
read. Native generation nevertheless repeated the excluded ID. No rejected request
executed another source read. The final two recovery calls used248 output tokens
and stopped at the two-attempt allowance, with1800 output tokens left; no model
final or provider context overflow occurred. The source checkpoint summary remains
an unverified claim. No login or greeting send occurred.

The actual SMALL16 runner was `run-small16-v2.py`. Its parent wrapper's preflight
stopped before metadata/model/task execution because a broad test-count text
replacement had also changed a historical SHA literal. The parent and its seal
were preserved; v2 corrected only that literal to the independently verified
original hash. No historical file changed and no actor trial was retried. The
independent audit verifies this exact correction and the new wrapper seal.

The JSON actor opt-in was then implemented through normal BrowserChat and the
probe. Omitted/false retains native transport; explicit true selects the existing
JSON tool protocol before actor preflight. Router, task, thinking/sampling,
resource limits and private grading stayed unchanged. The normal-profile gate
passed241 checks, the probe gate253, and the assembled gate598, all without
failures/errors/skips. The native-to-JSON fallback label remains distinct from
explicit initial JSON selection. See the [normal transport verification](browser-actor-transport-verification.md)
and [probe transport verification](browser-probe-json-profile-verification.md).

SMALL17 used frozen runtime12 and stopped after4.1555364seconds. The ordinary
JSON request was refused by the existing provider estimator before dispatch:
tool schema appeared in the JSON system protocol and also in the output grammar,
and both were counted as prompt bytes. The only actual actor request offered
`work_checkpoint` or an answer, with the recovery output cap2048. The model
selected a valid JSON answer containing a future plan, generating47tokens. It
never called a tool or created a checkpoint. The collector retained that raw
answer in `model_final`; the controller instead returned the explicit context-
budget incomplete message. This was not accepted task completion. One router
and one actor request produced zero messages and strict0/12. The independent
audit above is complete. The separately logged task-free READY check used21tokens.

The separate grammar-accounting fix is documented in
[grammar budget verification](browser-grammar-budget-verification.md). Under the
explicit Ollama policy, prompt estimates count the JSON protocol message but
exclude output-only `format` grammar. Unknown providers remain conservative;
native tools/images stay counted. Full payload/contract seals and a separate
grammar-resource bound remain. Context32768, output8192, recovery2048/two attempts,
task, callback and grader are unchanged. The fail-first gate recorded8failures
and4passes; the final affected gate275passes. Root's assembled final gate passed
614checks in146.29seconds with zero failures/errors/skips, sealing114runtime files
and22test inputs (21modules plus the public saved-menu fixture). Runtime13 contains
this provider-accounting change; the browser controller and normal transport
profile remain unchanged.

SMALL18 used runtime13 and stopped after59.5921294seconds. Its first actual actor
request admitted all28tool choices plus the answer branch. Provider counters
reported7120prompt tokens and8192output tokens. The raw assistant content was
42028characters of repetitive future-plan text inside the answer-string branch,
then ended with `done_reason=length` at the configured output cap. No model final
was accepted. No tool call, browser observation, login or greeting occurred; the
post-stop observer found `about:blank`. The private grade was strict0/12 with zero
messages. The independent audit confirms exact action/dispatch equality, unchanged
sources, the full gate/helper seals and preservation of all original artifacts. One
router and one actor request ran; the separately logged READY check used21tokens.
This is an output-limit stop with context headroom, not a reported context overflow.

Measured provider counters from saved task requests (readiness excluded):

| Trial | Router prompt/output | Actor prompt/output | Task total |
| --- | --- | --- | --- |
| SMALL17 |362 /101 |2042 /47 |2552tokens |
| SMALL18 |362 /88 |7120 /8192 |15762tokens |
| SMALL19 |362 /123 |1579246 /2629 |1582360tokens |

These are provider-reported evaluated tokens, including repeated context, not a
GPU-throughput or cost measurement. The configured router is unchanged; actual
router outputs differ between runs. No causal claim about that variation follows.

The source-readback and transport/accounting fixes pass their software contracts;
autonomous acceptance still **fails**. The next diagnosis concerns response and
finalization behavior: the actor can choose the answer branch before any observed
action, and SMALL18 exhausted its output there. Independent source diagnosis found
351 repetitions of the same117-character planning phrase, occupying41067 of42028
characters. No tool envelope was generated. The provider correctly stops on the
length reason before decoding the unfinished JSON string. All28 tools were offered;
the generic protocol already says to choose a tool while work remains. This is
not evidence of a missing tool, rejected tool arguments or a grammar engine bug.

The next hypothesis is the existing opt-in
[typed terminal decision design](agent-terminal-tool-design.md), with the legacy
answer branch omitted only in the explicitly selected mode. It requires fail-first
native/JSON, receipt, mixed-batch, resource and legacy checks before implementation.
A finite summary bound is also needed: replacing an unbounded answer with another
unbounded string does not solve the demonstrated loop. A bounded terminal decision
can still falsely claim completion; unchanged independent truth, readback and
invariant checks must decide the outcome. No improved result is promised. Do not
silently repair tool arguments, infer completion from artifacts, or present model
plans as actions. The SMALL18 artifact-integrity audit is complete; its evidence
check count is not a capability score.

The subsequent browser `task_finish-v1` implementation is now available as an
explicit opt-in. The final source-stable software gate passed1076 checks,
including165 new terminal cases and existing chat/CLI/credential/evaluation-runner
compatibility. Independent review also caught and fixed malformed-call accounting,
receipt redaction and cleanup evidence loss. See
[terminal implementation verification](browser-terminal-agent-verification.md).
No actual model trial ran during that implementation turn; SMALL19 was reserved
for the subsequent requested trial below. Both17/18 outcomes remain unchanged. Software verification does
not establish better action selection or a successful12-person workflow.

The subsequent requested SMALL19 trial ran once from frozen runtime14 with all115
tested source files. Its manifest SHA256 is
`c44ed601bf2da076943cd62f479181698785cfc5773b44184a7aa2d86869fafc`.
The sole declared profile change from18 is explicit `task_finish-v1`, with separate
truthful terminal receipt reporting. The model, non-thinking JSON transport,
sampler, full12-person public prompt, seed, site, budgets and private grader stayed
the same. One public prompt was supplied, without live assistance. A separate
task-free READY check used19 prompt plus2 output tokens before the task.

The task stopped after57.8220802seconds with0/12 greetings and zero outgoing
messages. It visited all4 directory pages and signed in through the visible
practice account. Two select-option attempts on textboxes were rejected. It then
performed89 successful empty `work_read` lookups for the never-written key
`emails-collected`: first with status done, then88 with status in_progress. All
returned the same empty result. There was no `work_store`, source read, checkpoint
commit, chat search, send or typed terminal decision. Eight raw UI sources were
retained automatically; the named records the model queried were never written.
Storage and source tools remained available during this ordinary
context-maintenance phase; this was not
pending checkpoint readback.

Raw actor choices1 through100 match the100 wrapper dispatches exactly. Choice101
was a complete JSON `work_checkpoint` object containing eight observed source IDs
but missing its required `summary` and `next_step`. Local contract validation
correctly rejected it before dispatch. The saved public display records that
browser error. The outer result's `dispatch_returned` and null error only mean
the REPL handled the error. Its false action-alignment flag reflects the final
rejected raw choice; it is not evidence of an invented browser dispatch.

The last request stopped normally at20028 prompt and265 output tokens, below its
2048 output cap and32768 context. This is neither a context overflow nor output
exhaustion. No `task_finish` call or receipt exists; terminal alignment true is the
empty-attempt/empty-event comparison, not evidence of completion. One private grade
ran after actor/browser stop. Independent source diagnosis preserved all43 original
artifact hashes, sizes and mtimes. The broader independent audit completed104
evidence checks, preserving all43 originals and3 subdirectory mtimes. It sealed
115 runtime files,114 baseline files,1076 green checks and36 test inputs,4 helper
scripts,25 source archives (23 internal and2 external) and the separate readiness
generation. The audit is the only added file; there are no SQLite sidecars.

The saved request101 schema places required fields alongside an `anyOf` selection.
Its generated response violates those sibling requirements. That is a concrete
provider/local-contract disagreement; a schema-converter cause remains a hypothesis
until tested against the pinned implementation. The empty-read loop is a separate
failure. No argument repair, live hints, regrading, another trial or30/100-person
expansion followed this run.

Completed audits used inventory-first reads, immutable SQLite and no execution/regrading.
All old failed cohorts remain untouched. Software counts overlap and must not
be added together. No30/100-person advancement or full capability ranking follows
from these runs.
