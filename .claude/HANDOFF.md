# 1. Goal

Finish Ledger Remote: a polished mobile/desktop remote-control UI on the user's Linode, controlling the Windows desktop and browser through local uncensored Ollama models, with privacy, explicit input approvals, durable tasks and intelligent small-context handling. Done means the live authenticated UI can reach the real local agent, show a real screenshot, run a controlled approved task, pause/cancel/resume without losing work or repeating uncertain input, and all material security/acceptance checks pass. User explicitly authorized implementation and deployment; do not ask again. Merge to main/master still requires the user's verdict under their worktree rule.

NOT DONE. UI/relay deployed; desktop agent deliberately NOT activated because review found worker-control blockers. This long session is ending under the user's handoff habit, not claiming complete.

Project main: C:/Users/reese/gats-coder (substantial pre-existing uncommitted work; leave intact).
Task worktree: C:/Users/reese/gats-coder/.claude/worktrees/ledger-remote-control
Branch: feature/ledger-remote-control (purpose set). Baseline ff8fdb6 snapshots current main Ledger/browser/tests/docs into isolated checkout without modifying main. Implementation 7e85d01 committed. No merge or Git push.

# 2. Files changed

- ledger/browser.py: optional small-model output cap/headroom, typed output-limit stop, retained pending task, context_status and explicit resume.
- ledger/browser_budget.py: reserve room for observations to checkpoint earlier; fixed32768 context unchanged.
- ledger/browser_chat.py: actor profile settings and pause/resume API.
- tests/test_browser_small_context.py:18 regression checks including current installed41-tool browser menu.
- docs/browser-small-context-verification.md: measured cause, matrix, commands and limits.
- ledger/remote_protocol.py: AES-GCM envelopes with identity AAD; DPAPI config; encrypted SQLite job/outbox store; restart marks in-flight tasks paused.
- ledger/remote_agent.py: outbound HTTPS relay worker, durable receipts, approvals, guarded BrowserChat, bounded screenshot desktop loop, encrypted writeahead action records. STILL HAS BLOCKERS BELOW.
- ledger/remote_desktop.py: Windows screenshot/input adapter with observation IDs, foreground/focus/geometry/pixel validation and per-character focus checks. NOT live-input verified.
- ledger/remote_pair.py: prints controller pairing code only in local user terminal.
- remote/app/main.py: FastAPI opaque encrypted mailbox, independent role hashes, origin guards, durable leases/tombstones, bounds, static UI and security headers.
- remote/app/static/{index.html,styles.css,app.js,protocol.js,favicon.svg}: polished charcoal/jade responsive UI, pairing, WebCrypto, encrypted tasks/events, approvals, screenshot/context panels, pause/resume/cancel, lock.
- remote/requirements.txt: pinned server dependencies.
- remote/provision.py: creates independent ledger service/config, DPAPI-seals local secrets; sends only role hashes/public config to Linode hostd via SSH stdin. Already run successfully; reuses existing secrets.
- remote/register-agent.ps1: limited interactive-user scheduled task installer. NOT RUN.
- tests/test_remote_agent.py:10 unit checks (encryption, durable receipt, ACK loss, approval cancel, stale desktop target).
- tests/test_remote_relay.py:27 real ASGI/SQLite auth, role, lease, idempotency, expiry, size, security-header tests.
- tests/test_remote_ui.mjs:3 Node/real Chromium tests against a mock encrypted relay, includes mobile UI and crypto.
- docs/remote-control-verification.md: root matrix/current partial verification and activation blockers.
- C:/Users/reese/.ledger/remote/config.dpapi: sealed local agent/controller tokens and encryption key; NEVER print decrypted config or pairing code to tool output.
- C:/Users/reese/outputs/ledger-remote-test-deps: local test-only FastAPI/httpx dependencies; set PYTHONPATH to this for relay tests.
- C:/Users/reese/outputs/ledger-remote-ui/: saved desktop-unpaired.png, mobile-unpaired.png and desktop-connected-fixture.png (last is simulated).
- Main and worktree .claude/HANDOFF.md: this current task handoff.

# 3. Decisions and why

