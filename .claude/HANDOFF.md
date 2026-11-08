# 1. Goal

Finish Ledger Remote: polished Linode UI, private Windows browser/desktop control with local uncensored models, retained requests and bounded context. User authorized build, deployment, activation and controlled tests. Merge still requires the user's verdict.

NOT DONE. Production UI, encrypted observation, browser model task and real desktop typing work. Required multi-step desktop acceptance (type exact random text, then ENTER once in an owned fixture) FAILS: the current model repeats typing rather than advancing. Duplicate proposals were denied. Do not call overall remote desktop capability verified. End this long session under the user's handoff habit; continue clean.

Main: C:/Users/reese/gats-coder (substantial pre-existing uncommitted work; leave intact).
Worktree: C:/Users/reese/gats-coder/.claude/worktrees/ledger-remote-control
Branch: feature/ledger-remote-control (purpose set). Run ~/bin/wt.ps1 gats-coder; resume this feature. Four older flagged worktrees were already asked about, no verdict. Never bare worktree remove.

UI https://ledger.66-175-212-149.sslip.io is deployed release125. LedgerRemoteAgent scheduled task is installed/running, limited interactive user, outbound HTTPS only. Runtime ~/.ledger/remote/runtime/ledger is independent of worktree; all63 Python files hash-matched final source. Source edits do not update runtime automatically.

`ledger-remote` launcher is installed at C:/Users/reese/bin/ledger-remote.ps1. It opens a separate100x54 Windows Terminal with private QR + copy code. Opened for the user at handoff. `ledger-remote -Stop` stops worker. NEVER screenshot that terminal or print pairing material.

# 2. Files changed

- ledger/browser.py: bounded small-model profile; host control/review; identical empty-read reminder3/pause6; labelled user-role host notices compatible with installed Qwen.
- ledger/browser_chat.py: retained host pause/resume/review API.
- ledger/remote_agent.py: durable claim before ACK; approval/cancellation/uncertainty boundaries; browser guarded calls; desktop task_finish-v1; exact bounded executed dialogue replay; narrow preapproval pixel-stale refresh.
- ledger/remote_desktop.py: foreground primary-display adapter, target pixel/focus/PID/control/geometry guards, native caret masking, per-character focus checks; typed StaleDesktopObservation for same-size pixel mismatch only.
- ledger/remote_protocol.py: encrypted receipt/outbox and interrupted cancellation handling.
- ledger/remote_pair.py: interactive-only private QR; ANSI half blocks and fallback; refuses redirected output before reading secrets.
- pyproject.toml: remote extras Pillow>=12.2, cryptography>=45, qrcode>=8.2,<9 (installed12.2/45.0.3/8.2).
- remote/app/static/app.js,index.html,protocol.js,styles.css: responsive charcoal/jade UI, actual context telemetry, model-report labels, encrypted JPEG, review state including explicit false.
- remote/README.md and docs/remote-control-verification.md: operation, limits, exact tests and preserved failed acceptance.
- remote/launch.ps1: installed private pairing launcher.
- remote/verify_live.py: actual encrypted observe or --browser random-heading loopback acceptance; approves only exact owned navigation, no private artifacts.
- remote/verify_desktop_live.py: strict actual model/relay/native fixture verifier; exact text plus1 Enter; denies duplicate/unrelated input; cancels test before closing fixture.
- tools/remote_desktop_fixture.py: owned Tk/Win32 EDIT test window, actual field/Enter counters; never outside-window keys.
- tests/test_browser_host_control.py, test_browser_repeated_read.py: host control, review, bounded repetition, pin/budget preservation.
- tests/test_remote_agent.py, test_remote_integration.py, test_remote_desktop.py, test_remote_desktop_context.py, test_remote_desktop_terminal.py, test_remote_desktop_stale.py, test_remote_pair.py, test_remote_ui.mjs: meaningful native/HTTP/UI/context/QR regressions.
- .claude/TODO.md: merge verdict and longer-term controls/credential recovery backlog.
- Main/worktree .claude/HANDOFF.md: this current task, replacing stale inactive-worker handoff.

# 3. Decisions and why

