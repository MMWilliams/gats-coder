import sys, json, subprocess, tempfile
from pathlib import Path

ROOT = r"C:\Users\reese\gits-coder"
sys.path.insert(0, ROOT)
sys.path.insert(0, r"C:\Users\reese\gits-coder")
from ledger.goal_loop import GoalLoop, is_goal, _final_props, _end, _next_edge
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

TEST_CMD = ["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"]
MEMORY = "memory.jsonl"

def _git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git","init","-q"],cwd=repo,check=True)
    subprocess.run(["git","config","user.name","test"],cwd=repo,check=True)
    subprocess.run(["git","config","user.email","test@test"],cwd=repo,check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git","add","-A"],cwd=repo,check=True)
    subprocess.run(["git","commit","-q","-m","base"],cwd=repo,check=True)
    return repo

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

tmp = Path(tempfile.mkdtemp())
root = _git_repo(tmp)
cfg = PlanConfig()
memory = str(root/".ledger"/MEMORY)
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal", root=root, cfg=cfg, max_episodes=2, memory_path=memory)
run_kwargs = {"gate": lambda *a,**k: True, "slots":["target"], "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}

print("=== run 1 ===")
n1 = goal.run(warm=True, **run_kwargs)
print("n1=", n1)
print("goal.run returned type:", type(n1))
dg = goal.read_digest()
print("what_is_true:", sorted(list(dg.what_is_true)))
print("is_goal(repo.clean, tests.pass):", is_goal(["repo.clean","tests.pass:unit"], set(list(dg.what_is_true))))
ep = root/".ledger"/"episodes"
print("episodes dir:", [p.name for p in ep.iterdir()])
run_dir = ep/"loop"
jp = run_dir/"run.jsonl"
print("journal path:", jp, exists=True)
from ledger.journal import Journal, current_run
if jp.exists():
    entries = current_run(Journal.read(str(jp)))
    ends = [e for e in entries if isinstance(e,dict) and e.get("t")=="END"]
    for e in ends:
        print("END final_props:", sorted(list(e.get("final_props",[]))), "success:", e.get("success"))
print("final_props:", sorted(list(_final_props(jp))))
print("n1>=1:", n1>=1)
