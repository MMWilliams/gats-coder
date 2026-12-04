import sys
from pathlib import Path
sys.path.insert(0, str(Path(".").resolve()))

import tempfile
import tests.test_goal_loop as t
from ledger.goal_loop import GoalLoop, _end, _final_props
from ledger.journal import Journal, current_run
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.memory import MemoryLog

root = t._git_repo(Path(tempfile.mkdtemp()))
memory = str(root / ".ledger" / t.MEMORY)
goal = GoalLoop(["repo.clean", "tests.pass:unit"], task_id="goal", root=root,
    cfg=PlanConfig(), max_episodes=99, memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": t.TEST_CMD,
    "backend": FakeBackend(t._respond),
}
run_dir = t.loop_dir(root, n=0)
res, exec_, jp = goal._run_repo_episode(root, run_dir,
    frozenset(["repo.clean", "tests.pass:unit"]),
    run_kwargs=run_kwargs)
print("SUCCESS:", res.success)
print("final props:", sorted(str(p) for p in sorted(res.final_props)))
print("goal:", sorted(goal.goal))
entries = current_run(Journal.read(str(jp)))
for e in entries:
    print(e.get("t"), {k: v for k, v in e.items() if k in ("final_props", "success", "steps", "reason")})
