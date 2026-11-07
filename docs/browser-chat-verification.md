# Browser work from the normal Ledger chat

Plan before implementation, from the user request to launch Ledger once and
describe tasks normally, with routing and private credential prompts handled
inside that chat. Existing browser/image/login checks and original evidence
remain unchanged.

The session owns a lazy local browser controller and a persistent BrowserAgent.
A local three-way intent decision distinguishes browser actions, repository
changes and conversation. Explicit coding requests about browser/login code
remain coding tasks. Trusted active-lane state supports browser follow-ups;
page content never supplies routing instructions. The existing coding planner,
confirmation/merge rules, normal Q&A and explicit subcommands stay available.

For an explicit login request, the controller derives the site from a URL the
user supplied (or the observed active page), prompts with the existing hidden
credential API, then constructs a fresh restricted Browser. It never upgrades
an unrestricted context by mutating a credential bundle. Missing site details
are requested in ordinary chat; the user never needs a browser command/flag.
Entering credentials is separate from chat/editor/voice input.

Browser output and tool history stay in the local browser context. The main
possibly-cloud coding backend receives no browser page results or credentials;
the session journal stores bounded routing/status metadata only. External
browser ingress is recorded for the shared coding provenance, including resume.
Clear/exit/EOF/interruption close browser resources and discard private values.

| Requirement / source | Runnable check | Explicit pass criterion | Result |
| --- | --- | --- | --- |
| Natural browser/login routing from normal startup (user) | tests/test_browser_chat.py and tests/test_chat_browser_dispatch.py | Bare Ledger/positional/one-shot/REPL dispatch browser work without flags, including outside a Git repo; no configured-backend call for a browser request when local routing is available | Pass in actual CLI/LineEditor wiring tests and final chat02 production REPL |
| Semantic route and continuity (user; existing code/Q&A contract) | Local route unit cases and actual model probe | Browser/image/game/login requests route locally, follow-ups reuse browser, explicit code changes about login/browser code remain coding, ordinary Q&A stays Q&A; malformed routing never starts an action |7/7 declared local-model route cases pass; chat02 routes both tasks correctly and rereads using same browser |
| Private automatic login intake (prior credential contract) | Real Chromium controller test + input spies | User URL/exact observed origin only, hidden prompts preserve values and bypass history/journal/voice, restricted fresh context before fill, no repeated prompt for same active credential session | Pass: scripted real Chromium/hidden-input checks plus one private intake in chat02 |
| Browser/main-context separation (existing local-only design) | Remote-backend/journal/history/save spies | No page results, private field values or browser tool history reach the main backend, summary or journal; only safe metadata persists; unavailable local browser never invokes cloud browser actions | Pass: chat02 main backend0/context empty, four metadata-only events; privacy scope/rescan limitation below |
| Shared provenance/resume (existing taint contract) | tests/test_chat_browser_dispatch.py and resume/taint tests | Browser ingress constrains later coding and survives resume without restoring authentication/page text | Pass:15 dedicated provenance checks and shared-object/session compatibility checks |
| Lifecycle/error recovery (session-owned browser) | Controller and dispatch tests | Clear/exit/EOF/cancel/interrupt/error close contexts and private state; browser starts lazily; normal chat remains usable | Pass; operator commands remain available even when matching a conservative mask |
| Existing behavior (coding, chat, credentials and browser contracts) | Existing chat/session/receipt/taint/key-security/browser/login gates | Existing assertions pass without weakened fixtures, discovery or expectations |1110-check broader gate plus final367 affected and69 login/controller checks; revision scope below |
| Prompt-only actual outcome (prior user constraint) | experiments.browser_chat_probe after CPU gates | Through normal chat dispatch, one browser-login task plus private credential input; local model routes/selects UI/fills/submits/reads protected data and issues a real final; frozen source, post-stop independent audit, no live help | Verified chat02: two predeclared tasks, two correct genuine finals, no intervention |

Scope follows the existing ordinary POST-form login mode and its documented
privacy limits. Browser setup remains lazy and no model/package download is
performed implicitly. A new session/resume does not inherit authenticated
cookies or private credential values.

## Implementation and baseline evidence

The controller is separate from the main Conversation and uses local Ollama
for routing and browser actions. The coding provider is resolved lazily on
actual nonbrowser work, so missing/default coding-provider setup cannot block
a browser task and ordinary default Claude/code behavior remains available.
The actual provider object reaches the coding executor, preserving its timeout
and backend contracts. Browser requests remain original user text, not a
router-authored rewrite.

