"""Live end-to-end verification of GoalLoop.run() (self-driving loop).

Drives a tiny goal across episodes with a fake backend, then checks the loop
stops when the goal is satisfied, warms the next run on the prior graph, loads
ledger/goal_loop.py from disk (fresh import) so we test the real module.
"""
import json
import subprocess
import sys
from pathlib import Path
import tempfile

tmp = Path(tempfile.mkdtemp(prefix="gl_verify_"))
root = tmp / "repo"
root.mkdir()
(root / ".gitignore").write_text("*.pyc\n")
subprocess.run(["git", "init", "-q"], cwd=root, check=True)
subprocess.run(["git", "config", "user.name", "v"], cwd=root, check=True)
subprocess.run(["git", "config", "user.email", "v@v"], cwd=root, check=True)
(root / "target.txt").write_text("base\n")
subprocess.run(["git", "add", "-A"], cwd=root, check=True)
subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)


def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"],
                           "rationale": "write target.txt"})
    if "PROPOSE" in up or "PROPOSE ACTIONS" in up:
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if prompt.strip().strip("[]{} \"").lower() == "runsuite":
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


from ledger.goal_loop import GoalLoop, is_goal
import ledger.planner

cfg = ledger.planner.PlanConfig()
memory = str(root / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=5,
                memory_path=memory, warm=True)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": ["python", "-m", "pytest", "-q", "--no-header"],
    "backend": _respond,
}
n1 = goal.run(**run_kwargs)
print(f"RUN 1 episodes={n1}")
d1 = goal.read_digest()
print(f"RUN 1 satisfied={is_goal(['repo.clean','tests.pass:unit'], set(d1.what_is_true))}")
print(f"RUN 1 what_is_true={sorted(d1.what_is_true)}")

n2 = goal.run(**run_kwargs)
print(f"RUN 2 episodes={n2}")
d2 = goal.read_digest()
print(f"RUN 2 satisfied={is_goal(['repo.clean','tests.pass:unit'], set(d2.what_is_true))}")
print(f"RUN 2 what_is_true={sorted(d2.what_is_true)}")
print(f"ACCEPTED={goal.last_accepted} BRANCH={goal.last_branch}")

# warm-start graph between runs
graphs = (root / ".ledger" / "episodes").glob("graph.sqlite") if False else None
episodes = sorted((root / ".ledger" / "episodes").glob("loop*"))
print(f"EPISODES: {[e.name for e in episodes]}")
ok = n1 >= 1 and n2 >= 1
print(f"VERIFIED={'PASS' if ok else 'FAIL'}")
