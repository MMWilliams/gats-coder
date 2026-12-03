import subprocess, sys, json, tempfile
from pathlib import Path

sys.path.insert(0, r'C:\Users\reese\gats-coder')
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.memory import MemoryLog
from ledger.journal import Journal, current_run

TEST_CMD = ["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"]

def _git_repo(root):
    repo = root / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    (repo / "target.txt").write_text("base\n")
    for kw in (["init","-q"],["config","user.name","test"],["config","user.email","test@test"],
               ["add","-A"],["commit","-q","-m","base"]):
        subprocess.run(["git","-C",str(repo),*kw], capture_output=True)
    return repo

def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE" in up:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

_root = Path(tempfile.gettempdir())/"debuggoal3"
_root.mkdir(parents=True, exist_ok=True)
root = _git_repo(_root)
memory = str(root/".ledger"/"memory.jsonl")
cfg = PlanConfig()
run_kwargs = {"gate": lambda *a, **k: True, "slots":["target"], "backend":FakeBackend(_respond)}
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal",
                root=root, cfg=cfg, max_episodes=2, memory_path=memory)

print("=== RUN 1 (empty graph) ===")
n1 = goal.run(warm=True, **run_kwargs)
print("n1:", n1)
print("run1 returned:", type(n1))
g_root = goal.digest_at(root)
print("goal digest root:", g_root)
dg = goal.read_digest()
print("digest after n1:", dg.to_dict())
print("is_goal(repo.clean,tests.pass):", is_goal(["repo.clean","tests.pass:unit"], set(dg.what_is_true)))

print("=== RUN 2 (warm graph) ===")
n2 = goal.run(warm=True, **run_kwargs)
print("n2:", n2)
dg2 = goal.read_digest()
print("digest after n2:", dg2.to_dict())
print("has tests.pass:unit:", "tests.pass:unit" in dg2.what_is_true)
