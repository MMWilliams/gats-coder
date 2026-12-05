import json, subprocess, tempfile
from pathlib import Path
from ledger.leader import (new_subagent_id, run_subagent, child_works,
                           read_child, child_episode_dir)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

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
print("cid", cid, "worktree", worktree)

def run(build, wt):
    res = run_subagent(
        parent_repo_root=repo, parent_episode_dir=episodes, child_id=cid,
        task_text="create target.txt", cfg=PlanConfig(max_steps=10),
        worktree=str(wt), profile="attended", slots=SLOTS,
        required_patch_slot="target",
        backend=FakeBackend(lambda p: _respond(p, build=build)),
        product_review=False, gate=lambda *a, **k: True)
    rec = read_child(episodes, cid)
    print(f"build={build} wt={wt.name} -> success={rec['success']} reason={rec.get('reason')!r}")
    return rec

r1 = run("file", worktree)
print("target exists after run1:", (worktree/"target.txt").exists())
print("episodes_dir:", episodes)
import glob
for f in glob.glob(str(episodes / "**/*"), recursive=True)[:60]:
    print("  ", f.replace(str(episodes), ""))
r2 = run("nothing", worktree)

# Now look at what applied_dir check would see
from ledger.sensors import applied_dir as _applied, dir_sensor
repo2 = None