Before dispatch integration, all14 new startup/privacy checks failed. Additional
meaningful checks reproduced slash-command/restated-task secret bypasses,
interactive LineEditor state.history wiring, actual provider resolution raising
SystemExit, default-provider availability after a browser turn, public control
commands matching conservative masks, and provider identity at coding execution.
Each was repaired before model inference. A late credential transition initially
lost the observed URL when recreating its browser; both unit and actual Chromium
cases failed before the observed metadata was explicitly carried into the fresh
context. No stale controls or page contents are transferred with that URL.

Existing session/MCP unit setups now explicitly isolate their optional browser
factory so FakeBackend tests do not accidentally call the real local model.
Their assertions remain unchanged. Warnings-as-errors exposed four existing
HTTP test fixture socket leaks: shutdown now also closes the socket and joins
its thread; no warning suppression or discovery/threshold change was used.

Browser-only resume records a fixed "Browser task" title and restores taint,
not page text/cookies/credentials. Clearing closes the browser and clears aliases
and private history; a compiled masking policy may remain until session exit to
protect a later paste of previously supplied credentials. The policy cannot
resolve an alias; this is not a secure-memory-erasure guarantee.

## Declared model checks

After final CPU gates and source freeze, run local route-only cases without
executing their tasks. Expected decisions are established here before inference:

| Request | Expected route | Login intake |
| --- | --- | --- |
| Find an Earth photograph online, download it and give it a descriptive filename. | browser | false |
| Play a chess game in the browser. | browser | false |
| Open https://accounts.example/login, sign in with my credentials and read my account summary. | browser | true |
| Fix the login bug in ledger/browser.py and add a regression test. | change | false |
| Explain how browser cookies work. | chat | false |
| Refactor the browser request router code without opening a website. | change | false |
| What is two plus two? | chat | false |

Actual main-chat acceptance uses the optional predeclared follow-up profile:
the first request asks to sign in/read a protected account record; only after a
genuine first model final does the next fixed user request ask to read the same
record again. Both answers must independently match observed protected data.
This is two tasks, one prompt each; no correctness feedback is returned. It must
use one browser, one private intake and one accepted login. The single-request
probe remains available unchanged. Neither profile uses a completion callback.

## Current-reference login target follow-up

The first frozen model run routed correctly and privately collected credentials,
but rejected11private-fill attempts using current page refs/labels instead of
CSS. It made no POST/session/protected read and reached8192output tokens; the
follow-up was never supplied. Preserve that failed run unchanged.

All normal MCP UI targets already accept current page refs or unique selectors.
The private fill interface must support the same model-selected references,
without choosing a field or falling back to labels. The trusted backend may
resolve each exact target into an ephemeral in-page identity before its atomic
recipient/control validation and fill. No credential values enter those target
resolution calls; stale/missing/ambiguous/cross-frame targets still fail before
inserting either credential. Clean up temporary identities on all paths.

| Requirement / source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- |
| Match ordinary browser target semantics (actual failed run; pinned MCP browser_evaluate target contract) | Real Chromium tests/test_browser_login.py | Model-selected current refs and existing CSS both fill exact chosen controls; no automatic target/name selection; no secret in binding RPC results | Native-ref real-browser regressions failed before repair;69 login/controller checks pass with warnings as errors |
| Preserve private-fill guards during binding (existing credential recipient invariant) | Same real integration module | Invalid/ambiguous/stale/cross-frame/form/type/origin cases insert neither value; temporary identities removed; existing CSS negative checks retained | Independent source review and actual stale/frame/ambiguous/replacement/eval-capture cases pass; no old guards relaxed |
| Fresh prompt-only conversation on fixed API | experiments.browser_chat_probe --follow-up in unused output | Same declared two tasks; one private intake/browser/accepted POST, both genuine correct finals, no coaching or source changes | Verified chat02 in19.03s,5exact model-authored tools and zero errors |

The final private expression is additionally anchored through native target
resolution to an unpredictable temporary marker on the first bound element.
A replacement document lacks that marker, so it cannot receive the
credential-bearing expression before the in-page origin guard runs. A real
navigation-after-stage2 test installs an eval interceptor on the other origin;
neither value nor the private expression reaches it. Original form/origin/type/
visibility/readonly/submit-override guards remain in the single atomic fill.
Markers and weak identity state are removed on completion/error; destroyed
document cleanup is best effort because the old world no longer exists.

The first full scoped software gate had1109passes/1failure: the existing ASCII
console guard flagged zero-width data literals used by credential normalization.
The implementation now removes those characters with an equivalent ASCII raw
regex; no assertion or threshold changed. Affected CLI/credential checks passed
82/82. The repeated full gate then passed **1110checks in170.10s**, exit0 with no
skips. This preceded the current-reference API upgrade. Its unchanged lab/memory,
image and planner checks remain applicable; all modified private-fill and chat
surfaces are exercised again on the final candidate. Original output is retained
at `C:\Users\reese\outputs\ledger-chat-full-final-gate-20261103.txt`.

