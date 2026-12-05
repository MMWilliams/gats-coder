import json, os, subprocess, tempfile, sys
from pathlib import Path
from ledger.goal_loop import GoalLoop
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig, compile_goal
from ledger import executor

TEST_CMD = ["python", "-m", "pytest", "tests\\test_goal_loop.py", "-q", "--no-header"]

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

def git_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    (path / ".gitignore").write_text("*.pyc\n__pycache__ /\n")
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=path, check=True)
    (path / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=path, check=True)
    return path

tmp = Path(tempfile.mkdtemp()) / "root"; git_repo(tmp)
from ledger.journal import Journal, current_run
cfg = PlanConfig(); memory = str(tmp / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=tmp, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
goal.run(warm=True, **run_kwargs)
print("=== full journal of each episode ===")
for ep in (tmp / ".ledger" / "episodes").glob("episode.jsonl"):
    print("###", ep)
    entries = current_run(Journal.read(str(ep)))
    for e in entries:
        t = e.get("t")
        if t in ("PLAN","GATE","EXEC","OBSERVE","END","ESCALATION"):
            print("-----", t)
            for k,v in e.items():
                if k != "t":
                    val = json.dumps(v) if isinstance(v,(list,dict)) else str(v)
                    print(f"   {k}: {val[:200]}")
