import json, subprocess, tempfile, time
from pathlib import Path

import ledger.leader as L
from ledger.journal import Journal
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
        return "INFEASIBLE: cannot write the file right now"
    return "FILE: target.txt\n```\nHello World\n```\n"


def setup(tmp):
    repo = tmp / "rpc"; repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "main.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    episodes_dir = tmp / "episodes" / "leader_demo"
    episodes_dir.mkdir(parents=True, exist_ok=True)
    worktree = episodes_dir / "worktree"
    worktree.mkdir(parents=True, exist_ok=True)
    return repo, episodes_dir, worktree


def run(repo, episodes_dir, worktree, build):
    cid = L.new_subagent_id(episodes_dir)
    ok = L.child_works(parent_repo_root=repo, parent_episode_dir=episodes_dir,
                       child_id=cid, task_text="create target.txt",
                       cfg=PlanConfig(max_steps=10), worktree=str(worktree),
                       slots=SLOTS, required_patch_slot="target",
                       backend=FakeBackend(lambda p: _respond(p, build=build)),
                       product_review=False, gate=lambda *a, **k: True)
    cd = L.child_episode_dir(episodes_dir, cid)
    print(f"=== build={build}: child_works={ok} child_id={cid} ===")
    for e in Journal.read(str(cd / "episode.jsonl")):
        t = e.get("t")
        if t in ("STEP", "EXEC", "END", "ESCALATION"):
            extra = {k: v for k, v in e.items() if k not in ("t",)}
            print(f"  {t}: " + json.dumps(extra)[:300])
    return cd


if __name__ == "__main__":
    try:
        tmp = Path(tempfile.mkdtemp())
        repo, episodes_dir, worktree = setup(tmp)
        run(repo, episodes_dir, worktree, "file")
        print()
        _ok2, cd2 = run(repo, episodes_dir, worktree, "nothing")
    except Exception as e:
        import traceback; traceback.print_exc()
