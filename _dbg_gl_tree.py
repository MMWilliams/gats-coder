import json, subprocess, tempfile
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.goal_loop import GoalLoop
from ledger.planner import PlanConfig

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _respond(p):
    p = p or ""
    if "GOAL" in p.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"],
                           "rationale": "x"})
    if "POSE" in p.upper():
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == p.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

root = Path(tempfile.mkdtemp()) / "repo"
root.mkdir()
(root / ".gitignore").write_text("*.pyc\n__pycache__/\n")
subprocess.run(["git", "init", "-q"], cwd=root, check=True)
subprocess.run(["git", "config", "user.name", "test"], cwd=root, check=True)
subprocess.run(["git", "config", "user.email", "test@test"], cwd=root, check=True)
(root / "target.txt").write_text("base\n")
subprocess.run(["git", "add", "-A"], cwd=root, check=True)
subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)

cfg = PlanConfig()
memory = str(root / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=1,
                memory_path=memory)
goal.run(warm=True, gate=lambda *a, **k: True, slots=["target"],
         test_cmd=TEST_CMD, backend=FakeBackend(_respond))
print("==== TREE (excluding .git) ====")
for p in sorted(root.rglob("*")):
    rel = p.relative_to(root)
    if ".git" in rel.parts or "__pycache__" in rel.parts:
        continue
    print("  ", rel, "|" if p.is_dir() else "")
