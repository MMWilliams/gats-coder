import json, subprocess, tempfile, os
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
res, ex, jp = goal._run_episode(
    root, goal.loop_dir(n=0),
    ["repo.clean", "tests.pass:unit", "patch.applied:target"],
    TEST_CMD, cfg=cfg, gate=lambda *a, **k: True, slots=["target"],
    backend=FakeBackend(_respond))
print("run type:", type(res).__name__)
print("success =", getattr(res, "success", None))
print("final_props =", sorted(getattr(res, "final_props", []) or []))
print("plan =", getattr(res, "plan", None))
print("journal_path returned =", jp)
print("journal_path exists =", Path(jp).exists())
jp = Path(jp)
# find END records in returned path
from ledger.journal import Journal, current_run
entries = current_run(Journal.read(str(jp)))
print("entries in returned journal:", len(entries))
for e in entries:
    if isinstance(e, dict) and e.get("t") == "END":
        print("  END final_props:", sorted(e.get("final_props", []) or []))
        print("  END success:", e.get("success"))
        print("  END next:", e.get("next"))

# now try _final_props / _next_edge / _success helpers from loop
from ledger import as_loop if False else goal_loop as gl
print("loop._final_props:", sorted(gl._final_props(jp)))
print("loop._success:", gl._success(jp))
print("loop._next_edge:", gl._next_edge(jp))
