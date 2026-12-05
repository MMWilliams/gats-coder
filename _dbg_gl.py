import json, subprocess, sys, tempfile
from pathlib import Path
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

tmp = Path(tempfile.mkdtemp())
root = tmp / "repo"; root.mkdir()
(root / ".gitignore").write_text("*.pyc\n__pycache__/\n")
subprocess.run(["git","init","-q"],cwd=root,check=True)
subprocess.run(["git","config","user.name","test"],cwd=root,check=True)
subprocess.run(["git","config","user.email","test@test"],cwd=root,check=True)
(root / "target.txt").write_text("base\n")
subprocess.run(["git","add","-A"],cwd=root,check=True)
subprocess.run(["git","commit","-q","-m","base"],cwd=root,check=True)

def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"write target.txt and commit it"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip('[]{} "').lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

memory = str(root / ".ledger" / "memory.jsonl")
cfg = PlanConfig(max_steps=20)
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal", root=root, cfg=cfg, max_episodes=2, memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots":["target"],"test_cmd":TEST_CMD,"backend":FakeBackend(_respond)}
print("digest before:", goal.read_digest())
n1 = goal.run(warm=True, **run_kwargs)
print("n1 =", n1)
dg = goal.read_digest()
print("what_is_true =", dg.what_is_true)
print("is_goal(clean,pass) =", is_goal(["repo.clean","tests.pass:unit"], set(dg.what_is_true)))
print("-- journal END --")
ep_dir = root / ".ledger" / ".episodes"
import glob, os
dirs = []
base = root / ".ledger"
for p in base.rglob("graph.sqlite"):
    dirs.append(str(p))
print("graph files found:", dirs)
for d in base.rglob("episode.jsonl"):
    print("journal:", d)
    entries = Journal.read(str(d))
    cur = []
    for e in entries:
        if isinstance(e, dict):
            cur.append(e)
    cur = [e for e in reversed(cur)]
    prev = None
    for e in cur:
        if e.get("t") == "END":
            prev = e
            break
    print("END:", (prev or {}).get("final_props"), "success:", (prev or {}).get("success"))
    break
