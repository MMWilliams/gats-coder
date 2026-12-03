import json, tempfile
from pathlib import Path
import subprocess
from ledger.leader import run_subagent, read_child, new_subagent_id, child_episode_dir
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

def respond(prompt, *, build):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"ok"})
    if build=="infeasible": return "INFEASIBLE: cannot write the file right now"
    if build=="nothing": return "no changes to target.txt"
    return "FILE: target.txt\n```\n>Hello World\n```\n"

def run(build,name):
    tmp = Path(tempfile.mkdtemp())
    repo = tmp/"repo"; repo.mkdir()
    (repo/".gitignore").write_text(".pyc\n")
    for c in ["user.name","user.email"]:
        subprocess.run(["git","config",c,"test@test",str(repo)],check=True)
    (repo/"main.txt").write_text("base\n")
    tmp/=None;
    subprocess.run(["git","init","-q",str(repo)],cwd=repo,check=True)
    subprocess.run(["git","add","-A"],cwd=repo,check=True)
    subprocess.run(["git","commit","-q","-m","base"],cwd=repo,check=True)
    ep = tmp/"episodes"/"ld"; ep.mkdir(parents=True)
    wt = ep/(name+"_wt"); wt.mkdir(parents=True,exist_ok=True)
    cid = new_subagent_id(ep)
    run_subagent(parent_repo_root=repo, parent_episode_dir=ep, child_id=cid,
                 task_text="create target.txt", cfg=PlanConfig(max_steps=10),
                 worktree=str(wt), profile="attended", slots=["target"],
                 required_patch_slot="target",
                 backend=FakeBackend(lambda p,b=build: respond(p,b)),
                 product_review=False, gate=lambda *a,**k:True)
    cd = child_episode_dir(ep,cid)
    rec = read_child(ep,cid)
    print(name,build,"-> success:",rec["success"],"steps:",rec.get("steps"))
    entries = Journal.read(str(cd/"episode.jsonl"))
    for e in entries:
        if e.get("t") in ("END","ESCALATION"):
            print("   ",e["t"],"success=",e.get("success"),{"a":e.get("added")})

run("infeasible","a")
run("nothing","b")
run("file","c")
