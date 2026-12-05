# Goal

Reese wants Ledger to control a browser with a small local uncensored model,
scrape/organize data privately, and demonstrate website -> browser spreadsheet
entry end to end. Done means: a local model browses Books to Scrape, extracts
all 20 first-page full titles, numeric GBP prices and availability, enters the
rows through the local Jspreadsheet UI, clicks import/sort/save, and all 60
saved cells match an independent parser in ascending price order. Then produce
the verified XLSX, document checks/limits, and leave usable installed commands.

NOT DONE. Browser integration works; public end-to-end model runs failed.
No verification.json or verified XLSX exists. Do not deliver failed CSVs as
correct results. This clean-session handoff follows Reese's explicit habit.
No subagents were used or authorized. No commit or push was made.

Later user request completed: "Play chess in the browser." Ledger's local 8B
model played all 45 White moves through a small chess adapter and real browser
drags, winning with 45. Qh4# against the public chessboard.js random computer.
See docs/browser-chess-verification.md and
C:\Users\reese\outputs\ledger-chess-20261102-game3 (PGN, screenshot, live
verification, independently checked artifacts). Do not rerun that completed
game as unfinished work. This handoff still tracks the earlier spreadsheet task.

# Files changed

- ledger/browser.py: new local Ollama browser loop, Playwright MCP lifecycle, DOM snapshots/metadata, dataset extraction/export/fill and CLI.
- ledger/cli.py: registers ledger browser beside existing commands.
- ledger/mcp.py: optional cwd/env, native call_result retaining images, startup/close process cleanup; legacy string interface preserved.
- README.md: browser usage, privacy boundaries and failed end-to-end status.
- docs/browser.md: usage, dataset tools, installed models and limitations.
- docs/browser-verification.md: preimplementation matrix updated with actual evidence, failed requirements and baseline results.
- tests/test_browser.py: endpoint/privacy/path/data/native-loop checks.
- tests/test_browser_integration.py: real MCP/Chromium controls, exports, screenshots, storage isolation and teardown.
- tests/test_browser_sheet.py: real Jspreadsheet input/import/sort/save, trusted events, exact sentinel cells.
- experiments/browser_fixture.py: independent inventory fixture and expected rows.
- experiments/browser_smoke.py: real 9B model fixture acceptance test; passed on an earlier revision.
- experiments/browser_vision_smoke.py: screenshot -> local 9B vision check; passed on an earlier revision.
- experiments/browser_spreadsheet.html: local Jspreadsheet CE v5 UI, TSV import, sort/save, trusted-event capture.
- experiments/browser_e2e.py: public website -> local-model browser -> grid -> saved JSON/CSV; independent source parser, exact-cell and trusted-event checks, bounded correction attempts, public action logs.
- experiments/browser_workbook.mjs: prepared artifact-tool builder accepting ONLY verified saved grid rows; never run.
- .claude/TODO.md: preserved remaining talk work from the overwritten old handoff.
- .claude/HANDOFF.md: this task state.
- experiments/browser_chess.py: completed chess adapter using Ledger's BrowserAgent, Browser and LocalOllama; observes legal moves, validates a short position version, executes drags, independently replays with python-chess.
- tests/test_browser_chess.py: 17 adapter boundary checks; combined browser suite now passes 78 tests.
- docs/browser-chess-verification.md: chess acceptance matrix, successful run command, failed early attempts and saved evidence.

Leave preexisting untracked .claude/worktrees/ and
experiments/hardbench/results/primes-ollama-run2.log untouched.

# Decisions and why

- Repo: C:\Users\reese\gats-coder, version 0.15.1. Run commands from this root.
- Installed command originally used a noneditable wheel. Installed this source
  checkout using C:\Users\reese\.ledger\venv\Scripts\python.exe -m pip install
  --no-deps -e C:\Users\reese\gats-coder. The ledger.cmd launcher now sees it.
