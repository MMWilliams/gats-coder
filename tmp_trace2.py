import sys, json, subprocess, tempfile
from pathlib import Path
sys.path.insert(0, r"C:\Users\reese\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

TEST_CMD = ["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"]
def _git_repo(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    (repo/".gitignore ").write_text("*.pyc\n__pycache__/\n"); (repo/".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git","init","-q"],cwd=repo,check=True)
    subprocess.run(["git","config","user.name","test"],cwd=repo,check=True)
    subprocess.run(["git","config","user.email","test@test"],cwd=repo,check=True)
    (repo/"task.py").write_text("print(1)"); (repo/"target.py").write_text("print(2)")
    for kw in (["add","-A"],["commit","-q","-m","base"]):
        subprocess.run(["git","-C",str(repo),*kw],capture_output=True,check=True)
    return repo
def _respond(prompt):
    up=prompt.upper()
    if "GOAL" in up: return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE" in up: return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite"==prompt.lower(): return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"
def rr(): return {"gate": lambda *a,**k: True, "slots":["target"], "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
def reset(t):
    subprocess.run(["git","-C",str(t),"reset","--hard","-q"],capture_output=True)
    subprocess.run(["git","-C",str(t),"clean","-fdxq"],capture_output=True)
def log(t):
    print("---journal---")
    for root,_,files in os.walk(t):
        for f in files:
            if f.endswith(".jsonl"):
                p=os.path.join(root,f); print(p, os.path.getsize(p),"bytes")
                try:
                    from ledger.journal import Journal,current_run
                    for e in current_run(Journal.read(p)):
                        if e.get("t")=="END": print("   END final_props=",e.get("final_props"),"success=",e.get("success"))
                except Exception as ex: print("   rd",ex)
def run(goal,rk,warm):
    n=goal.run(warm=warm,**rk)
    print("n=",n,type(n).__name__,"goal.next=",goal.digest_at().get("next"))
    return goal.digest_at()

cfg=PlanConfig()
reset(Path(r"C:\Users\reese\gats-coder\dmp1"))
tmp=Path(tempfile.mkdtemp()); root=_git_repo(tmp); memory=str(root/".ledger"/"memory.jsonl")
goal=GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],task_id="goal",root=root,cfg=cfg,max_episodes=2,memory_path=memory)
print("===WARM===")
run(goal,rr(),True); log(root)
print("what=",sorted(goal.digest_at().get("what_is_true")))
reset(Path(r"C:\Users\reese\gats-coder\dmp2"))
tmp2=Path(tempfile.mkdtemp()); root2=_git_repo(tmp2); memory2=str(root2/".ledger"/"memory.jsonl")
g2=GoalLoop(["repo.clean","tests.pass:unit"],task_id="goal",root=root2,cfg=cfg,max_episodes=3,memory_path=memory2)
print("===RESUMABLE===")
run(g2,rr(),False); log(root2)
print("what=",sorted(g2.digest_at().get("what_is_true")))
