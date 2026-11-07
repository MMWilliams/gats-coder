# Fast browser Go verification

User requested ten full speed-chess games followed by a complete fast Go game.
Go starts only after the chess batch reports ten verified endings. Default Go
board is 9x9 for a fast complete game; optional user choice can select 19x19.
Site: https://lkforge.com/games/go/ ; its medium MCTS computer uses about 900ms
per move on 9x9. All inference for Ledger uses the installed local 8B model,
thinking disabled, constrained to legal moves. No hints or engine choices are
used for Ledger. Browser clicks are real trusted input. Go is played quickly
without a site clock; measure elapsed time and decision latency rather than
claiming a clocked time control.

| Requirement | Source | Check | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Rules independent of website | User full-game request, false-outcome risk | pytest tests/test_go_rules.py | Captures, ko, suicide, pass, area score fixtures pass | Passed; combined relevant suite 49 tests |
| Every move chosen locally and executed in browser | User Ledger/browser request | experiments/browser_speed_go.py --after-chess <summary> --output <fresh> | Each Black action records raw model choice, trusted click and matching independently replayed board | Passed; 65 local 8B decisions, 65 trusted clicks, 130 verified plies |
| Complete scored game | User full-game request | Same live command | Both players pass; website ending and exact Chinese area score match independent scorer; max-turn limit never labeled complete | Passed; two final passes, White 71.5 to Black 12, W+59.5 |
| Order after ten chess games | User explicit sequence | Same live command | Verify ten completed chess games before starting model Go play | Passed; existing ten-game summary accepted before play |
| Saved artifacts agree with the actual play | User full-game evidence; audit integrity risk | `python -m experiments.audit_speed_go <output>` plus `pytest tests/test_browser_speed_go.py` | Replay every SGF move, exact captured stones and boards; match every Black move to raw model response and trusted click; reject corrupted records | Passed; actual game artifact-checks.json and 12 audit acceptance/corruption checks |

The site's Chinese area rules count stones as they stand plus surrounded empty
points, with White +7.5 komi. Dead stones must be captured before passing; no
manual territory corrections are made. Retain failed attempts. This is a
task-specific adapter, not evidence of general unrestricted browser reliability.

Completed game evidence, 2026-11-02:
`C:\Users\reese\outputs\ledger-speed-go-20261102-game1` contains `game.sgf`,
`final.png`, `verification.json`, `artifact-checks.json`, full move/capture
history, terminal board, and raw local-model decisions. The final screenshot
was visually inspected and shows the website result and completed 9x9 board.
The game took 143.568 seconds; median model decision time was 0.176 seconds.
Another local 9B browser-lab worker ran concurrently. Ledger played Black and
lost to the site's medium MCTS opponent. Completion and legal browser execution
are verified; this result does not establish strong Go strategy.

Reproduction commands from `C:\Users\reese\gats-coder` (choose a fresh output
directory for another game; the recorded game directory is preserved):

```powershell
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' experiments/browser_speed_go.py --after-chess 'C:\Users\reese\outputs\ledger-speed-chess-20261102-ten\summary.json' --output 'C:\Users\reese\outputs\ledger-speed-go-20261102-game1'
& 'C:\Users\reese\.ledger\venv\Scripts\python.exe' -m experiments.audit_speed_go 'C:\Users\reese\outputs\ledger-speed-go-20261102-game1'
& 'C:\Users\reese\miniconda3\python.exe' -m pytest -q tests/test_go_rules.py tests/test_browser_speed_go.py --tb=short
```

All three recorded commands exited zero. The final test run executed 49 tests,
none skipped, in 0.85 seconds. The artifact audit replays the SGF against the
independent rules implementation and cross-checks every raw model response,
trusted click, board after each turn, capture record, terminal score and chess
sequence gate. Its fixtures deliberately corrupt those records and require
rejection; they are not represented as real browser games.
