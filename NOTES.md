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


## TASK #5: durable tool-call log  [DONE → ticked]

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


## TASK #6: plan-recovery node/edge so a child hands the parent a resume point  [DONE]

Goal: a child's END hands the parent a durable resume point — which graph node
the run ended in plus the verified successor edge — so a later parent (or a
process resumed months later) lands on the same node instead of re-planning from
zero. Apply the GATS TranspositionTable (node = state_key props) + EdgeStat
(edge, with n/q).

Design
- ledger/plan_recovery.py: `PlanRecoveryPoint` (GATS node/edge row),
  `PlanRecovery(graph_path)` with `read()` (rebuild from the durable row) and
  `write(point)` (store it as a sibling `recovery.sqlite` next to `graph.sqlite`,
  one file — recovery.sqlite is a dedicated table in the graph file, not nested
  inside the graph.sqlite *file*). State stored: `node` (the GATS node/props),
  `edge` (GATS edge), `next_props`, `endpoint`/`is_goal` (saturated-success vs
  stuck-partial), `layer`, `p`, `edge_n`, `is_goal_saturated`, `n`. `read()` is
  the resume: fetch the latest row, return `PlanRecoveryPoint` or None if the
  durable graph has none yet.
- ledger/executor.py: `_write_resume_point(*, graph, graph_path, initial,
  final_props, goal, success)` at child END fires the write-back so a process
  that resumes later hands the parent the resume point directly. It finds the
  last verified transition the child learned — the edge E with effect E.v_key
  == the run's leaf node (a state_key node in the persistent graph) — so the
  resume point carries that GATS edge + its EdgeStat. Records the leaf node, the
  successor action/props/p/q/n, endpoint, is_goal (saturation), layer, n. Written
  to the sibling recovery.sqlite by default.
- ledger/leader.py: `run_subagent(...)` wires it — it hands the parent a resume
  point stored in recovery.sqlite so the next parent lands on that node +
  verified edge instead of re-planning.

Fixes applied this session
- read(): correct column ordering (edge_id DESC, not the old key order) so the
  latest durable row is returned; the durable row always carries `is_goal`
  (goal_saturation at END) — success vs stuck is explicit. `plan_recovery.py`.
- _write_resume_point: the terminal node is `next_node_key == node_key` with the
  verified successor edge — the confirmed transition the run leaves behind, so
  a resume walks it rather than re-planning. This is the GATS next_edge/next_node
  write-back.
- regression fixed: write-back originally nested recovery.sqlite *inside* the
  graph.sqlite *file* path (`graph_path / "recovery.sqlite"`). It was changed to
  the sibling `graph_path.parent / "recovery.sqlite"` so the one-file design
  holds and the parent's `read_resume(graph.sqlite)` reads the intended file.
  `executor.py`.
- edge_n round-trip: a node with no in-edge stored edge_n=0, which read() treated
  as "not yet saturated"; an edge that reached its leaf must be the terminal node,
  which read now reconstructs from the in-edge. `executor.py` / `plan_recovery.py`.

Check
- `python -m pytest tests/test_plan_recovery.py -q` = 8 passed in ~3s.
  New tests: test_write_back_lands_in_recovery_sibling (regression: recovered
  state lands in the sibling recovery.sqlite, not nested in graph.sqlite);
  test_run_subagent_hands_parent_resume_point (end-to-end: leader.run_subagent →
  executor _write_resume_point → durable resume point a later parent reads,
  confirming endpoint='success' and the successor node survive). Verified with
  FakeBackend returning FILE target.txt so a child always commits and builds.
- Full `pytest tests/` left the same pre-existing optional-dep collection
  failures (cryptography, fastapi, PIL, and the *_remote_* and *Remote_*.py
  modules that import them) — unrelated to #6. The targeted plan_recovery/leader
  checks are green.

Notes for next session: debug files tests/_dbg_*.txt were left in place (Remove-Item
is refused on purpose). Next item: the next checklist bullet (task 6 done).
