import json, subprocess
import sys
from pathlib import Path
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ledger.leader import new_subagent_id, run_subagent, read_child, child_episode_dir
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

SLOTS = ["target"]
FULL = ["repo.clean", "tests.pass:unit", "patch.applied:target"]

def git_repo(root):
    repo = root/"repo"; repo.mkdir(exist_ok=True)
    (repo/".gitignore").write_text("*.pyc\n"); Path(repo/'.gitconfig' if False else repo).touch()
    g=lambda *a: subprocess.run(["git",*a],cwd=repo,check=True,capture_output=True)
    g("init","-q"); g("config","user.name","t"); g("config","user.email","t@t")
    (repo/"main.txt").write_text("base\n"); g("add","-A"); g("commit","-q","-m","base")
    return repo

def respond(p, build):
    if "GOAL" in p.upper():
        return json.dumps({"goal":FULL,"rationale":"ok"})
    if build=="nothing": return "no changes to target.txt"
    if build=="infeasible": return "INFEASIBLE: cannot write the file"
    return "FILE: target.txt\n```\nHello World\n```\n"

for build in ["file","nothing","infeasible"]:
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp); repo=git_repo(tmp)
        ep=tmp/"episodes"/"leader_demo"; ep.mkdir(parents=True)
        wt=ep/"wt"; wt.mkdir(parents=True)
        cid=new_subagent_id(ep)
        run_subagent(parent_repo_root=repo,parent_episode_dir=ep,child_id=cid,
            task_text="create target.txt",cfg=PlanConfig(max_steps=10),
            worktree=str(wt),profile="attended",slots=SLOTS,
            required_patch_slot="target",
            backend=FakeBackend(lambda p,b=build:respond(p,b)),
            product_review=False,gate=lambda *a,**k:True)
        cd=child_episode_dir(ep,cid)
        rec=read_child(ep,cid)
        tgt=cd/"worktree"/"target.txt"
        print(f"BUILD={build} success={rec['success']} steps={rec['steps']} reason={rec.get('reason')!r} file={tgt.is_file()}")
