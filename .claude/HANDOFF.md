# 1. Goal

Ledger Remote takes over the apartment search (~/apartment-search): a twice-daily Gmail sweep of StreetEasy alerts, agent-reply drafts and TextFree sends, all surfaced on the phone UI with every send approved there. Done = relay deployed, Gmail app password stored, TextFree signed into the persistent profile, jobs.json enabled, one real daily run delivered to the phone, and the four TextFree drafts sent through approved browser tasks with the results recorded. Merge still needs the user's verdict.

The older desktop goal remains unfinished: multi-step desktop acceptance FAILED (model repeats typing; run 693c137e). Browser mode is what the apartment work uses. See git history (commit ff69761 handoff) for the full desktop diagnosis plan.

Worktree C:/Users/reese/gats-coder/.claude/worktrees/ledger-remote-control, branch feature/ledger-remote-control. Main checkout has unrelated uncommitted work; leave it.

# 2. Files changed (commit 23b2514, plus README)

- remote/app/main.py: POST /api/agent/tasks (agent token) registers agent-started task ids so their events deliver; idempotent, payload NULL, state acked.
- ledger/remote_agent.py: outbox ingestion (notice/email/browser, file name -> uuid5 identity), proposed tasks (paused, reason 'proposed', first Start runs fresh), run_email (approval -> writeahead -> SMTP -> receipt), job runner (jobs.json, once per latest due slot, slot recorded atomically before run, failures -> notice), agent-task registration in tick, persistent browser profile, --sign-in URL.
- ledger/browser.py: Browser(profile=...) uses userDataDir; default stays --isolated (argv unchanged).
- ledger/mailbox.py: Gmail IMAP search/thread (read-only) and SMTP send; app password from credentials.get('gmail'); errors scrubbed.
- remote/app/static/app.js, protocol.js: Start button and 'Ready for your review' for proposed tasks.
- remote/launch.ps1 (installed to ~/bin/ledger-remote.ps1): -SignIn URL.
- remote/README.md: local jobs, drafts and sign-in section.
- tests/test_remote_outbox.py (7), tests/test_remote_relay.py (+1).
- Outside git: ~/apartment-search/tools/daily.py + tools/test_daily.py (see that project's HANDOFF).

# 3. Decisions and why

- User chose: Gmail via IMAP app password; draft + approve on phone for every send; persistent TextFree profile.
- StreetEasy returns 403 to automated Chromium (probed headless). Retrying headed was denied as bot-check circumvention; don't try again. Sweeps read StreetEasy alert emails only.
- Apartment logic lives in ~/apartment-search/tools/daily.py, not in Ledger; Ledger stays generic (jobs, outbox, mail, approvals).
- Registration endpoint instead of letting /api/events auto-create commands: keeps the existing unknown_command invariant.
- Runtime ~/.ledger/remote/runtime/ledger now has remote_agent.py, browser.py, mailbox.py from 23b2514 (hashes matched); worker restarted 2026-11-08 00:05 with no active task.

# 4. Approaches that failed

- deploy-ssh.sh from the agent session: denied by the auto-mode classifier (Production Deploy). The user must run it or allow it.
- Restarting the worker: Stop-ScheduledTask then an immediate Start-ScheduledTask left it stopped (state Ready, result 0; cause not established). A second Start worked. Confirm state Running and one pythonw remote_agent process.
- Delivery stall fixed in 43181c8 (installed in runtime 11-08, worker restarted): an HTTP rejection holds back only that task for 60 s; relay-wide failures (network, 401/403/408/429/502/503/504) still abort the tick.

# 5. Exact next step

1. Relay DEPLOYED 2026-11-08 by the user's first -Setup run (release 126; protocol.js has 'proposed'). That run then threw a 502 because the post-deploy check fired while the release booted; fixed in bd734ef (polls up to 3 min) and installed. Gmail app password STORED 11-08 (sealed in DPAPI, bound to imap/smtp.gmail.com; live IMAP login passed; pasted in chat, so it may be worth replacing later). User re-runs `ledger-remote -Setup` in their own PowerShell window: steps 1 and 2 report done, then TextFree sign-in in the persistent profile, first visible run of jobs.json.pending then enable, pairing QR. Agent sessions can't run it: the prompts are interactive.
0. -Setup finished 11-08 (TextFree profile exists, jobs.json on, sweep delivered, 5 tasks paused). E2E in progress: outbox item textfree-test-own-phone.json (job 39873a59-45ba-58fc-95e5-175c58d2c719, title 'TEST: text my own phone 267-331-0922') is waiting on the phone; user taps Start and approves the send. Then check the job state and that the text arrived. Assumed credit 650-680 (user typed 650-68-). The three real TextFree tasks stay unstarted until this passes. Second copy queued as textfree-test-own-phone-2.json (job c9ca04a3-6688-5622-b6cf-493eac738938, 'TEST 2'); the first never received a Start from the phone. User switched the model 11-08: worker config and daily.py default are now qwen3.8:27b (vision + tools, preflight passed), worker restarted; no run on it yet.
1b. Telnyx + RentCast requested 11-08 (user repeated it, so both are a go). `ledger-remote -Keys` opens each signup page and stores each key at a hidden prompt, skipping stored ones. No accounts or keys exist yet. After the user runs it: one RentCast call to test LES coverage (https://api.rentcast.io/v1/listings/rental/long-term, X-Api-Key header, 1 of 50 free calls), then build the once-a-day capped sweep and a Telnyx send kind with phone approval. Constraints in ~/apartment-search/.claude/TODO.md.
1c. E2E state 11-08 14:32, NO TEXT SENT. Driver (not committed): job tmp drive_test.mjs taps the top task in the live UI, approves only TextFree pages, the number, the exact body, one send; user authorized this for the own-phone test only. TEST 2 (old model): reached compose and entered the number, then reported 'not signed in', probably misled by the static tab title. TEST 3: browser_navigate failed because TEST 2's Chromium held the profile; fixed in 92a7271. TEST 4 (qwen3.8:27b, job 0d0037cf): navigate and wait approved, then paused with 'Local model returned a decision outside the declared JSON tool contract'; cause not diagnosed. Next: find why qwen3.8:27b's JSON decision was rejected, or ask the user about switching the browser actor back. After a pass, apply the 'ignore the tab title' wording to textfree() in ~/apartment-search/tools/daily.py; the three real tasks already queued carry the old wording and old unlabelled names. The phone feed mixes all tasks' messages, so selecting a task doesn't show only its text.
2. Then verify: https://ledger.66-175-212-149.sslip.io/protocol.js contains 'proposed'; the phone shows the sweep notice with contact sheet, reply notices and drafts, and four TextFree tasks (fewer if an agent already replied by email).
3. Attach mode (62a1214, user asked 11-08): `ledger browser --attach [URL]` drives a tab in the user's running Chrome via Playwright MCP extension mode. Needs the Playwright Extension (Chrome Web Store id mmlmfjhmonkocbjadbfplnigmagldckm), not installed yet. The `ledger` command loads ~/gats-coder (main checkout), so until merge run it from this worktree: `~/.ledger/venv/Scripts/python.exe -m ledger browser --attach mail.google.com`. Live takeover unverified (GAP). Phone (Ledger Remote) attach not built: it would need PLAYWRIGHT_MCP_EXTENSION_TOKEN to skip the at-PC approval; ask the user first.
Desktop browser checks 11-08 (98dee53): `ledger-remote -Open` pairs Chrome incognito (not run live; it would put the link on Chrome's argv in this session). Agent's own UI check, read-only: cd ~/.ledger/remote/runtime, python prints pairing_link(read_config(config.dpapi)) | node remote/smoke_ui.mjs <png>; passed live, 18 tasks = store rows of type task. NEVER print the link. Desktop snapshots in the UI can contain the pairing QR (they did once), so screenshots must mask #desktop-frame, as the script does. Gate 141 passed -W error. Task titles fixed for new outbox items only; TEST and TEST 2 still read 'Use TextFree...' and are the top two in the list.
Delivery checks 11-08: tests/test_remote_delivery.py 19 passed (19 fail on the pre-fix code); gate with attach and delivery files 131 passed -W error.
Attach checks 11-08: tests/test_browser_attach.py 7 passed -W error; real MCP 0.0.84 accepts the attach config (initialize + tools/list only); remote gate 105 passed; browser set 1827 passed, 5 failed: 4 pre-existing on HEAD (grammar_budget saved17 x2, work_integration x2) + test_browser_lab_directory actor_http flaky (WinError 10053, different param each run).
-Setup checks run 11-08: parse 0 errors (installed copy identical); live-relay hash compare reports stale now and current against its own bytes; jobs block runs a job once, enables byte-identical, skips on rerun, and keeps pending on a failing job; profile skip works. The deploy branch and the Gmail prompt weren't exercised (production and interactive).

# 6. Test commands and current result

Workdir = this worktree; Python C:/Users/reese/miniconda3/python.exe; HTTP tests need PYTHONPATH=C:/Users/reese/outputs/ledger-remote-test-deps.
- Remote gate + new: `python -B -m pytest tests/test_remote_outbox.py tests/test_remote_agent.py tests/test_remote_integration.py tests/test_remote_relay.py tests/test_remote_desktop_context.py tests/test_remote_desktop_terminal.py tests/test_remote_desktop_stale.py tests/test_browser_json_replay.py -q --tb=short -W error` -> 105 passed (baseline 96); length cap commit 7f4550f installed in runtime.
- `tests/test_remote_pair.py tests/test_remote_desktop.py` -> 16 passed. Browser gate (9 files from the old handoff) -> 288 passed. `node --test tests/test_remote_ui.mjs` -> 5 passed. git diff --check clean.
- Real Chromium profile persistence (job tmp profile_check.py): persistent readback true, isolated false.
- ~/apartment-search: `python -B -m pytest tools/test_daily.py -q -p no:cacheprovider` -> 4 passed. Independent matrix: 9 PASS, 4 GAP (gaps in .claude/TODO.md), 0 FAIL.
- Not yet verified live: Gmail SMTP send, TextFree. IMAP login verified 11-08; relay deployed (release 126).
