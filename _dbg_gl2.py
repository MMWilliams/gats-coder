import sys, json
from pathlib import Path
sys.path.insert(0, str(Path().resolve()))

import tests.test_goal_loop as t
from ledger.goal_loop import GoalLoop, _end, _final_props, _success, _next_edge, loop_dir
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

tmp = Path(tempfile.mkdtemp()) if False else t.__file__
root = t._git_repo(Path(tempfile.mkdtemp()))
memory = str(root / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
    task_id="goal", root=root, cfg=PlanConfig(), max_episodes=2, memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": t.TEST_CMD,
    "backend": FakeBackend(t._respond),
}
before = set(goal.read_digest().what_is_true)
run_dir = loop_dir(root, n=0)
_, _, jp = goal._run_repo_episode(root, run_dir,
    frozenset(["repo.clean", "tests.pass:unit", "patch.applied:target"]),
    [], cfg=PlanConfig(), gate=run_kwargs["gate"], slots=["target"],
    test_cmd=t.TEST_CMD, backend=FakeBackend(t._respond))
entries = current_run(Journal.read(str(jp)))
ends = [e for e in reversed(entries) if e.get("t") == "END"]
print("END count:", len(ends))
for e in ends:
    print("final_props:", e.get("final_props"))
    print("success:", e.get("success"))
    print("next:", e.get("next"))
print("_final_props:", _final_props(jp))
print("_success:", _success(jp))
print("_next_edge:", _next_edge(jp))
# Now run the digest.record the way the loop does
goal.record(before=before, after=set(_final_props(jp)), success=_success(jp), next_action=_next_edge(jp)[0])
d = goal.read_digest()
print("digest after record: what_is_true =", sorted(d.what_is_true))