- Skills already read: verify-engineering; Sites design guidance (user Linode preference overrides Sites hosting); computer-use guidance. Own application fixtures exercise actual adapter code; native CUA pipe was unavailable earlier.
- Config ~/.ledger/remote/config.dpapi contains sealed tokens/key. NEVER print decrypted config/code. data_dir is ~/.ledger/remote/data. Inspect live SQLite with mode=ro; constructing Store changes in-flight states.
- AES-GCM command/event identity AAD, independent controller/agent bearer roles (server hashes), browser sessionStorage keys cleared by Lock, fragment immediately scrubbed. Self-hosted JS remains trusted: no protection claimed against malicious replacement. Local job/outbox encrypted, metadata visible; ordinary browser notebooks/exports not covered by that encryption.
- Server: C:/Users/reese/teqri-cloud, Git Bash scripts/deploy-ssh.sh --site ledger --repo /c/Users/reese/gats-coder/.claude/worktrees/ledger-remote-control/remote --kind service --svc-app app.main:app. Release125 /srv/teqri/sites/ledger/releases/20261108000051; DB /srv/teqri/sites/ledger/data/remote.sqlite3. All5 assets hash-match; HTTPS health200, anonymous status401, agent online.
- SSH C:/Windows/System32/OpenSSH/ssh.exe -i C:/Users/reese/teqri-cloud/.local/ssh/teqri_cloud -o BatchMode=yes root@66.175.212.149. Never print key. hostd env PUT replaces map; provision.py merges existing values.
- Existing C:/Users/reese/rc-launcher untouched. Do NOT print DAILY.md (live bearer bookmark). Existing Ledger terminal / prior TextFree QR helper C:/Users/reese/outputs/ledger_textfree_qr_terminal.py are separate; do not kill them. No real messages to reps sent.
- Local qwen3.5-9b-uncensored:latest, thinking=False, JSON tools, fixed32768 context, output2048, recovery/observation reserves2048. Current41-tool browser startup previously estimated33102 with output8192; explicit small profile fixes admission without deleting schemas/enlarging cap. Native first-menu admission already worked, so not every previous TextFree stop is explained by this.
- Browser resume preserves task/provider budgets/pins. Desktop replaces screenshot context with explicit new_context_epoch, retaining calibration. It keeps original request once, latest screenshot only, last6 ACTUAL executed assistant/tool pairs stored in encrypted receipts; metadata strips duplicate replay fields. Older receipts use task_history. Legacy receipts do not become invented assistant calls.
- Desktop uses registered task_finish-v1; no legacy answer branch. All terminal statuses remain PAUSED model reports, not verified completion. Actual input receipts and model reports are separate.
- ONLY typed pixel-stale from validate BEFORE approval/writeahead may reobserve twice; third pauses stale_observation. Feedback explicitly says prior proposal NOT dispatched/no approval. Focus/size/geometry/expiry failures do not retry. Exceptions inside act AFTER writeahead remain uncertain with pending marker, never auto-replayed.
- Explicit uncertain review preserves unknown prior outcome. Cancelled uncertain tasks cannot resume. Cancellation waits for in-flight inference/native call but prevents subsequent input/completion.
- Restart race: Stop-ScheduledTask may say Ready before old process releases singleton. Wait until no pythonw.exe command line contains ledger.remote_agent, copy changed modules, start task, check Running after2s and start again if needed. Never interrupt active user tasks; inspect safe metadata first.

# 4. Approaches that failed and why