- Use that venv Python for live demos. Use C:\Users\reese\miniconda3\python.exe
  for pytest. Bare Python with login=false selects a different install without
  pytest. The Ledger venv also lacks pytest.
- Ollama is running on 127.0.0.1:11434, version 0.34.2, two RTX5090 32GB cards.
  Do not change global coding-provider settings or the server unnecessarily.
- Default existing model: qwen3.5-9b-uncensored:latest (9B Q4_K_M, ~6.5GB,
  tools/thinking/vision). Downloaded huihui_ai/qwen3-abliterated:8b (~5GB,
  tools/thinking, no vision). Both public workflow runs failed.
- Browser inference rejects nonloopback URLs, proxies, redirects, provider keys
  and remote/cloud models. Preflight requires an installed local GGUF with
  tools. No cloud fallback or repository context. Trust local Ollama itself.
- Browser uses isolated temporary sandboxed Chromium, no user profile or chat
  transcript. Explicit exports persist. OS/Ollama traces and website traffic
  remain. Never promise perfect control, anonymity or secure erasure.
- No application topic/NSFW filter added. Model names do not prove refusal
  behavior. No actual adult-content task is needed for engineering acceptance.
- Browser loop is outside Ledger's deterministic coding planner; do not claim
  a verified coding-episode receipt. Existing coding defaults unchanged.
- Pinned @playwright/mcp@0.0.84 installed under
  C:\Users\reese\.ledger\browser-runtime, matching Chromium1252. Runtime uses
  local Node, no package fetching in a session. Node execution/file uploads
  excluded; normal page evaluation allowed.
- jspreadsheet-ce@5.0.4 installed under
  C:\Users\reese\.ledger\browser-spreadsheet-runtime. All UI assets local.
  The demo server only saves rows submitted by the grid; it never scrapes,
  supplies, repairs or sorts expected source data for the model.
- User did not provide source/destination after optional clarification, so use
  public Books to Scrape and a local spreadsheet. Not a Google Sheets account
  integration. All 20 records and exact full values are acceptance criteria.
- Independent stdlib HTMLParser supplies expected rows only to the verifier,
  never to the model. Do not weaken assertions or supply expected row data.
- Public demo action logging is opt-in; normal browser sessions do not log.
- Latest patch added read-only DOM metadata after navigation and optional
  BrowserAgent.check_complete callback, which stops only on independent proof.
  They are present but need focused regression tests.
- verify-engineering skill applies. Read docs/browser-verification.md first.
  Spreadsheet skill applies to XLSX authoring, not yet performed.

# Approaches that failed and why

- Native Ollama parser sometimes HTTP500s on generated JS strings: invalid
  tool call arguments / unexpected end of JSON input. Same-model JSON-schema
  fallback exists but has also returned unusable structured decisions.
- Greedy decoding/think=false was poor. Current options: think when supported,
  temperature .6, top_p .95, top_k20, min_p0, num_ctx32768, num_predict8192.
  Qwen docs warn against greedy thinking; historical thinking is not retained.
- Models guessed selectors, used abbreviated visible titles instead of title
  attributes, converted currency to null/zero, chose comma data for a TSV
  field, skipped sort/save, looped and claimed completion. Verifier rejected.
- Repeated prompt-only retries with ~32 tools and long snapshots did not fix
  behavior. Many blind calls per turn and a large tool set remain suspects.
  Simplifying action decisions is the next engineering hypothesis.
- MCP auto snapshots are file links: hydration into actual inline text already
  fixed. Screenshot file links must load actual pixel bytes: already fixed.
- Jspreadsheet setData mutates/pads its input array. Clone rows before setData;
  fixed and tested that sorting empty grid reports 0 records, not 20.
- Root pytest discovers hardbench challenge fixtures that poison zlib/binascii
  imports and need isolated modules/sympy. It fails with 68 collection errors;
  untouched HEAD reproduced 67. Evidence: .ledger/browser-baseline-collection.txt.
