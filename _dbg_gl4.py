import sys, json, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(".").resolve()))

import tests.test_goal_loop as t
from ledger.goal_loop import GoalLoop, is_goal, _final_props, _end, loop_dir
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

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
before = set(goal.read_digest().what_is_true)
run_dir = loop_dir(root, n=0)
res, exec_, jp = goal._run_repo_episode(
    root, run_dir, frozenset(goal_props), [],
    cfg=PlanConfig(), gate=run_kwargs["gate"], slots=["target"],
    test_cmd=t.TEST_CMD, backend=FakeBackend(t._respond))
print("final_props:", sorted(res.final_props))
print("success:", res.success)
print("final_props type:", type(res.final_props))
# journal END
from ledger.journal import Journal, current_run
entries = current_run(Journal.read(str(jp)))
ends = [e for e in reversed(entries) if e.get("t") == "END"]
print("END count:", len(ends))
for e in ends:
    print("  END:", e.get("final_props"), "success=", e.get("success"), "next=", e.get("next"))
print("_final_props(journal):", _final_props(jp))
print("_end(journal):", _end(jp))
