import sys, tempfile, subprocess, json
from pathlib import Path
sys.path.insert(0, ".")
from ledger.leader import (run_subagent, child_works, read_child,
                           child_episode_dir, new_subagent_id)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig


def git(*a, cwd):
    subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True)


def make_repo(tmp):
    repo = tmp / "repo"; repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n")
    git("init", "-q", cwd=repo); git("config", "user.name", "t", cwd=repo)
    git("config", "user.email", "t@t", cwd=repo)
    (repo / "main.txt").write_text("base\n")
    git("add", "-A", cwd=repo); git("commit", "-q", "-m", "base", cwd=repo)
    return repo


def make_responder(content):
    import json
    def respond(p):
        if "GOAL" in p.upper():
            return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
              "patch.applied:target"], "rationale": "build target.txt"})
        return "FILE: target.txt\n```\ndone\n```\n"
    return respond


def gate(*a, **k):
    return True


with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    repo = make_repo(tmp)
    wt = tmp / "repo" / "worktree"; wt.mkdir()
    ep = tmp / "episodes" / "leader_test"
    cid = new_subagent_id(ep)
    result, executor, epdir = run_subagent(parent_repo_root=repo.resolve(),
                 parent_episode_dir=ep, child_id=cid,
                 test_cmd=[sys.executable, "-m", "pytest", "-q"],
                 cfg=PlanConfig(max_steps=10), worktree=str(wt),
                 profile="attended", slots=["target"],
                 required_patch_slot="target",
                 backend=FakeBackend(make_responder("hello")),
                 product_review=False, gate=gate)
    work = child_episode_dir(ep, cid)
    jpath = ep / cid / "episode.jsonl"
    print("journal:", jpath)
    for ln in jpath.read_text().splitlines():
        if not ln.strip():
            continue
        e = json.loads(ln)
        print("  t=%s" % e.get("t"),
              "ok=%s" % e.get("success"),
              "reason=%s" % json.dumps(e.get("reason"))[:120])
    print("worktree target.txt exists:",
          (work / "worktree" / "target.txt").exists())
    print("read_child(ep,cid):", read_child(ep, cid))
    cw = child_works(parent_repo_root=repo.resolve(),
             parent_episode_dir=ep, child_id=cid,
             test_cmd=[sys.executable, "-m", "pytest", "-q"],
             cfg=PlanConfig(max_steps=10), worktree=str(wt),
             profile="attended", slots=["target"],
             required_patch_slot="target",
             backend=FakeBackend(make_responder("hello")),
             product_review=False, gate=gate)
    print("child_works():", cw)
