import json, subprocess, tempfile, os
from pathlib import Path
from ledger.leader import (new_subagent_id, run_subagent, child_works,
                           read_child, child_episode_dir)

SLOTS = ["target"]
FULL_GOAL = ["repo.clean", "tests.pass:unit", "patch.applied:target"]

def _respond(prompt, *, build):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": FULL_GOAL, "rationale": "x"})
    if build == "nothing":
        return "no changes to target.txt"
    if build == "infeasible":
        return "INFEASIBLE"
    return "FILE: target.txt\n```\nHello\n```\n"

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
import ledger.planner as planner
from ledger.llm import FakeBackend

def run(build, wt):
    res = run_subagent(parent_repo_root=repo, parent_episode_dir=episodes,
        child_id=cid, task_text="create target.txt",
        cfg=planner.PlanConfig(max_steps=10),
        worktree=str(wt), profile="attended", slots=SLOTS,
        required_patch_slot="target",
        backend=FakeBackend(lambda p: _respond(p, build=build)),
        product_review=False, gate=lambda *a, **k: True)
    rec = read_child(episodes, cid)
    wd = wt if isinstance(wt, Path) else episodes / wt
    print("="*50)
    print(f"build={build} worktree={wt}")
    print(f"  success={rec['success']} reason={rec.get('reason')!r} steps={rec.get('steps')}")
    print(f"  worktree exists: {wd.exists()}")
    print(f"  worktree/.git exists: {(wd/'.git').exists()}")
    print(f"  worktree/target.txt exists: {(wd/'target.txt').exists() if wd.exists() else 'NE'}")
    print(f"  applied markers in episodes:")
    apdir = episodes / "agent-001" / "applied"
    if apdir.exists():
        for p in apdir.rglob("*"):
            print(f"    {p.relative_to(episodes)}")
    else:
        print("    (no applied dir)")
    return rec

r1 = run("file", worktree)
r2 = run("nothing", worktree)
