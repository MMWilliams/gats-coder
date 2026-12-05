import sys, tempfile, subprocess, json
from pathlib import Path
sys.path.insert(0, ".")
from ledger.leader import (run_subagent, child_works, read_child,
                           child_episode_dir, new_subagent_id)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig


def git(*a, cwd):
    subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True)


def make_responder(goal):
    def respond(p):
        if "GOAL" in p.upper():
            return json.dumps({"goal": goal, "rationale": "ok"})
        return f"FILE: target.txt\n```\n{goal}\n```\n"
    return respond


def gate(*a, **k):
    return True


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    repo = tmp / "repo"; repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n")
    git("init", "-q", cwd=repo); git("config", "user.name", "t", cwd=repo)
    git("config", "user.email", "t@t", cwd=repo)
    (repo / "main.txt").write_text("base\n")
    git("add", "-A", cwd=repo); git("commit", "-q", "-m", "base", cwd=repo)
    wt = tmp / "worktree"; wt.mkdir()
    ep = tmp / "ep" / "leader_test"
    cid = new_subagent_id(ep)
    run_subagent(parent_repo_root=repo.resolve(), parent_episode_dir=ep,
                 child_id=cid,
                 goal=["repo.clean", "tests.pass:unit"],
                 test_cmd=[sys.executable, "-m", "pytest", "-q"],
                 cfg=PlanConfig(max_steps=20), worktree=str(wt),
                 profile="attended",
                 backend=FakeBackend(make_responder("hello")),
                 product_review=False, gate=gate)
    jpath = ep / cid / "episode.jsonl"
    print("=== JOURNAL ===")
    for ln in jpath.read_text().splitlines():
        if ln.strip():
            print(json.dumps(json.loads(ln))[:300])
    print("=== TARGET EXISTS ===", (wt / "target.txt").exists())
    print("=== WORKDIR EXISTS ===", (ep / cid / "worktree" / "target.txt").exists())
