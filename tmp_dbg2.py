import json, subprocess, tempfile, sys
from pathlib import Path
sys.path.insert(0, "C:\\Users\\reese\\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _git_repo(tmp):
    root = tmp / "repo"; root.mkdir()
    (root / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    r = lambda *a: subprocess.run(a, cwd=root, check=True)
    r("git","init","-q"); r("git","config","user.name","t"); r("git","config","user.email","t@t")
    (root/"target.txt").write_text("base\n")
    r("git","add","-A"); r("git","commit","-q","-m","base")
    return root

def _respond(prompt):
    p = prompt.upper()
    if "GOAL" in p:
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"build"})
    if "PROPOSE" in p:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" in p:
        return json.dumps({"ok":True,"failures":[],"passed":3})
    return "FILE: target.txt\n```\nHello World\n```\n"

root = _git_repo(Path(tempfile.mkdtemp()))
memory = str(root/".ledger")
g = GoalLoop(["repo.clean","patch.applied:target","tests.pass:unit"], task_id="goal", root=root, cfg=PlanConfig(), max_episodes=1, memory_path=memory+"/memory.jsonl")
g.run(warm=True, gate=lambda *a,**k:True, slots=['target'], test_cmd=TEST_CMD, backend=FakeBackend(_respond))
base = root/".ledger"/"episodes"/"loop"
print("EPISODE DIR:", base)
def walk(p):
    for c in base.rglob("*"):
        print("  ", c.relative_to(base))
print("-- files --")
walk(base)
