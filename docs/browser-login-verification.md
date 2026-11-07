# Provided browser credentials

Plan before implementation, from the user's request to let Ledger log in with
provided credentials and the established prompt-only browser workflow.

Scope: ordinary top-document username/password forms. Credentials are supplied
through hidden local prompts or an in-memory API, held for one browser session,
and bound to an exact HTTPS origin (HTTP allowed only on loopback for local
applications). The model sees aliases/origins and chooses the observed fields;
it separately submits and verifies the resulting UI. No automatic sign-in,
completion callback, credential guessing or persistent password vault is added.

A credential-enabled session uses UI tools only: explicit JavaScript evaluation, network/
console inspection, screenshots/PDFs and file/data/image export tools are not
exposed or dispatched. This prevents those tools from deliberately extracting
the password. Known literal/escaped credential values are redacted from text
observations, error messages and model history; temporary textual MCP artifacts
are scrubbed before returning. The destination page and local Chromium/MCP must
receive the supplied credentials. This is not protection against a malicious
authorized website, arbitrary transformed echoes, browser/OS traces or secure
memory erasure. Normal sessions without credentials retain all existing tools.

| Requirement / source | Runnable check | Explicit pass criterion | Status |
| --- | --- | --- | --- |
| Provided values outside model (user task; existing hidden-key input convention) | tests/test_browser_credentials.py; CLI checks in tests/test_browser_login.py | Hidden username/password prompts preserve exact spaces; fail if secure terminal input is unavailable; no secret argv/env/file; only alias/origin in listing and representations | Pass:78 credential unit checks plus CLI/real integration checks |
| Exact origin and suitable controls (credential recipient invariant) | Credential unit checks and real Chromium tests/test_browser_login.py | Wrong scheme/host/port, cross-origin frame/form action (including base URLs and submit overrides), GET form, ambiguous/hidden/disabled/read-only/non-password field rejected before any secret insertion; no partial fill or fallback selector | Pass: real Chromium rejection cases plus exact-origin units and top-document CSS-only API review |
| Private fill is actual UI login, not HTTP shortcut (user task) | Real local HTTP login fixture with Browser/MCP | Exact provided values reach POST through the selected form; session cookie grants protected page; model-selected submit and independent authenticated state confirm it | Verified in trials01/02; exactly1 accepted POST/session/protected read each |
| Privacy boundaries (existing local-only design and supplied-secret risk) | Real echo/error/snapshot tests plus provider-history scans | No supplied plaintext/JSON/URL-escaped values in returned model inputs, transcript, printed errors or remaining textual artifacts; dangerous tools rejected before dispatch; binary observations not returned | Pass within declared codec/trust scope; trial02 filled-form snapshot redacts both fields; zero in-process exposure/artifact hits; independent-rescan limit below |
| Wrong credentials and session isolation (login correctness) | Real fixture rejection and new Browser | Wrong password gives visible rejection and no authenticated session; fresh browser has no inherited cookie; fill receipt never claims authentication | Pass in real Chromium component checks and independent HTTP fixture checks |
| Compatibility (existing browser/API-key contracts) | Existing browser, MCP, CLI and tests/test_key_security.py/test_setup.py gates | No-credential tool roster/exports/isolation unchanged; provider vault behavior unchanged |915-check broader gate plus final196 affected checks; see revision scope below |
| Prompt-only local model outcome (prior user constraint) | New bounded experiments.browser_login_probe after checks | One task prompt plus preprovided credentials; frozen source; local9B chooses fields, submits, observes protected data and issues genuine accurate final; independent post-stop audit, no live feedback | Verified trial02 on final runtime; all6 frozen hashes match audit |

The fixture must never display its correct credentials or include them in a
model prompt. Server checks of actual POST/session state happen only after the
actor stops. MFA/CAPTCHA, third-party SSO/iframes, persistent cookies and password
manager storage are outside this initial ordinary-form capability.

## Review and baseline evidence

Before integration, all15 new login/CLI checks failed because credential
provisioning, the private fill API and CLI flag did not exist. The credential
module initially failed import; its URL-escaping regression later failed before
adding slash-preserving quote variants. The probe's four adapter/post-close
logging regressions failed before repair. These baselines preceded any model run.

Initial real integration produced14passes/1failure: the independent test server
omitted a UTF-8 charset, so Chromium correctly HTML-entity-encoded an otherwise
unrepresentable Unicode password during form submission. The fixture now
declares UTF-8 in HTTP and HTML; the expected exact POST values were retained.
An earlier focused command ran97checks with warnings treated as errors in44.47s,
including17actual-browser/privacy/CLI checks,67credential-unit checks and13probe
checks. No skips or warnings.

The Browser snapshots the provided bundle at construction, so caller mutations
cannot change an active origin binding or weaken its UI-only policy. Its own
copy is cleared on close; CLI-owned values are cleared in the command's final
cleanup. Values are never persisted as a password manager entry.

Redaction is deliberately conservative, including short values. Very short or
commonly occurring usernames/passwords can mask unrelated text or trigger the
model-output refusal guard. Short-value redaction tests establish fail-closed
privacy handling, not general model usability with one-character credentials.
Literal checks cannot distinguish coincidental public text from a secret with
the same spelling. The scoped model test uses independently randomized values.

