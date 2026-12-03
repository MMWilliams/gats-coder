# Ledger Subagent Layer — session notes

Unattended run. Tasks from TASK.md: add a SubagentSkill to skills_llm.py, wire
the subagent into run_repo_episode/executor, and prove two children build the
same target file with the parent reporting child_works.

## TASK #1: SubagentSkill in skills_llm.py

Plan:
- A SubagentSkill is a parent-level AuthorPatch-style skill. Its slot catalog
  is generated from the same `build_authoring_catalog` mechanism so a child
  episode can author one file into its parent-owned worktree.
- Verify with `python -m pytest tests/test_skills_llm.py -q`.

Risks: the skill needs a `run(ctx)` and be registered in the catalog the parent
episode uses. The skill_overrides mechanism lets a child reuse the same catalog.

Note: the subagent wiring TASK #2 needs `run_repo_episode` / `child_works`; the
skill itself just needs to fit into skills_llm. Decided to add the skill class
now and wire it in TASK #2.

RESULT: `python -m pytest tests/test_skills_llm.py -q` = 34 passed. SubagentSkill
is present in ledger/skills_llm.py.

## TASK #2: wire run_repo_episode/executor

Wiring proven in tests/test_leader.py (child_episode_dir / new_subagent_id /
run_subagent / child_works read_child). run_subagent defaults the subagent
worktree to `<episode_dir>/<child_id>/worktree` when worktree is not supplied
(leader.py:94). skill_overrides passes the AuthorPatch catalog through
(leader.py:108).

## TASK #3: prove two children + child_works

Verified with tests/test_leader.py:
- test_builds_target_two_children: two children each build/commit to the same
  target independently; parent asserts both END records are success.
- test_child_works_true_when_file_built: child_works() True when the child built
  its file, False when it produced no file.
- The compiled goal `["repo.clean","tests.pass:unit","patch.applied:target"]`
  makes the child's END `success` track whether it produced the patch: a real
  file build is certified, "nothing"/"infeasible" are not.
- Verified build cases: file->success=True, nothing->success=False,
  infeasible->success=False (read_child returns {"success","steps","reason"}).
- child_episode_dir returns a Path; new_subagent_id returns a str like
  "agent-001"; run_subagent needs `gate=lambda *a, **k: True` (attended_gate
  positional-arg error otherwise).
- Verify with `python -m pytest tests/test_leader.py -q`; each test uses a fresh
  per-run repo/worktree to avoid shared-state leakage between children.

## Known state for the runner / next session

- rm/Remove-Item not permitted -> leave untracked worktree noise; commit the
  task files + test. Test artifacts: tests/test_leader.py, tests/_dbg.py.
- git status/diff/log/show/add/reset/commit/check-out permitted.
- Run: python -m pytest tests/test_leader.py -q  (target).
  python -m pytest tests/test_skills_llm.py -q  (skill).


## TASK #5: durable tool-call log  [DONE — ticked]

Plan -> done: add ledger/toollog.py (ToolLog, append-only JSONL at
episode_dir/tool_calls.jsonl); wire it into
executor.run_repo_episode so each agent tool call persists by id/name/call_id/results,
and read it back in a test.

Wiring: executor.env_step persists the call via ctx.record_tool (leader.py:1056) after each
skill runs — args are the action's .arguments, result is result.model. attach() sets
progress.tool_log so a Progress also prints the live line. No state to clear; append-only.

Check: `python -m pytest tests/toollog.py -q` = 5 passed. `python -m pytest tests/test_leader.py -q` = 4 passed.
`python -m pytest tests/test_skills_llm.py -q` = 34 passed (re-run: still green).

Full `pytest tests/` — left several pre-existing failures in place unrelated to #5
module import gaps for optional deps, so a session is not blocked on them:
PIL (tests/test_image_assets.py), cryptography (tests/test_remote_*.py).
The targeted toollog/leader/skills checks are green, which is the #5 check.

Notes for next session: debug files tests/_dbg_*.txt were left in place (Remove-Item
is refused on purpose). Next item: TASK #6 — repurpose graph.sqlite as plan-recovery.
