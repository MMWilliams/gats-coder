import json, subprocess, tempfile, os
from pathlib import Path
from ledger.leader import (new_subagent_id, run_subagent)
from ledger.journal import Journal
import ledger.skills_llm as sllm

SLOTS = ["target"]
FULL_GOAL = ["repo.clean", "tests.pass:unit", "patch.applied:target"]

def _respond(prompt, *, build):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": FULL_GOAL, "rationale": "x"})
    if build == "nothing": return "no changes to target.txt"
    if build == "infeasible": return "INFEASIBLE"
    return 'FILE: target.txt\n```\nHello\n```\n'

tmp = Path(tempfile.mkdtemp())
repo = tmp / "repo"; repo.mkdir()
(repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
subprocess.run(["git","init","-q"], cwd=repo, check=True)
subprocess.run(["git","config","user.name","t"], cwd=repo, check=True)
subprocess.run(["git","config","user.email","t@t"], cwd=repo, check=True)
(repo/"main.txt").write_text("base\n")
subprocess.run(["git","add","-A"], cwd=repo, check=True)
subprocess.run(["git","commit","-q","-m","b"], cwd=repo, check=True)

episodes = tmp / "episodes" / "demo" / "leader_demo"
worktree = episodes / "worktree"
worktree.mkdir(parents=True)
cid = new_subagent_id(episodes)

def run(build, wt):
    res = run_subagent(parent_repo_root=repo, parent_episode_dir=episodes,
        child_id=cid, task_text="create target.txt",
        cfg=__import__("ledger.planner", fromlist=["PlanConfig"]).PlanConfig(max_steps=10),
        worktree=str(wt), profile="attended", slots=SLOTS,
        required_patch_slot="target",
        backend=__import__("ledger.llm", fromlist=["FakeBackend"]).FakeBackend(lambda p: _respond(p, build=build)),
        product_review=False, gate=lambda *a, **k: True)
    print("run", build, "res.success=", res.success)
    cd = __import__("ledger.leader", fromlist=["child_episode_dir"]).child_episode_dir(episodes, cid)
    print("  queue:", list((cd/"queue").glob("*.patch")))
    print("  applied:", list((cd/"applied").glob("*")) if (cd/"applied").exists() else "MISSING")
    print("  worktree files:", list((cd/"worktree").iterdir()))
    res = __import__("ledger.leader", fromlist=["read_child"]).read_child(episodes, cid)
    print("  read_child:", res)
    return res

r1 = run("file", worktree)
print("TARGET after run1:", (worktree/"target.txt").exists())
