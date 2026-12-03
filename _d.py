import subprocess, sys, tempfile, json
from pathlib import Path
from ledger.leader import run_subagent, read_child, new_subagent_id
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

def gate(*a, **k): return True

def respond(p):
    if "GOAL" in p.upper():
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"ok"})
    return "FILE: target.txt\n```\nHello World\n```\n"

tmp = Path(tempfile.mkdtemp())
repo = tmp / "repo"; repo.mkdir()
(repo / ".gitignore").write_text(".pyc\n")
subprocess.run(["git","init","-q",str(repo)],check=True)
subprocess.run(["git","config","user.name","test",str(repo)],check=True)
subprocess.run(["git","config","user.email","test@test",str(repo)],check=True)
(repo / "main.txt").write_text("base\n")
subprocess.run(["git","add","-A"],cwd=repo,check=True)
subprocess.run(["git","commit","-q","-m","base"],cwd=repo,check=True)

ep = tmp / "episodes" / "leader_demo"
target_worktree = tmp / "sharedwt"; target_worktree.mkdir(parents=True)
cid = new_subagent_id(ep)
run_subagent(parent_repo_root=repo, parent_episode_dir=ep, child_id=cid,
             task_text="make target.txt content Hello",
             cfg=PlanConfig(max_steps=10), worktree=str(target_worktree), profile="attended",
             slots=["target"], required_patch_slot="target",
             backend=FakeBackend(respond), product_review=False, gate=gate)

print("ENDPOINT read_child:", read_child(ep, cid))
print("ep/worktree/target:", (ep/"worktree"/"target.txt").exists())
print("ep/child/worktree/target:", (ep/cid/"worktree"/"target.txt").exists())
print("sharedwt/target:", (target_worktree/"target.txt").exists())
print("sharedwt children:", [p.name for p in target_worktree.iterdir()])
