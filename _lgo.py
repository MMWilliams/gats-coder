import json, subprocess, tempfile
from pathlib import Path
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

tmp = Path(tempfile.mkdtemp())
repo = tmp / "repo"; repo.mkdir()
(repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
(repo / "target.txt").write_text("base\n")
subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)

def respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit", "patch.applied:target"], "rationale": "x"})
    if "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"}, {"action": "ApplyPatch:target"}])
    if prompt.strip().lower() == "runsuite":
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

be = FakeBackend(respond)
mem = str(repo / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=repo, cfg=PlanConfig(), max_episodes=2,
                memory_path=mem)
n = goal.run(gate=lambda *a, **k: True, slots=["target"],
             test_cmd=["python", "-m", "pytest", "-q"], backend=be, warm=True)
print("episodes_run:", n)
n2 = goal.run(gate=lambda *a, **k: True, slots=["target"],
              test_cmd=["python", "-m", "pytest", "-q"], backend=be, warm=True)
print("resumed_episodes:", n2)
d = goal.read_digest()
print("is_goal_after_resume:",
      is_goal(["repo.clean", "tests.pass:unit", "patch.applied:target"], set(d.what_is_true)))
print("what_is_true:", sorted(d.what_is_true))
print("OK")
