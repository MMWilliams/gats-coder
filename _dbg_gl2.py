import json, subprocess, tempfile
from pathlib import Path
from ledger.goal_loop import GoalLoop
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, canonical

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
    if "RunSuite" in prompt.upper():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

memory = str(root / ".ledger" / "memory.jsonl")
cfg = PlanConfig(max_steps=5)
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal", root=root, cfg=cfg, max_episodes=2, memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots":["target"],"test_cmd":TEST_CMD,"backend":FakeBackend(_respond)}
goal.run(warm=True, **run_kwargs)

base = root / ".ledger" / "episodes"
ep = base / "episode.jsonl"
print("== journal entries ==")
entries = Journal.read(str(ep))
cur = []
for e in entries:
    if isinstance(e, dict) and e.get("t") in ("HEADER","PLAN","GATE","DECISION","EXEC","OBSERVE","END"):
        cur.append(e)
for e in reversed(cur):
    print(e.get("t"), "|", list(e.keys()))
    for k in ("final_props","success","next","action","outcome","ok"):
        if k in e:
            print("   ", k, "=", json.dumps(e[k])[:200])
