import json, subprocess, tempfile, os
from pathlib import Path
from ledger.leader import (new_subagent_id, run_subagent, read_child)
from ledger.journal import Journal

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
subprocess.run(["git","init","-q"], cwd=repo, check=True)
subprocess.run(["git","config","user.name","t"], cwd=repo, check=True)
subprocess.run(["git","config","user.email","t@t"], cwd=repo, check=True)
(repo/"main.txt").write_text("base\n")
subprocess.run(["git","add","-A"], cwd=repo, check=True)
subprocess.run(["git","commit","-q","-m","b"], cwd=repo, check=False)

episodes = tmp / "episodes" / "demo" / "leader_demo"
worktree = episodes / "worktree"
worktree.mkdir(parents=True)
cid = new_subagent_id(episodes)

res = run_subagent(parent_repo_root=repo, parent_episode_dir=episodes,
    child_id=cid, task_text="create target.txt",
    cfg=__import__("ledger.planner", fromlist=["PlanConfig"]).PlanConfig(max_steps=10),
    worktree=str(worktree), profile="attended", slots=SLOTS,
    required_patch_slot="target",
    backend=__import__("ledger.llm", fromlist=["FakeBackend"]).FakeBackend(lambda p: _respond(p, build="file")),
    product_review=False, gate=lambda *a, **k: True)
r, exec_, jpath = res
print("=== run 1 file ===")
print("EpisodeResult.success:", r.success)
print("journal_path:", jpath)
cd = child_episode_dir(episodes, cid)
print("queue:", list((cd/"queue").glob("*.patch")))
print("applied:", list((cd/"applied").glob("*")))
print("worktree files:", [p.name for p in (cd/"worktree").iterdir()])
print("--- journal entries t in END/ESCALATION ---")
for e in Journal.read(str(cd/"episode.jsonl")):
    if e.get("t") in ("END","ESCALATION"):
        print(e.get("t"), dict((k,v) for k,v in e.items() if k not in ("t","steps")), flush=True)
print("read_child:", read_child(episodes, cid))
