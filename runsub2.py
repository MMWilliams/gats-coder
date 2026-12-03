import sys, tempfile
from pathlib import Path
sys.path.insert(0, ".")
from ledger.leader import (run_subagent, read_child, child_episode_dir,
                           new_subagent_id, child_works)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig


def git(*a, cwd):
    import subprocess
    subprocess.run(["git", *a], cwd=cwd, capture_output=True, check=True)


def make_repo(tmp):
    repo = tmp/"repo"; repo.mkdir()
    (repo/".gitignore").write_text("*.pyc\n")
    git("init","-q",cwd=repo); git("config","user.name","t",cwd=repo)
    git("config","user.email","t@t",cwd=repo)
    (repo/"main.txt").write_text("base\n")
    git("add","-A",cwd=repo); git("commit","-q","-m","base",cwd=repo)
    return repo


def mk(content):
    import json
    def r(p):
        if "GOAL" in p.upper():
            return json.dumps({"goal":["repo.clean","tests.pass:unit",
                       "patch.applied:target"], "rationale":"w"})
        return f"FILE: target.txt\n```\n{content}\n```\n"
    return r


with tempfile.TemporaryDirectory() as td:
    tmp=Path(td); repo=make_repo(tmp)
    wt=tmp/"repo"/"worktree"; wt.mkdir()
    ep=tmp/"episodes"/"leader_test"
    cid=new_subagent_id(ep)
    print("child_id", cid)
    run_subagent(parent_repo_root=repo.resolve(), parent_episode_dir=ep,
                 child_id=cid, test_cmd=[sys.executable,"-m","pytest","-q"],
                 cfg=PlanConfig(max_steps=10), worktree=str(wt),
                 profile="attended", slots=["target"],
                 required_patch_slot="target", backend=FakeBackend(mk("hello")),
                 product_review=False)
    work=child_episode_dir(ep, cid)
    print("work dir:", work)
    print("work/episode.jsonl exists:", (work/"episode.jsonl").exists())
    print("work/cid/episode.jsonl exists:", (work/cid/"episode.jsonl").exists())
    print("read_child(work,''):", read_child(work, ""))
    print("read_child(work,cid):", read_child(work, cid))
    print("child_works result:", child_works(parent_repo_root=repo.resolve(),
         parent_episode_dir=ep, child_id=cid,
         test_cmd=[sys.executable,"-m","pytest","-q"],
         cfg=PlanConfig(max_steps=10), worktree=str(wt), profile="attended",
         slots=["target"], required_patch_slot="target",
         backend=FakeBackend(mk("hello")), product_review=False))
