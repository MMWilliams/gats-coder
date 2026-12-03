# Ledger Subagent Layer

Make `ledger` as capable as cline / Claude Code by adding a nested subagent
layer. A parent episode runs a second `run_agent` child in a parent-owned
directory; the child shares the parent's risk gate and sensor bank and writes
its file into a parent-owned worktree; the parent reads the child's own END
journal record instead of trusting the child's word (sensor-reads-a-fact).

Context (current session state) is in `.claude/HANDOFF.md` and the task
`gaps_analysis.md` / `llm.md`.

## Checklist
- [ ] Add SubagentSkill to ledger/skills_llm.py: a nested AuthorPatch skill built from the same slots catalog mechanism, so a child episode can author one file into its worktree. Verify with `python -m pytest tests/test_skills_llm.py -q`.
- [ ] Wire the subagent into run_repo_episode/executor: run a child episode under `<episode_dir>/<child_id>/`, pass `skill_overrides` so the child builds an AuthorPatch catalog from a fixed slot, default the subagent worktree when not supplied. Run `python -m pytest tests/test_leader.py -q` green.
- [ ] Prove both children build the same target file independently and the parent reports success (child_works True) with `pytest tests/test_leader.py -q`; confirm it fails when a child produces no file.
