import sys, os, json, subprocess, tempfile, shutil
sys.path.insert(0, '.')
from pathlib import Path
from ledger.goal_loop import GoalLoop, is_goal, _success, _final_props, _next_edge
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

def _git_repo(dirp):
    repo = Path(dirp) / "repo"; repo.mkdir(exist_ok=True)
    (repo/".gitignore").write_text("*.pyc\n")
    subprocess.run(["git","init","-q"],cwd=repo,check=True)
    subprocess.run(["git","config","user.name","test"],cwd=repo,check=True)
    subprocess.run(["git","config","user.email","test@test"],cwd=repo,check=True)
    (repo/"target.txt").write_text("base\n"); subprocess.run(["git","add","-A"],cwd=repo,check=True)
    subprocess.run(["git","commit","-q","-m","base"],cwd=repo,check=True)
    return repo

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite"==prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

tmp = Path(tempfile.mkdtemp())
root = _git_repo(tmp)
memory = str(root/".ledger"/"memory.jsonl")
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal", root=root,
                cfg=PlanConfig(), max_episodes=3, memory_path=memory)
run_kwargs = {"gate": lambda *a,**k: True, "slots":["target"], "test_cmd":["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"], "backend": FakeBackend(_respond)}
n1 = goal.run(warm=True, **run_kwargs)
print("n1:", n1)
d = goal.read_digest()
print("goal:", d.goal)
print("what_is_true:", sorted(d.what_is_true))
print("is_goal:", is_goal(["repo.clean","tests.pass:unit"], set(d.what_is_true)))
print("success:", d.success, "next:", d.next)

# inspect the journal END
ep = root/".ledger"/"episodes"
for p in sorted(ep.glob("episode.jsonl")) + sorted(ep.glob("**/*episode.jsonl")):
    es = current_run(Journal.read(str(p)))
    for e in es:
        if isinstance(e, dict) and e.get("t")=="END":
            print("JOURNAL", p.relative_to(root), "success=", e.get("success"))
            print("  final_props:", e.get("final_props"))
            print("  next:", e.get("next"))
