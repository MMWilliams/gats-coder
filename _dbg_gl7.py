import sys
from pathlib import Path
sys.path.insert(0, str(Path(".").resolve()))

import tests.test_goal_loop as t
from ledger.goal_loop import GoalLoop, _end, _final_props
from ledger.journal import Journal, current_run
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

root = t._git_repo(Path("."))
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
    task_id="goal", root=root, cfg=PlanConfig(), max_episodes=5,
    memory_path=str(root / ".ledger" / t.MEMORY))
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": t.TEST_CMD,
    "backend": FakeBackend(t._respond),
}
run_dir = t.loop_dir(root, n=0)
res, exec_, jp = goal._run_repo_episode(root, run_dir,
    frozenset(["repo.clean", "tests.pass:unit", "patch.applied:target"]),
    run_kwargs=run_kwargs)
print("SUCCESS:", res.success)
print("final props:", sorted(str(p) for p in sorted(res.final_props)))
entries = current_run(Journal.read(str(jp)))
for e in entries:
    print(e.get("t"), {k: v for k, v in e.items() if k in ("final_props", "success", "steps", "reason")})