- User requested Linode explicitly, so used existing teqri-cloud deployment workflow rather than Sites hosting. Read Sites + verify-engineering skills; local preview reference. Sites design and verification guidance applied.
- Existing Claude RC is C:/Users/reese/rc-launcher, host rc.66-175-212-149.sslip.io. DO NOT print DAILY.md: contains a live bearer bookmark token. Do not modify existing rc service.
- New production URL: https://ledger.66-175-212-149.sslip.io . Linode66.175.212.149. Release122 at /srv/teqri/sites/ledger/releases/20261107232717. All four delivered HTML/JS/CSS asset hashes match final worktree. Root/assets/health200, anonymous/api/status401, authenticated status reports agent_online:false,last_seen:null,queued:0. CSP present.
- SSH available: C:/Windows/System32/OpenSSH/ssh.exe -i C:/Users/reese/teqri-cloud/.local/ssh/teqri_cloud -o BatchMode=yes root@66.175.212.149 . Never print key.
- Deploy from C:/Users/reese/teqri-cloud using Git Bash scripts/deploy-ssh.sh --site ledger --repo /c/Users/reese/gats-coder/.claude/worktrees/ledger-remote-control/remote --kind service --svc-app app.main:app .
- Persistent server DB /srv/teqri/sites/ledger/data/remote.sqlite3; inside service writable directory. env: LEDGER_REMOTE_DB, LEDGER_PUBLIC_ORIGIN, LEDGER_CONTROL_TOKEN_SHA256, LEDGER_AGENT_TOKEN_SHA256. hostd PUT /sites/ledger/env replaces full env, so merge first (provision.py does).
- No inbound Windows port. Commands/events AES-GCM; identity AAD is command id for commands, event_id for events; independent bearer tokens by role. Relay only sees ciphertext/metadata. Browser key stays sessionStorage; fragment stripped; lock clears. Self-hosted JS delivery remains a trust boundary (not protection from a compromised server that rewrites JS).
- Agent receipt dispatch claim is durable BEFORE relay ACK; lost ACK response cannot strand a command the server already marked acknowledged. External GUI actions cannot be exactly-once; writeahead uncertain action markers must be preserved and surfaced.
- Actual41-tool JSON menu initial estimate33102 >32768 including reserves; old tests used28 tools. Small profile: thinking=False, output_tokens=2048, context_headroom=2048, json_tools=True. All declarations retained, context not silently enlarged.
- BrowserChat args actor_thinking=False, actor_json_tools=True, actor_output_tokens=2048, actor_context_headroom=2048, completion_protocol='task_finish-v1', pause_on_output_limit=True. context_status and resume preserve pending prompt/history/budgets/pins. Exhausted recovery/provider rejection is not magically reset; durable remote store separately preserves the task.
- Native first-menu admission already worked, so native TextFree failure not causally explained by41-toolJSON issue. Large screenshots remain conservatively charged; desktop adapter bounds actual JPEG to ~20KB and actual image dimensions.
- Remote UI honest offline until agent starts. Do not activate/register worker merely because tests below pass; blockers remain.
- Worktree inventory already asked user about4 old flagged worktrees earlier in thread; no verdict, no cleanup. ledger-control directory is unrelated old game watchdogs.
- Separate prior TextFree QR helper may still run: C:/Users/reese/outputs/ledger_textfree_qr_terminal.py in visible terminal. Don't kill it or unrelated existing Ledger terminal. No real messages sent in this session.

# 4. Approaches that failed and why

