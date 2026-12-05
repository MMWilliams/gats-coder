# Goal

Finish Reese's local randomized browser practice lab: app plus local model
actually completing graded form/chat/lookup tasks, then continuous practice
with local memory and stop controls. App is implemented. Latest user request
"Run the web suite tests" is DONE: 160 Python tests, real Chromium suite and JS
syntax all passed. Live-model acceptance remains incomplete; do not claim it
passed or that practice updates model weights.

# Files changed

- experiments/browser_lab/server.py, scenarios.py, __init__.py: local HTTP/SQLite, six tasks, private grader, authentication, worker controller.
- experiments/browser_lab/static/index.html, app.js, style.css: randomized accessible arena and operator dashboard.
- experiments/browser_lab/runner.py: local 9B UI worker, fixed DOM observation, per-contact memory, isolated grading supervisor.
- experiments/browser_lab/check_ui.py and CONTRACT.md: real-browser suite and interface contract.
- tests/test_browser_lab_backend.py and test_browser_lab_runner.py: lab boundaries, persistence, auth, real HTTP and OS-lock controller checks.
- docs/browser-lab.md, browser-lab-verification.md, README.md: usage and evidence.
- docs/browser-spreadsheet-state.md: older unfinished spreadsheet handoff archived; backlog in TODO.md.
- experiments/audit_speed_go.py, tests/test_browser_speed_go.py, docs/speed-go-verification.md: completed Go audit.
- Earlier browser/chess/Go changes remain uncommitted. Preserve unrelated worktrees/hardbench files.

# Decisions and why

- Repo C:\Users\reese\gats-coder. Live Python C:\Users\reese\.ledger\venv\Scripts\python.exe; tests C:\Users\reese\miniconda3\python.exe.
- Server running http://127.0.0.1:8877 under unified exec session84336. Keep it running for the worker.
- Current worker started rounds=6 with qwen3.5-9b-uncensored:latest. Read current status first; it may have advanced/completed since this handoff.
- Last status: round-6426a717fa63, step40, completed0/passed0, PID44432. Output C:\Users\reese\.ledger\browser-lab\runs\20261102-164750-321257. Windows launcher PID differs.
- Local Ollama only; think=true, single JSON action, 16k context/4096 output. No cloud fallback.
- Worker exposes click/type/select/remember/recall/observe/reload only. Fixed observer reads visible DOM; normal Playwright inputs write. Supervisor alone grades and advances rounds; no answer key supplied.
- Observed chats now cached exactly per handle across navigation and saved in memory.sqlite3. Native validation messages included. Memory facts require quotes from current visible contact.
- Controller OS lock/PID recovery, stop/start and disabled New round while running tested. Stop finishes current action.
- Earlier 10 chess and Go tasks COMPLETE: chess outputs C:\Users\reese\outputs\ledger-speed-chess-20261102-ten; Go outputs C:\Users\reese\outputs\ledger-speed-go-20261102-game1. Do not rerun.
- No commit/push/deploy. All lab people/accounts synthetic.

# Approaches that failed and why

- 8B repeatedly clicked text fields without typing. Explicit type example + validation fixed login, but then it invented an ID without saving. Failed runs retained.
- 9B initially lost email between chat and form and used handle as email. Exact observed-chat cache plus native validity messages fixed that: latest run saved the exact correct record.
- Remaining issue: 9B replies with internal item ID "notebook" instead of full visible name "Blue notebook", then repeats the same message. Grader correctly rejects correct_recipient_confirmation; other four checks pass. Never weaken full-name check or inject private answers.
- Done feedback contains only failed check names. Model currently repeats type/send before using done feedback.
- Run UI checker as module from repo. Direct script invocation failed package imports; -m succeeded.
- Full repository has preexisting collection/pyflakes failures documented in docs/browser-verification.md; scoped web suite is green, not entire repo.

# Exact next step

Read training-status.json and tail current actions.jsonl, then GET /api/grade.
Stop through POST /api/training/stop before changing runner code. Next concrete
fix to test: explicitly guide model to retain FULL visible product labels in
confirmation, plus observed no-progress/duplicate-send feedback so identical
messages cannot consume the budget. Keep data model-observed, never supply
expected values. Add focused checks for new boundaries and memory.history,
then fresh graded intake/lookup/routing runs. Only after genuine model passes
start continuous mode (rounds=0). Current bounded6 run can finish autonomously;
results remain local, including failures.

# Test command and current result

From repo:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_browser_lab_backend.py tests/test_browser_lab_runner.py tests/test_mcp_danger.py tests/test_mcp_actions.py tests/test_chat.py tests/test_cli.py --tb=short
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_web.py --tb=short
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.browser_lab.check_ui --headless --output '<new unused directory>'
node --check experiments/browser_lab/static/app.js
```

157 passed in72.84s +3 passed in0.12s; JS exit0; Chromium exit0, 28 actions,
all5 grader checks, seeds7/31/90, refresh persistence. Evidence:
C:\Users\reese\outputs\ledger-browser-lab-ui-suite-20261102-03.
Deterministic suite success is not model acceptance. Latest model round still
fails exact confirmation despite correctly saved form. See verification doc.