- Browser3fd579ec visited/read correct heading then looped98 empty work_read calls to100 allowance (~24k/32k, not context exhaustion). Added short-task guidance and bounded repeated-read guard; task/evidence retained.
- Browser94a3286c got OllamaHTTP500 because Jinja rejects midstream system messages. Both host notices now labelled user-role JSON. Actual model synthetic notice checks passed. Final production browser b06221e7-de83-4992-95f4-8d0e0957b7d0 PASSED actual fixture GET, exact random heading report and decoded screenshot.
- Desktop6469d2b2 fabricated completion with no tools;04f17b60 returned a plan with no tools despite prose changes. Legacy answer branch was the interface defect. task_finish-v1 removes it; don't keep adding prose blindly.
- Desktop1785987e actually typed exact text, then requested duplicate typing, denied; Enter0. Exact dialogue replay was added.
- Desktop0b2f9074 typed correctly and advanced but preapproval target pixels changed, no second approval. Possible post-input painting race, not conclusively proven. Typed bounded read-only refresh added while preserving pixel guard.
- FINAL693c137e-c1f1-4575-8689-7eb4e87e09ff still requested duplicate typing after exact first input; denied, Enter0, lower field empty. Full acceptance FAILED. Test cancelled, fixture closed, evidence retained. No further retries.
- One preflight could not retain fixture focus; no task/input submitted. Harness retries only own-window focus up to3 times while retaining exact foreground/PID checks.
- Whole-primary-display screenshot is bounded512x288. Tiny text readability may be a remaining grounding issue; this is a hypothesis, not established cause. Do not weaken assertions or guards to get a pass.

# 5. Exact next step

Read handoff, run wt.ps1 gats-coder, resume feature/ledger-remote-control. Do not recreate/deploy everything or rerun failing model task without a concrete hypothesis.

Diagnose the actual two-step continuation: inspect the encrypted owned-fixture693c137e model_decision/tool_result receipts, keeping config only in memory. Capture a synthetic OWNED-fixture prepared LocalOllama request with image bytes omitted (hash/dimensions only), exact nonsecret tool history and schema. Compare rendered history/current observation to original task. Determine whether repetition is transport/grounding or current model behavior. Evaluate one evidence-backed fix (e.g. usable foreground observation or supported reasoning profile) without losing task/receipts, increasing cap, or relaxing input approval/guards. Never approve duplicate input or call partial typing full success.

Run affected regressions; copy changed modules to installed runtime and restart only after old process exits. Then run python -B remote/verify_desktop_live.py ONCE: exact fresh marker in upper field, lower empty, exactly1 Enter, one approved type and one approved Enter. Paused terminal report is expected. If it passes, update docs, delete handoffs, commit and deliver for verdict. No merge without verdict. Private QR terminal is already open; do not screenshot or print it.

# 6. Test command and current result

Workdir C:/Users/reese/gats-coder/.claude/worktrees/ledger-remote-control
Python C:/Users/reese/miniconda3/python.exe. For HTTP integration set PYTHONPATH=C:/Users/reese/outputs/ledger-remote-test-deps.

Required live acceptance: python -B remote/verify_desktop_live.py -> FAILED final693c137e: actual correct typing, duplicate denied, Enter0. This is unfinished.
python -B remote/verify_live.py --browser -> PASS finalb06221e7 real local model/deployed relay/owned page. Observe + independent production pairedUI observe PASS: exact encrypted JPEG512x288 displayed, zero page errors, no private artifacts.

Final software gate:
python -B -m pytest tests/test_remote_agent.py tests/test_remote_integration.py tests/test_remote_relay.py tests/test_remote_desktop_context.py tests/test_remote_desktop_terminal.py tests/test_remote_desktop_stale.py tests/test_browser_json_replay.py -q --tb=short -W error
Result96 passed22.67s, no skips/warnings.

python -B -m pytest tests/test_remote_desktop.py -q --tb=short -W error ->8 passed9.78s (7 real native fixture checks+1 display-size unit).
python -B -m pytest tests/test_remote_pair.py -q --tb=short -W error ->8 passed, independent synthetic QR decode/console restore.
node --test tests/test_remote_ui.mjs ->5 passed31.8s, real Chromium/HTTP ASGI/SQLite encrypted roundtrip.

Browser gate:
python -B -m pytest tests/test_browser_repeated_read.py tests/test_browser_host_control.py tests/test_browser_small_context.py tests/test_browser_context.py tests/test_browser_pinned_source_contract.py tests/test_browser_source_controller.py tests/test_browser_terminal_protocol.py tests/test_browser_json_replay.py tests/test_browser_work_references.py -q --tb=short -W error
Result288 passed19.66s. Counts overlap; don't sum as unique coverage. Historical247/350 scopes documented separately. git diff --check passes.

Conclusion: FAILED verification for reliable multi-step desktop acceptance. Scoped transport/browser/native-input/software checks above passed. Leave deployment active for user's testing; preserve evidence and branch, no merge.