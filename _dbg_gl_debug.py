import json, subprocess, tempfile
from pathlib import Path

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"], "rationale": "x"})
    if "POSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

root = Path(tempfile.mkdtemp()) / "repo"; root.mkdir()
(root / ".gitignore").write_text("*.pyc\n__pycache__ /\n")
subprocess.run(["git", "init", "-q"], cwd=root, check=True)
subprocess.run(["git", "config", "user.name", "test"], cwd=root, check=True)
subprocess.run(["git", "config", "user.email", "test@test"], cwd=root, check=True)
(root / "target.txt").write_text("base\n")
subprocess.run(["git", "add", "-A"], cwd=root, check=True)
subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)

from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

cfg = PlanConfig(); memory = str(root / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
n1 = goal.run(warm=False, **run_kwargs)
print("n1 =", n1)
d = goal.read_digest()
print("what_is_true =", sorted(d.what_is_true))
print("next =", repr(d.next))
d2 = goal.read_digest()
print("goal digest is_goal ==", is_goal(["repo.clean","tests.pass:unit"], set(d2.what_is_true)))

print("\n=== episode dirs ===")
eps = root / ".ledger" / "episodes"
for f in sorted(eps.rglob("**/*")):
    if f.name == "episode.jsonl":
        print("episode.jsonl at", f.relative_to(eps))
        lines = f.read_text().strip().splitlines()
        types = []
        for l in lines:
            try:
                obj = json.loads(l)
                if obj.get("t") in ("END","HEADER"):
                    print("  --", obj.get("t"))
                    if obj.get("t") == "END":
                        print("     final_props:", obj.get("final_props"))
                        print("     success:", obj.get("success"))
                        print("     next:", obj.get("next"))
                types.append(obj.get("t"))
            except Exception as e:
                # TEXT line
                if f.name == "episode.jsonl":
                    print("  TEXT:", l[:200])
                types.append("TEXT")
        print("  types:", types)
print("=== memory.jsonl ===")
mp = root / ".ledger" / "memory.jsonl"
if mp.exists():
    for l in mp.read_text().strip().splitlines():
        print("  ", l[:220])
