import json
import subprocess
import tempfile
from pathlib import Path

from ledger import executor as ex
from ledger import plan_recovery as pr
from ledger.leader import run_subagent
from ledger.llm import FakeBackend
from ledger.journal import Journal
from ledger.planner import PlanConfig
from ledger.graph import TransitionGraph

GOAL = ["repo.clean", "tests.pass:unit", "patch.applied:target"]


def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": GOAL, "rationale": "write target.txt"})
    return "FILE: target.txt\n```\nHello World\n```\n"


def _git_repo(repo):
    (repo / ".gitignore").write_text("*.pyc\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "main.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)


def main():
    tmp = Path(tempfile.mkdtemp())
    repo = tmp / "repo"; repo.mkdir()
    _git_repo(repo)
    ep = tmp / "episodes"; ep.mkdir(parents=True, exist_ok=True)
    worktree = tmp / "worktree"; worktree.mkdir()

    run_subagent(
        parent_repo_root=repo, parent_episode_dir=ep, child_id="a001",
        task_text="create target.txt",
        cfg=PlanConfig(max_steps=10),
        worktree=str(worktree), profile="attended",
        slots=["target"], required_patch_slot="target",
        backend=FakeBackend(_respond),
        product_review=False, gate=lambda *a, **k: True)

    child_dir = ep / "a001"
    print("child files:")
    for root, _, files in os.walk(child_dir):
        for f in sorted(files):
            print("  ", os.path.relpath(os.path.join(root, f), child_dir))

    gp = str(child_dir / "graph.sqlite")
    print("graph exists:", Path(gp).exists())
    if Path(gp).exists():
        g = TransitionGraph.load(gp)
        print("nodes:", len(g.nodes), "edges:", len(g.edges))
    res = pr.read_resume(str(child_dir / "recovery.sqlite"))
    print("read_resume:", res)


if __name__ == "__main__":
    import os
    main()