- Ordinary Ledger CLI TextFree login repeatedly hit context limit; desktop UI helper native pipe is unavailable. Browser API direct QR helper was used, not autonomous model success.
- Initial worker emitted unsolicited status with unknown random command id; relay rejected404 and outbox blocked polling. Fixed by emitting status only on accepted command.
- Initial worker persisted then ACKed then dispatched only fresh receipts; lost ACK stranded work. Fixed dispatch/claim BEFORE ACK and regression.
- Initial worker incorrectly promoted blocked/incomplete/free-text finals to completed. Browser blocked/incomplete stays paused; desktop model final stays paused for review.
- Initial HWND-only target binding missed same-window layout/focus changes. Added strict focus+geometry+pixels and per-character focus checks. Whole-screen fingerprint may reject caret/clock/animation; usability not verified, don't simply remove protection.
- Initial UI was deployed before final app.js fixes. Redeployed release122; all assets now hash-match.
- Pending blocker: BrowserAgent._run_request catches Exception from browser.call. Current Cancelled(Exception), approval denied RuntimeError and timeout RuntimeError get swallowed into TOOL ERROR, permitting model continuation or task_finish after cancellation. Need explicit host-control propagation outside ordinary tool errors, and check cancellation after model returns/before completion.
- Pending blocker: GuardedBrowser writeahead exists but a mutating tool failure can still be turned into an ordinary tool error, permitting later input to overwrite unknown outcome marker. Stop and preserve uncertainty.
- Browser resume branch now uses context_status.can_resume; otherwise explicit restart includes recent saved receipts/uncertain marker. Needs integration tests.
- No real worker-to-relay integration, live native input, or live local-model remote task acceptance has passed. Unit/mock results are not those checks.

# 5. Exact next step

1. Run wt.ps1 gats-coder, enter the existing ledger-remote-control worktree, read docs/remote-control-verification.md and relevant code. Fix host cancellation/pause propagation first. Add tests that BrowserAgent cannot swallow cancellation/approval denial/timeout, cannot report completed after cancel, and stops on uncertain mutation. A dedicated host signal outside Exception (with BrowserChat propagation handled) is one option; don't weaken normal tool-error recovery.
2. Add encrypted writeahead crash-boundary tests and real Worker<->ASGI relay integration for ACK response loss, event retries, duplicate IDs, cancel/approval, paused resume and restart uncertainty. Preserve original task/receipts.
3. Exercise native Windows adapter on a controlled test fixture (e.g. a new Notepad/test app with harmless text); verify focus changes, observation expiry, geometry changes and typed-input interruption. Current strict whole-screen fingerprint likely needs target-scoped observations; keep equivalent stale-control guarantees. User authorized implementation/testing, but avoid typing into arbitrary existing apps.
4. Complete worker status/context event mapping, browser screenshot delivery, honest completion state and any remaining task-state gaps revealed by real tests. Package dependencies as appropriate; current prototype relies on miniconda3 cryptography/Pillow.
5. After gates pass, copy final Ledger runtime into ~/.ledger/remote/runtime (no worktree-dependent scheduled-task path), register remote/register-agent.ps1, verify real encrypted observe roundtrip and approved harmless local-model task from actual remote UI. Keep secrets in DPAPI and provide pairing through local terminal; do not print them to chat/tool logs. Worker was NOT installed/started before handoff.
6. Deploy any changed server/UI via existing script; verify HTTPS/auth/assets again. Give user URL and local pairing instructions; declare remaining limits honestly. Do not merge until user verdict. Then safe wt.ps1 -Remove and git branch -d only after merge, per user rules.

# 6. Test command and current result

Working directory for all checks:
C:/Users/reese/gats-coder/.claude/worktrees/ledger-remote-control

PowerShell:
$env:PYTHONPATH = 'C:/Users/reese/outputs/ledger-remote-test-deps'
& C:/Users/reese/miniconda3/python.exe -B -m pytest tests/test_remote_agent.py tests/test_remote_relay.py tests/test_browser_small_context.py -q --tb=short -W error
node --test tests/test_remote_ui.mjs

Current evidence:
- Final remote agent + relay:37 passed in2.50s, no warnings/skips, after final root source edits.
- Final focused small-context:18 passed. Main context247 and supplemental350 passed (overlap; do not add counts as unique tests). Full commands in docs/browser-small-context-verification.md.
- Final UI3 passed, real Chromium against mock encrypted relay. No test console errors or mobile overflow.
- git diff --check passed before commit.
- Live release122 HTTPS/auth/asset hashes passed; local agent offline.
These commands prove their scoped contracts only. DONE also requires the new host-cancel/crash integration gates and live desktop/remote acceptance described above; those are currently NOT RUN/NOT IMPLEMENTED. Overall task remains PARTIALLY VERIFIED and unfinished.

