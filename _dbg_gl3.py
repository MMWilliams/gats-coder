import sys, json
from pathlib import Path
sys.path.insert(0, str(Path().resolve()))

import tests.test_goal_loop as t
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run
from ledger.goal import GoalContract

root = t._git_repo(Path(tempfile.mkdtemp()))
memory = str(root / ".ledger" / "memory.jsonl")
goal_props = ["repo.clean", "tests.pass:unit", "patch.applied:target"]

goal = GoalLoop(goal_props, task_id="goal", root=root, cfg=PlanConfig(), max_episodes=5, memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": t.TEST_CMD,
    "backend": FakeBackend(t._respond),
}

run_dir = t.loop_dir(root, n=0)
before = set(goal.read_digest().what_is_true)
print("before:", before)
res, exec_, jp = goal._run_repo_episode(
    root, run_dir, frozenset(goal_props), [],
    cfg=PlanConfig(), gate=run_kwargs["gate"], slots=["target"],
    test_cmd=t.TEST_CMD, backend=FakeBackend(t._respond), write_resume_point=True)
print("final props:", sorted(res.final_props))
print("success:", res.success)
print("final props type:", type(res.final_props))
entries = current_run(Journal.read(str(jp)))
ends = [e for e in reversed(entries) if e.get("t") == "END"]
print("num ENDs:", len(ends))
for e in ends:
    print("  END:", {k: v for k, v in e.items() if k in ("final_props", "success", "next", "reason")})
# run loop once
n1 = goal.run(warm=True, **run_kwargs)
print("n1:", n1)
d = goal.read_digest()
print("digest goal:", d.goal)
print("digest what_is_true:", sorted(d.what_is_true))
print("is_goal(repo.clean,tests.pass):", is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))