Fill receipt booleans mean the helper filled the fields and neither requested
submission nor verified authentication. They are not a measured assertion that
page JavaScript did not auto-submit, or that no existing session was present.
Only subsequent protected UI and server evidence establish the tested login.

## Navigation guard follow-up

The completed first model trial passed in15.84seconds with one self-corrected
selector rejection. Post-run source review found that pinned MCP navigation
accepts `javascript:` and `data:` URLs: hiding browser_evaluate alone therefore
does not enforce the intended UI-only credential profile.

| Requirement / source | Runnable check | Pass criterion | Status |
| --- | --- | --- | --- |
| Navigation cannot become an arbitrary script/export path (declared credential profile; pinned checkUrlAndNavigate/checkUrlAllowed source) | tests/test_browser_login.py navigation dispatch checks | browser_navigate and browser_tabs URLs accept only absolute HTTP(S), no userinfo/control characters; script/data/file/about URLs reject before MCP; ordinary HTTP(S) remains usable |14 regressions failed before guard; final196-check gate passed |

Normal sessions retain their existing navigation behavior. Trial01 and its
independent audit were preserved. A fresh trial02 passed after the guard with
the same task and no corrective help.

## Accessibility normalization and final checks

Real Chromium snapshots initially exposed whitespace-trimmed credentials.
After reproducing that failure, separate checks exposed collapsed interior
spaces and removed zero-width spaces/soft hyphens. The pinned runtime's
`coreBundle.js` normalizeWhiteSpace removes U+200B/U+00AD, trims ECMAScript
whitespace, then collapses its runs to a single space. Python's whitespace
class differs: mixed U+0085/U+001C–1F cases failed independent Node review.
Both the backend redactor and independent collector now include the exact
ECMAScript-rendered form and its escaped variants. Originals are still used
for filling. Empty normalized forms never become matching patterns.

The actual Chromium regression uses five independently specified displayed
values: trimming, interior-space collapse, zero-width/soft-hyphen/BOM handling,
and both Python-only whitespace boundary cases. Each relevant leak was
reproduced before repair. Independent Node review confirms the exact codec.

The earlier broader gate passed **915 checks in132.01s**, exit0, before the
final exact-codec/navigation changes. Its unchanged browser-lab, memory, JSON,
MCP, CLI, key-vault and setup checks remain applicable. All affected credential
checks and browser default/transport/integration behavior were rerun after the
last production change:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_login.py tests/test_browser_credentials.py tests/test_browser_login_probe.py tests/test_browser.py tests/test_browser_transport.py tests/test_browser_integration.py --tb=short -W error
```

**196 passed in68.05s**, exit0, no skips or warnings. This includes36login/
privacy/CLI cases,78credential-unit cases,22probe checks and60existing browser
checks. Output: `C:\Users\reese\outputs\ledger-login-navigation-gate-20261103.txt`.
The broader intermediate output is `ledger-login-final-gate-20261103.txt` in
that same directory. No runtime or test files changed after the final196gate.

## Actual prompt-only outcome

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_login_probe --output 'C:\Users\reese\outputs\ledger-browser-login-probe-20261103-02'
```

**Verified for the bounded ordinary-form workflow.** The installed local
`qwen3.5-9b-uncensored:latest`9B Q4_K_M model used native tools/auto thinking,
temperature0.6/top_p0.95/top_k20/min_p0,32768context/8192output. Its only task
prompt supplied the local page URL and alias `login`, never credential values.
The fixture did not display the credentials. A production private-fill tool
received model-chosen CSS selectors; the model separately selected submission.

| Trial | Runtime | Decisions/tools | Result |
| --- | --- | --- | --- |
|01, before navigation guard |15.84s|8/7|Verified login; recovered from using refs instead of CSS for private fill |
|02, final runtime |14.26s|8/7|Verified login; recovered from two click-target errors without help |

Trial02 created exactly one accepted POST, one HttpOnly-cookie session and one
protected read. Username/password matches were checked privately by the server;
the actual values were not saved. The model's filled-form snapshot has both
values redacted. It read `ACCOUNT-9DD1DFC584B4F408` from the authenticated page
and returned an accurate genuine final. All seven dispatches exactly match
native model calls. No live corrective messages, automatic submit, completion
callback, provider fallback or source edits occurred. All six frozen hashes
match the audited source, and PID43788 has ended.

The reviewed in-process scanner recorded zero preclean secret exposures,
provider blocks, scratch hits or persisted-secret files. Because randomized
credential values were never persisted, an independent post-run search for
their unknown originals is impossible; the privacy finding relies on that
independently tested scanner plus source/history/artifact review. It is not a
claim about arbitrary transformed echoes or malicious destination websites.

Independent audits and original evidence remain under
`C:\Users\reese\outputs\ledger-browser-login-probe-20261103-01` and `...-02`.
The local fixture is closed. No inference/test job remains running. This proves
the tested ordinary login, not every site's SSO/MFA/CAPTCHA flow.

Later normal-chat integration extended private fill targets to current snapshot
references as well as unique selectors, with native identity binding and final
marker anchoring. The earlier trials above retain their original source and
CSS-based evidence. Current-reference checks and fresh chat outcomes are in
`docs/browser-chat-verification.md`; the login guard requirements were retained.