- App-only suite failed four improve tests because conda lacks pyflakes.
  First reproduced on untouched HEAD archive at
  C:\Users\reese\AppData\Local\Temp\ledger-browser-baseline-l7y5band.
  Do not hide these failures by changing assertions or discovery.

Failed evidence under C:\Users\reese\outputs:
- ledger-browser-e2e-20261102 and -run2/-run3/-run4: 9B failures.
- ledger-browser-e2e-20261102-8b: 20 saved rows but truncated titles and wrong
  order/no trusted sort. Not a correct deliverable.
- ledger-browser-e2e-20261102-final: ALSO FAILED despite its name. 59 actions
  in actions.json, screenshots and verifier-feedback.json; no saved sheet.
  Last attempt had null prices and comma-separated input in a TSV field.
  No browser_e2e.py process remains running.

# Exact next step

Inspect LocalOllama.chat and BrowserAgent.ask in ledger/browser.py, and print
only tool names/arguments/short result summaries from the latest -final
 actions.json. Implement a small-model action mode constraining each decision
to one schema-validated call, with recent page status and dataset metadata
prominent. Prefer a compact common tool set with discovery for extra controls.
Verify errors are observed before dependent actions execute. This is a
hypothesis to test, not permission to script the expected task outside the model.

Evidence to reuse: the later chess demonstration succeeded with only three
domain tools, a fresh observed state each turn, one selected action per turn,
and a short integer position version. Copying full FEN strings failed; short
versions retained stale-state protection and worked. The adapter validates and
executes model choices without choosing alternatives. Generalize the useful
interaction pattern, not the chess task's moves or website-specific selectors.

Rerun the public e2e command below into a NEW directory. Never loosen the
20-record/60-cell/trusted-input/import/sort/save assertions or transcribe source
rows as operator-provided input. Once it passes:

1. Add meaningful tests for action decisions, DOM metadata and completion
   callback; rerun affected checks and both local-model smoke scripts.
2. Produce books.xlsx from ONLY the successful saved grid with the prepared
   experiments/browser_workbook.mjs (requires verification.json true).
   Skill: C:\Users\reese\.codex\plugins\cache\openai-primary-runtime\spreadsheets\26.1020.11348\skills\spreadsheets\SKILL.md.
   Cached node/deps: C:\Users\reese\.cache\codex-runtimes\codex-primary-runtime\dependencies\node.
   Run skill mark_artifact_operation_started.mjs exactly once immediately
   before first authoring (NOT RUN YET), create output node_modules junction
   to cached deps, copy/run prepared .mjs, inspect/render preview and XLSX.
3. Update documentation and matrix with actual outcomes and model command.
   Final should cite only verified workbook, distinguish local demo from
   Google Sheets, disclose existing suite failures and privacy boundaries.
   No deployment or commit requested.
4. Delete this handoff when task finished; lasting open items go to TODO.

# Test command and current result

Acceptance command proving the requested workflow (NEW path not used yet):

```powershell
Set-Location 'C:\Users\reese\gats-coder'
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' experiments/browser_e2e.py --model 'huihui_ai/qwen3-abliterated:8b' --output 'C:\Users\reese\outputs\ledger-browser-e2e-20261102-next'
```

Current result: FAIL for all executed public runs, including DOM metadata.
No verified workbook created. Fresh -next directory has not been used.

Final focused check: exit 0, 61 passed in 16.58s on current source:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_mcp_danger.py tests/test_chat.py tests/test_cli.py --tb=short
```

Earlier fixture model check: exact export passed in 13 calls with 9B. Earlier
vision check passed: red square left, blue circle right. Rerun both after loop
changes. Installed CLI visible/headless Example Domain checks passed.

Full app suite earlier: 657 passed, 4 failed, 1 skipped (pyflakes absent;
opt-in Claude live test skipped). Root collection: 68 errors, 67 on untouched
HEAD. Gates are not green. See docs/browser-verification.md for test names.
