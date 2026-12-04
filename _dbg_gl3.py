import json, subprocess, tempfile
from pathlib import Path
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

root = None
count = {"n": 0}

def _respond(prompt):
    print("=== BACKEND PROMPT ===")
    print(prompt[:2000], "...")
    print("=== END PROMPT ===")
    count["n"] += 1
    up = prompt.upper()
    if "GOAL" in up:
        print("-> goal")
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"write target.txt and commit it"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        print("-> propose")
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip('[]{} "').lower():
        print("-> runsuite response")
        return json.dumps({"ok":True})
    print("-> patch")
    return "FILE: target.txt\n```\nHello World\n```\n"

def _git_repo():
    global root
    root = Path(tempfile.mkdtemp()) / "repo"; root.mkdir()
    (root / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git","init","-q"],cwd=root,check=True)
    subprocess.run(["git","config","user.name","test"],cwd=root,check=True)
    subprocess.run(["git","config","user.email","test@test"],cwd=root,check=True)
    (root / "target.txt").write_text("base\n")
    subprocess.run(["git","add","-A"],cwd=root,check=True)
    subprocess.run(["git","commit","-q","-m","base"],cwd=root,check=True)
    return root

root = _git_repo()
memory = str(root / ".ledger" / "memory.jsonl")
cfg = PlanConfig(max_steps=5)
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal", root=root, cfg=cfg, max_episodes=1, memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots":["target"],"test_cmd":TEST_CMD,"backend":FakeBackend(_respond)}
n1 = goal.run(warm=False, **run_kwargs)
print("n1 =", n1)
dg = goal.read_digest()
print("what_is_true =", dg.what_is_true)
print("is_goal clean,pass =", is_goal(["repo.clean","tests.pass:unit"], set(dg.what_is_true)))
