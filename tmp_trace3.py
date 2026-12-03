import sys, json, subprocess, tempfile, inspect
from pathlib import Path
sys.path.insert(0, r"C:\Users\reese\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal, _final_props, _success, _next_edge, goal_digest_at
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

TEST_CMD = ["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"]
def _git_repo(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir(parents=True, exist_ok=True)
    (repo/".gitignore ").write_text("*.pyc\n__pycache__/\n"); (repo/".gitignore").write_text("*.pyc\n__pycache__/\n")
    for kw in (["init","-q"],["config","user.name","test"],["config","user.email","test@test"],
               ["add","-A"],["commit","-q","-m","base"]):
        subprocess.run(["git","-C",str(repo),*kw],capture_output=True,check=True)
    return repo
def _respond(prompt):
    up=prompt.upper()
    if "GOAL" in up: return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE" in up: return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite"==prompt.strip().strip("[]{} \"").lower(): return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"
def rr(): return {"gate": lambda *a,**k: True, "slots":["target"], "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}

cfg=PlanConfig()
root=_git_repo(Path(tempfile.mkdtemp()))
memory=str(root/".ledger"/"memory.jsonl")
goal=GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],task_id="goal",root=root,cfg=cfg,max_episodes=2,memory_path=memory)
print("run sig:", inspect.signature(goal.run))
print("_run_repo_episode sig:", inspect.signature(goal._run_repo_episode))
n1=goal.run(warm=True,**rr())
print("n1=",n1)
# enumerate journals
print("=== journals ===")
ep=root/".ledger"/"episodes"
import os
for d in sorted(p for p in ep.iterdir() if p.is_dir()):
    print("dir:", d.name)
    for f in d.iterdir():
        if f.name.endswith(".jsonl"):
            entries=current_run(Journal.read(str(f)))
            for e in entries:
                if e.get("t")=="END":
                    print("   END final_props=",e.get("final_props"),"success=",e.get("success"),"next=",repr(e.get("next")))
            # read journal
            if d.name=="loop":
                jp=d/"run.jsonl"
                print("   journal _final_props:",sorted(_final_props(jp))," success:",_success(jp))
