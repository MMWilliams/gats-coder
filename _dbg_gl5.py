import sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(".").resolve()))

import tests.test_goal_loop as t
from ledger.goal_loop import GoalLoop, is_goal, _end, _final_props
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

root = t._git_repo(Path(tempfile.mkdtemp()))
memory = str(root / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
    task_id="goal", root=root, cfg=PlanConfig(), max_episodes=99, memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": t.TEST_CMD,
    "backend": FakeBackend(t._respond),
}
res, exec_, jp = goal._run_repo_episode(
    root, root, ["repo.clean","tests.pass:unit","patch.applied:target"],
    cfg=PlanConfig(), gate=run_kwargs["gate"], slots=["target"],
    test_cmd=t.TEST_CMD, backend=FakeBackend(t._respond))
print("final_props:", sorted(str(p) for p in res.final_props))
print("success:", res.success)
print("END:", _end(jp))
print("final_props(journal):", _final_props(jp))
print("is_goal after:", is_goal(["repo.clean","tests.pass:unit"], _final_props(jp)))
