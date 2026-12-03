# Ledger Subagent Layer

Make `ledger` as capable as cline / Claude Code by adding a nested subagent
layer. A parent episode runs a second `run_agent` child in a parent-owned
directory; the child shares the parent's risk gate and sensor bank and writes
its file into a parent-owned worktree; the parent reads the child's own END
journal record instead of trusting the child's word (sensor-reads-a-fact).

Context (current session state) is in `.claude/HANDOFF.md` and the task
`gaps_analysis.md` / `llm.md`.

## Checklist
- [x] Add SubagentSkill to ledger/skills_llm.py: a nested AuthorPatch skill built from the same slots catalog mechanism, so a child episode can author one file into its worktree. Verify with `python -m pytest tests/test_skills_llm.py -q`.
- [x] Wire the subagent into run_repo_episode/executor: run a child episode under `<episode_dir>/<child_id>/`, pass `skill_overrides` so the child builds an AuthorPatch catalog from a fixed slot, default the subagent worktree when not supplied. Run `python -m pytest tests/test_leader.py -q` green.
- [x] Prove both children build the same target file independently and the parent reports success (child_works True) with `pytest tests/test_leader.py -q`; confirm it fails when a child produces no file.
- [ ] Fix tests/test_leader.py::test_child_works_true_when_file_built: a child that builds no file still self-certifies success (currently 1 failed / 3 passed). Cause: read_child returns the END journal's `success` as-is without consulting the applied-patch sensor; the `patch.applied:<slot>` marker lives under child_dir/applied/ and isn't checked for a "built no file" child, which also leaves a stale marker. Plan: gate read_child / child_works on the `patch.applied:<slot>` file under `<episode_dir>/<child_id>/applied/<slot>.patch` and clear a stale marker before a child runs; re-run the debug harness (tests/dbgc.py before fixing, tests/debug_child.py after). Check: `python -m pytest tests/test_leader.py -q` = 4 passed.
- [ ] Persist a durable tool-call log (id/call_id/results) in ledger so a mid-flight tool call resumes across months, not only within one episode (from the GATS applicability assessment: the core LLMBackend is just complete()). Plan: add a small store next to graph.sqlite + a test. Check: `python -m pytest tests/ -q` green.
- [ ] Repurpose the persistent graph.sqlite as plan-recovery node/edge so a child hands the parent a resume point (apply GATS TranspositionTable + EdgeStat). Plan: record state -> next edge per child END; add a test + document. Check: `python -m pytest tests/ -q` green.
- [ ] Add a GATS-style BudgetScheduler over planner.py's UCB1 search so a long run recovers cleanly at budget drain (from the assessment: closes "update plans"). Plan: track token/time vs horizon_estimate, add BudgetExhaustedError recovery over the persistent graph; document + test. Check: `python -m pytest tests/ -q` green.
- [ ] Add an on-change memory hook + durable goal digest so a refreshed process can resume what is true / changed / next (from the assessment; current memory is episode-scoped). Plan: append-only fact+decision log alongside receipts; document for the months-long agent. Check: documented in NOTES.md + test if feasible.
