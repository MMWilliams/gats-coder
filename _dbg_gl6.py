import sys
from pathlib import Path
sys.path.insert(0, str(Path(".").resolve()))

import tests.test_goal_loop as t
from ledger.goal_loop import GoalLoop, _end, _final_props
from ledger.journal import Journal, current_run
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

root = t._git_repo(Path("." if False else __import__("tempfile").mkdtemp() ))
memory = str(root / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean","tests.pass:unit"], task_id="goal", root=root,
    cfg=PlanConfig(), max_episodes=1, memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
    "test_cmd": t.TEST_CMD, "backend": FakeBackend(t._respond)}
n1 = goal.run(warm=True, **run_kwargs)
print("n1:", n1)
d = goal.read_digest()
print("what_is_true:", sorted(d.what_is_true))
print("goal:", d.goal)
print("success:", d.success)
print("next:", d.next)
_,_,jp = goal._run_repo_episode(root, __import__("tempfile").mkdtemp(),
    goal, [], cfg=PlanConfig(), gate=True,
    slots=["target"], test_cmd=t.TEST_CMD, backend=FakeBackend(t._respond))
print("final_props(journal):", _final_props(jp))
print("success(journal):", _success(jp))
end = _end(jp); print("END:", end)
