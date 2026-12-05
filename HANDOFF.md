# Ledger Subagent Layer — oc-loop pilot

## 1. Goal
Add a nested subagent layer to `ledger` (make it capable like cline / Claude Code): a parent episode runs a second child under `<parent_ep_dir>/<child_id>/`, the child shares the parent's risk gate + sensor bank, writes its file into a parent-owned worktree, and the parent reads the child's own END journal record instead of trusting the child's word. TASK.md's 3 checklist items drive the work: SubagentSkill (`ledger/skills_llm.py`), wiring into `run_repo_episode`/executor, then proving two children build the same target file with `child_works` True (and failing when no file). Tests run with `miniconda3/python -m pytest tests/test_skills_llm.py -q` and `tests/test_leader.py -q`.
- DONE: pilot the ledger run with `oc-loop.ps1` — the loop is live (scheduled task every 10 min; first `oc-loop/20261203-...` session just started).

## 2. Files changed

## 3. Decisions and why
- Subagent = **nested + synchronous**: run a second `run_repo_episode` inside `<episode_dir>/<child_id>/`, child writes land in a parent worktree (`<child_id>/worktree`), child journal at `<child_id>/episode.jsonl`. Parent reads child's END via `ledger.leader` (`new_subagent_id`, `run_subagent`, `read_child`, `child_works`).
- Real (verified) APIs: `run_repo_episode(repo_root, episode_dir, goal, test_cmd, *, cfg, gate=attended_gate, skill_overrides, task_text, backend, slots, ...)`; journal is `fixture_dir / "episode.jsonl"`. No `journal.load()`/`journal.end()`. No `ledger.set_backend()` — use `FakeBackend(responder)`.
- `tests/test_leader.py` is BROKEN; rewrite to the real API (fix bad indent line 23, malformed commit args, `from . import ledger` + `from .leader import ...` needs `tests/__init__.py`).
- `python` = Python312 without pytest; always use `C:\Users\reese\miniconda3\python.exe`.
- PowerShell: prefer the `read` tool over `Select-String`; use `;` not `&&`.
- oc-loop.ps1 fixes already applied: `Prune-Logs([int]$count)` signature; `New-Item`/`schtasks` setup moved out of the Resume guard so repeat launches create a fresh dated branch.

## 4. Approaches that failed
- (Desktop work, separate project in .claude/HANDOFF.md) multi-step desktop acceptance — model repeats typing; not relevant to this run.
- `python -m pytest` on Windows: `python` is Python312 w/o pytest — the session hit "No module named pytest"; use miniconda3.

## 5. Exact next step
Inside the live oc-loop session: read `.claude/HANDOFF.md` (ledger-remote-control worktree), then `ledger/leader.py` + `ledger/skills_llm.py` + `ledger/executor.py` for the slots/catalog + `run_subagent` wiring, add SubagentSkill, wire it, and green pytest. Then verify the oc-loop run's health and the scheduled task.

## 6. Test command and current result
- `C:\Users\reese\miniconda3\python.exe -B -m pytest tests/test_skills_llm.py -q`
- `C:\Users\reese\miniconda3\python.exe -B -m pytest tests/test_leader.py -q`
- current: test_leader.py still has the IndentationError at line 23 (collection error), so it is RED and not yet passing.

## 7. oc-loop run health
- Scheduled task: `\oc-loop-C_Usersreese_gats-coder` (~10 min cadence; first run `20261203-003935` "0/3", second `20261203-005021` just launched).
- State dir: `C:\Users\reese\llm\oc-loop-runs\C_Users_reese_gats_coder\` (run.json: sessionMinutes 30, model ornith-crack-112k, deadline 2026-12-03T08:39:45-05:00 → ~7.8h).
- Branch: `oc-loop/20261203-...` (fresh per run); sessions run with `opencode run -m ollama/ornith-crack-112k --auto --thinking --dir gats-coder`.
- Config: `opencode.json` has no compaction fields, so defaults apply (compaction on).