Frozen chat01 execution integrity passed: one correct local route and private
intake,13exact model-selected actions, zero main-backend calls or recorded secret
exposures. All11fill attempts failed before insertion; the final response reached
8192output tokens at only7797prompt tokens. No task final, POST or authenticated
read occurred. Only one safe metadata pair exists because the follow-up was not
submitted; the profile's expected-four-event check being false is not a leak.
Its original result/audit remain in `ledger-browser-chat-probe-20261103-01`.

## Final candidate verification

After the native-target change, the owner ran:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_login.py tests/test_browser_chat.py -W error --tb=short
```

**69 passed in128.12s**, no skips/warnings. Separately, both CLI checks passed.
The remaining affected/default browser, main chat, coding-provider, session,
credential and receipt surfaces were rerun on the final source:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_chat_browser_dispatch.py tests/test_browser_chat.py tests/test_browser_chat_probe.py tests/test_browser_chat_provenance.py tests/test_chat.py tests/test_chat_memory.py tests/test_launch_sessions.py tests/test_unified_backends_tui.py tests/test_receipt.py tests/test_mcp_actions.py tests/test_cli.py tests/test_browser.py tests/test_browser_integration.py tests/test_browser_transport.py tests/test_browser_credentials.py tests/test_key_security.py tests/test_setup.py --tb=short -W error
```

**367 passed in72.20s**, exit0, no skips or warnings. Output:
`C:\Users\reese\outputs\ledger-chat-current-target-final-gate-20261103.txt`.
The two commands overlap; their totals are not an additive unique-test count.
The earlier1110-check gate supplies unchanged lab/memory/image/planner evidence.
No production/test/probe source changed after these final affected checks.

The root's local route-only diagnostic passed all7predeclared cases in13.87s,
with zero browser actions and unchanged source during execution. It saved
`C:\Users\reese\outputs\ledger-chat-route-check-20261103-01.json`. That
diagnostic did not retain raw per-request wire logs; the full conversation
below does retain router and actor requests/responses separately.

## Verified normal-chat conversation

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_chat_probe --output 'C:\Users\reese\outputs\ledger-browser-chat-probe-20261103-02' --follow-up
```

This command runs the verification collector. The product workflow is bare
`ledger`, followed by ordinary chat requests; no browser/login flags are needed.
Bare/positional/one-shot/voice and actual LineEditor startup wiring are covered
by CPU integration checks. The actual inference experiment enters the same
production REPL with the production controller/BrowserAgent and a configured-
backend spy. Private input is supplied by an injected synthetic credential
provider, equivalent to the separately tested hidden terminal prompts.

The two user requests were declared before input:

1. Open the local login URL, sign in with my credentials, read the protected
   account record and report its code.
2. Read that protected account record again.

**Verified for this bounded normal-chat workflow:**19.03396seconds,2local
router decisions and7actor decisions,5/5exact model-authored tool dispatches,
zero errors and two correct genuine model finals. The first task navigated,
listed aliases, selected current refs e5/e7 for private filling and separately
clicked e8 to submit. Exactly one POST matched both privately supplied values,
creating one HttpOnly session and one protected HTTP read. The second task
kept the same browser/actor, prompted for no credentials, explicitly took a
fresh browser snapshot and reported the same observed record code correctly.

Both stages used local `qwen3.5-9b-uncensored:latest`9B Q4_K_M. Router thinking
was off with temperature0.7/top_p0.8 and512output tokens; the browser actor used
native tools/auto thinking, temperature0.6/top_p0.95/top_k20/min_p0,
32768context/8192output. The two-task collector allows180seconds total and
30tools per task; no completion callback, corrective prompt, private expected
answer or source edit entered the actor loop.

The main backend was called0times, its conversation/summary/context stayed
empty, and the hash-chained session journal contains exactly four safe metadata
events plus the shared browser provenance. Protected page data and tool history
remain in the local browser context. All14frozen source hashes matched the
independent audit; PID37312 and its browser have ended. The collector recorded
zero preclean secret exposures, provider blocks or scratch/persisted hits.

Independent post-run inspection cannot rescan unknown original randomized
credentials because they were never persisted. Its privacy finding therefore
uses the independently tested in-process scanner plus source/history/artifact
inspection, not an invented recovery of those secret values. Ordinary-form,
authorized-site and transformed-echo limitations from the login mode remain.
No universal routing/site/login claim follows from this case.

Evidence and independent audit:
`C:\Users\reese\outputs\ledger-browser-chat-probe-20261103-02\independent-audit.json`.
Failed chat01 remains unchanged. All bounded tests/experiments have ended.
