import json, tempfile
from pathlib import Path
import subprocess
from ledger.leader import (
    run_subagent, run_repo_episode, read_child, new_subagent_id, child_episode_dir,
)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal
from ledger.replay import replay


def respond(prompt, *, build):
    if "GOAL" in prompt.upper():
        return json.dumps(
            {"goal": ["repo.clean", "tests.pass:unit",
                      "patch.applied:target"], "rationale": "ok"})
    if build == "infeasible":
        return "INFEASIBLE: cannot write the file right now"
    if build == "nothing":
        return "no changes to target.txt"
    if build == "file":
        return "FILE: target.txt\n```\nHello World\n```\n"
    return "no changes to target.txt"


def build_repo(tmp):
    repo = tmp / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "main.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo


def one(build, name, tmp, ep):
    worktree = ep / (name + "_wt")
    worktree.mkdir(parents=True, exist_ok=True)
    child_id = new_subagent_id(ep)
    run_subagent(
        parent_repo_root=build_repo(tmp),
        parent_episode_dir=ep,
        child_id=child_id,
        task_text="create target with content Hello World",
        cfg=PlanConfig(max_steps=10),
        worktree=str(worktree),
        profile="attended",
        slots=["target"],
        required_patch_slot="target",
        backend=FakeBackend(lambda p: respond(p, build=build)),
        product_review=False,
        gate=lambda *a, **k: True,
    )
    cd = child_episode_dir(ep, child_id)
    rec = read_child(ep, child_id)
    print("%-12s success=%s steps=%s reason=%r"
          % (b, rec["success"], rec.get("steps"), rec.get("reason", "")))
    entries = Journal.read(str(cd / "episode.jsonl"))
    for e in entries:
        if e.get("t") in ("END", "ESCALATION"):
            print("    %-10s success=%s" % (e["t"], e.get("success")))
    ok, err = Journal.verify_chain(str(cd / "episode.jsonl"))
    print("    verify_chain ok=%s err=%r" % (ok, err))
    r = replay(str(cd / "episode.jsonl"))
    print("    replay ok=%s steps=%s mismatches=%r"
          % (r.ok, r.steps_compared, r.mismatches))
    print("    file:", (cd / "worktree" / "target.txt").exists())
    return child_id


tmp = Path(tempfile.mkdtemp())
ep = tmp / "episodes" / "demo"
ep.mkdir(parents=True)
for b in ("infeasible", "nothing", "file"):
    one(b, b, tmp, ep)
