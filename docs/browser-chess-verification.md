# Browser chess verification

Task: have Ledger's small local model play chess in a browser. Use the public
[chessboard.js random-computer demo](https://chessboardjs.com/examples/5001),
playing White. The opponent makes random legal moves; this is a browser-play
demonstration, not a chess-strength benchmark. The page auto-promotes to queen.

The task-specific adapter exposes position and move tools to Ledger's existing
BrowserAgent. It reads position/legal moves without changing game state, and
translates model-selected moves into real browser drags. It must never choose
a replacement move, manipulate the opponent, or call the page's game.move.
Only public game evidence is saved. Inference uses LocalOllama and its existing
loopback-only preflight; no cloud backend or user account is needed.

Commands run from C:\Users\reese\gats-coder with the installed Ledger venv
Python for the live game, and miniconda3 Python for pytest.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Model chooses every White move using local inference | User asks to use Ledger and the local model | `python experiments/browser_chess.py --output <fresh-dir>` | Each accepted White move corresponds to a recorded model tool call, with no engine-selected/operator-selected fallback | Passed: all 45 accepted White moves matched recorded calls from huihui_ai/qwen3-abliterated:8b at loopback Ollama |
| Real browser controls advance the actual online board | User asks to play in the browser | Same live command | Every model move executes browser_drag, produces trusted mouse input, and advances the page's move history; screenshot shows final position | Passed: 45 trusted drags, including castling and queen promotion; final screenshot visually inspected |
| Legal moves and state transitions are independently checked | Inferred risk of illegal moves, stale state or success claims | Same live command, using python-chess as an independent rules implementation | Replay all moves from initial position; SAN and final board/turn agree with page; each drag inserts exactly the selected White move and at most one opponent move | Passed: all 89 plies legal; SAN/FEN and rendered piece placement agree; exported PGN replay also agrees |
| Game reaches a truthful result | User play request; inferred false-completion risk | Same live command | Page reports checkmate/draw; independent replay agrees; otherwise report incomplete, never a win | Passed: White won 1-0 with 45. Qh4#, independently confirmed checkmate |
| Invalid/stale moves do not produce browser actions | Adapter boundary | `python -m pytest -q tests/test_browser_chess.py` | Invalid UCI, illegal moves, stale position version and malformed page state rejected before drag | Passed: 17 focused tests; 78 combined browser/MCP/chat/CLI tests passed in 16.65s |

Early failures preserved: game1's input observer was attached to the board,
but chessboard.js releases a body-attached drag image. Moved observation to
document capture and additionally require the pointer over the destination
square; the trusted-event requirement remains. Game2 accepted e4, then the
model repeatedly omitted FEN fields when copying the position token. The
move protocol now uses the append-only history's integer ply number as its
version, still rejecting stale positions and independently replaying all FEN
fields. The model still receives the complete board/FEN for choosing moves.

Existing full-repository failures are documented in browser-verification.md.
This task adds an experiment adapter and its focused tests, not changes to the
coding planner or its acceptance gates.

## Verified run

Completed 2026-11-02 at 20:50:57 UTC, exit 0:

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' experiments/browser_chess.py --output 'C:\Users\reese\outputs\ledger-chess-20261102-game3'
```

Use a fresh output directory for another game. The script uses Ledger's
BrowserAgent, LocalOllama and Browser. Its small chess adapter provides board
observations and validates/translates the model's move into a browser drag.
The model receives a fresh observed position each turn; no chess engine or
operator chooses replacement moves. The opponent is the unmodified website's
random-move computer. Queen promotion is the demo's only promotion option.

Evidence in that output directory:

- `game.pgn`: complete game, White wins 1-0.
- `final.png`: actual final browser screenshot, visually checked.
- `verification.json`: live board, history, rules and trusted-drag checks.
- `artifact-checks.json`: exported PGN replay and all 45 model-choice mappings checked again from saved artifacts.
- `moves.json`, `position.json`, `model-decisions.jsonl`: public game evidence.

The PGN ends `43. Qxh2 Kb5 44. Rf5+ Kc4 45. Qh4# 1-0`.
The game demonstrates this chess adapter and local inference, not strong chess
play or unrestricted reliability on arbitrary websites. The earlier public
website-to-spreadsheet acceptance check remains failed.

Final focused regression command (exit 0, 78 passed):

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_chess.py tests/test_browser.py tests/test_browser_integration.py tests/test_browser_sheet.py tests/test_mcp_danger.py tests/test_chat.py tests/test_cli.py --tb=short
```

The independent live verifier uses `python-chess==1.999` / `chess==1.11.2`,
installed in the Ledger venv for this optional demonstration. Browser and
model dependencies are the previously installed local runtimes. No core
package dependencies or coding-provider defaults were changed.
