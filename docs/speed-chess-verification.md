# Ten speed chess games

User request: ten complete fast chess games before the Go game. Use Ledger's
local 8B model to choose every White move, actual browser drags, and the
unmodified random computer at https://chessboardjs.com/examples/5001.

Time control is **3+0 blitz**, enforced by the adapter in the browser because
the public demo has no built-in clocks. A visible adapter clock observes game
history; it never moves pieces or changes the opponent. Full games finish by
checkmate, legal draw, or a measured flag fall, not an arbitrary move cap.

| Requirement or risk | Source | Runnable check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Ten complete games | User request | `python experiments/browser_speed_chess.py --games 10 --output <fresh-dir>` | Ten independently checked game records with a terminal chess result or measured flag fall | Passed: ten games, four checkmate wins, five measured clock losses, one threefold draw |
| Real speed clock | Speed chess request | Same live command; clock unit tests | Browser monotonic clock charges each side only on its turn, records all move transitions, and refuses moves after expiry | Passed: all ten clock histories independently checked for timestamp order, elapsed deltas, remaining time and flag evidence |
| Local model chooses all White moves | Prior user local-model requirement | Same live command | One stored local-model JSON decision maps to each accepted White browser drag, no engine fallback | Passed: all 538 White moves mapped to local 8B decisions; no operator or engine replacement moves |
| Browser input and rules integrity | Existing verified chess adapter | Same live command | Trusted mouse events, independent legal replay, FEN/rendered-board agreement, screenshot per game | Passed: 538 trusted drags, 1,071 legal plies, matching PGN replays and saved screenshot for each game |
| Failure remains failure | Inferred false-completion risk | `python -m pytest -q tests/test_browser_speed_chess.py tests/test_browser_chess.py` | Missing terminal result, invalid model output, and contradictory clock history rejected | Passed: 33 focused tests; a failed draw attempt preserved and excluded rather than counted |

Only the optional experiment, its tests and this document are changed. Existing
full-repository failures remain documented in browser-verification.md.

## Results

Gameplay acceptance is **verified**. Completed 2026-11-02 at 21:28:23 UTC.
All ten saved games then passed the stronger independent artifact audit.

| Game | White result | Ending | White moves | Wall seconds |
| --- | --- | --- | --- | --- |
| 1 | Loss | Time forfeit | 39 | 196.707 |
| 2 | Loss | Time forfeit | 38 | 194.891 |
| 3 | Loss | Time forfeit | 39 | 197.154 |
| 4 | Loss | Time forfeit | 30 | 193.474 |
| 5 | Win | 13. Qdd7# | 13 | 16.384 |
| 6 | Win | 31. Rg8# | 31 | 40.637 |
| 7 | Loss | Time forfeit | 101 | 208.747 |
| 8 | Win | 40. Qb5# | 40 | 57.432 |
| 9 | Draw | Threefold repetition after 101. Rh1 | 101 | 118.844 |
| 10 | Win | 106. Qc2# | 106 | 139.500 |

Output directory:
`C:\Users\reese\outputs\ledger-speed-chess-20261102-ten`

- `all-games.pgn`: ten complete, replay-checked game records.
- `audit-summary.json`: final audit of all ten games, 538 White browser moves and 1,071 plies.
- `summary.json`: per-game results, move counts, timing and model.
- Each `game-01` through `game-10` folder: PGN, final screenshot, clock events, model decisions, actual browser moves, final position, live verification and independent artifact checks.

The model was `huihui_ai/qwen3-abliterated:8b` on loopback Ollama, with thinking
disabled and a JSON schema constraining responses to currently legal moves.
Mean decision time across 539 responses was 0.308 seconds. There were 538
executed White moves; unexecuted decisions are not represented as browser moves.
The opponent remained the public demo's random-move computer, so these results
do not establish strong chess play.

## Timing and recovery changes

Games 1–4 used the MCP default 500 ms settling delay after each evaluation.
This added several seconds per turn and contributed to clock losses. After
game 4 completed, the process was stopped at the boundary, completed games were
audited, and games 5–10 resumed with supported `--timeout-settle 0` and
`--snapshot-mode none` options. Explicit polling, legality checks and trusted
input verification stayed in place. The clock sampler remained at 10 ms;
display updates were reduced to once per second. The 3+0 control did not change.
The empty next-game startup directory was preserved separately; no game in
progress was discarded at that boundary.

An initial game 6 attempt exposed a website bug: it queued a random reply even
after White's move produced a verified threefold draw. That attempt is retained
as `failed-game06-postterminal-reply` and is excluded from the ten completed
games. The adapter now suppresses only queued post-result replies, after the
independent checker accepts the terminal position and the browser confirms the
same exact FEN is still current. The opponent's random move selection is unchanged.
Game 9 exercised this corrected White-move draw handling in the completed batch.

The regression fixture reproduced the unwanted reply without the guard and
confirmed that the verified terminal position remains unchanged with the guard:

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' experiments/browser_speed_chess_terminal_check.py --record 'C:\Users\reese\outputs\ledger-speed-chess-20261102-ten\failed-game06-postterminal-reply\position.json'
```

Both cases passed. The fixture reconstructs a prior position as test setup;
it is not a model-played game and is not included in completion counts.

## Reproduce

Use a new output directory for a fresh batch:

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' experiments/browser_speed_chess.py --games 10 --output '<fresh-directory>'
```

`--resume` audits all previously completed games before continuing the same
batch. It refuses to count zero-move timeouts, malformed decisions, incomplete
records or contradictions in clock evidence. The independent rules package
is `python-chess==1.999` / `chess==1.11.2` in the Ledger venv.

The reusable `speed_browser(output, headless=False)` context manager adds the
supported MCP options only within this experiment's process. The constructor
override is restored before browser interaction; no Ledger core or installed
package files were modified.

Final check: 33 passed in 0.20s:

```powershell
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_browser_speed_chess.py tests/test_browser_chess.py --tb=short
```

`git diff --check` passed. This verifies the timed browser demonstration;
existing repository-wide failures and the unfinished spreadsheet workflow
remain separate and are not represented as passing.
