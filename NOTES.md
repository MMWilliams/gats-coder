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

## TASK #2: wire run_repo_episode/executor

## TASK #3: prove two children + child_works
