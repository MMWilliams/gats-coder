import json, subprocess, tempfile, os
from pathlib import Path
os.chdir("C:\\Users\\reese\\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal, _final_props, _success, _next_edge
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _respond(prompt):
    prompt = prompt or ""
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"], "rationale": "x"})
    if "POSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

tmp = tempfile.mkdtemp(); root = Path(tmp) / "repo"; root.mkdir()
(root / ".gitignore").write_text("*.pyc\n__pycache__/\n")
subprocess.run(["git", "init", "-q"], cwd=root, check=True)
subprocess.run(["git", "config", "user.name", "test"], cwd=root, check=True)
subprocess.run(["git", "config", "user.email", "test@test"], cwd=root, check=True)
(root / "target.txt").write_text("base\n")
subprocess.run(["git", "add", "-A"], cwd=root, check=True)
subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)

cfg = PlanConfig(); memory = str(root / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
n1 = goal.run(warm=True, **run_kwargs)
print("n1 =", n1)
d = goal.read_digest()
print("what_is_true =", sorted(d.what_is_true))
print("is_goal repo.clean & tests.pass:", is_goal(["repo.clean","tests.pass:unit"], set(d.what_is_true)))

print("\n=== episode dirs ===")
eps = (root / ".ledger" / "episodes")
for f in sorted(eps.rglob("**/*")):
    if f.name in ("episode.jsonl","graph.sqlite","recovery.sqlite","journal.jsonl"):
        print("FILE:", f.relative_to(eps))
        if f.name == "episode.jsonl":
            lines = f.read_text().strip().splitlines()
            print("    lines:", len(lines))
            # print the last END
            for l in lines:
                try:
                    obj = json.loads(l)
                    if obj.get("t") == "END":
                        print("    *** END:", json.dumps(obj)[:500])
                        print("    final_props:", obj.get("final_props"))
                        print("    success:", obj.get("success"))
                        print("    next:", obj.get("next"))
                except Exception as e:
                    pass
            # print non-JSON/other last few types
            types = []
            for l in lines[-6:]:
                try: types.append(json.loads(l).get("t"))
                except: types.append("TEXT")
            print("    last types:", types)
