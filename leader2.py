import json, subprocess, tempfile, os
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.goal_loop import GoalLoop, _warm_start, loop_dir
from ledger.planner import PlanConfig
from ledger import executor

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

seed = _warm_start(root, loop_dir(root, n=0))
print("seed =", seed)
res, ex, jp = goal._run_episode(
    root, loop_dir(root, n=0),
    ["repo.clean", "tests.pass:unit", "patch.applied:target"],
    TEST_CMD, cfg=cfg, gate=lambda *a, **k: True, slots=["target"],
    backend=FakeBackend(_respond), seed_graph_path=seed)
print("result type:", type(res))
print("result attrs:", [a for a in dir(res) if not a.startswith("_")])
print("success =", getattr(res, "success", None))
print("final_props =", getattr(res, "final_props", None))
print("journal path =", jp)
print("journal exists =", jp exists if False else jp)
