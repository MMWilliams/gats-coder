# Experiment: does the real leader.child_works(...) child-build flow work,
# where does the child land target.txt, and do read_child/child_works read
# the journal correctly? NOT collected by pytest.
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ledger.leader import (run_subagent, child_works, read_child,
                           child_episode_dir, new_subagent_id)
from ledger.journal import Journal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

TEST_CMD = [sys.executable, "-m", "pytest", "-q", "--no-header",
            "-p", "no:cacheprovider"]


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                    check=True)


def make_repo(tmp):
    repo = tmp / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    git("init", "-q", cwd=repo)
    git("config", "user.name", "test", cwd=repo)
    git("config", "user.email", "test@test", cwd=repo)
    (repo / "main.txt").write_text("base\n")
    git("add", "-A", cwd=repo)
    git("commit", "-q", "-m", "base", cwd=repo)
    return repo


def make_responder(content):
    def respond(prompt):
        if "GOAL" in prompt.upper():
            import json
            return json.dumps(
                {"goal": ["repo.clean", "tests.pass:unit",
                          "patch.applied:target"],
                 "rationale": "write target.txt and commit"})
        return f"FILE: target.txt\n```\n{content}\n```\n"
    return respond


def _run_child(repo, episodes_dir, content, worktree_path, use_run_subagent):
    episodes_dir.mkdir(parents=True, exist_ok=True)
    child_id = new_subagent_id(episodes_dir)
    print(f"  child_id={child_id}  worktree={worktree_path}")
    if use_run_subagent:
        run_subagent(parent_repo_root=repo, parent_episode_dir=episodes_dir,
                     child_id=child_id,
                     task_text=f"create the target file target.txt with content "
                               f"{content}",
                     cfg=PlanConfig(max_steps=10), worktree=str(worktree_path),
                     profile="attended", slots=["target"],
                      required_patch_slot="target", test_cmd=TEST_CMD,
                      backend=FakeBackend(make_responder(content)),
                      product_review=False, gate=_gate)
    else:
        # Mirror the real child_works path so we can see its journal lookup
        child_works(parent_repo_root=repo, parent_episode_dir=episodes_dir,
                    child_id=child_id,
                    task_text=f"create the target file target.txt with content "
                              f"{content}",
                    cfg=PlanConfig(max_steps=10), worktree=str(worktree_path),
                    profile="attended", slots=["target"],
                     required_patch_slot="target", test_cmd=TEST_CMD,
                     backend=FakeBackend(make_responder(content)),
                     product_review=False, gate=_gate)
    work = child_episode_dir(episodes_dir, child_id)
    print(f"  child_episode_dir(episodes_dir, child_id) = {work}")
    for rel in (work / "episode.jsonl",
                work / child_id / "episode.jsonl",
                work / "worktree" / "target.txt",
                work / "worktree" / "child_worktree" / "target.txt"):
        print(f"    candidate {rel}: exists={rel.exists()}")


def _gate(*a, **k):
    return True



with tempfile.TemporaryDirectory() as td:
    for label, content in [("run_subagent", "hello"),
                           ("child_works", "world")]:
        tmp = Path(td) / ("tmp_" + str(hash(content)))
        tmp.mkdir()
        repo = make_repo(tmp)
        worktree_path = tmp / "repo" / "worktree"
        worktree_path.mkdir()
        episodes_dir = tmp / "episodes" / "leader_test"
        print(f"\n=== {label} ===")
        _run_child(repo, episodes_dir, content, worktree_path,
                   use_run_subagent=(label == "run_subagent"))
        print("--- walk of episodes_dir ---")
        for p in sorted(episodes_dir.rglob("*")):
            kind = "DIR " if p.is_dir() else "FILE"
            print(f"  {kind} {p.relative_to(episodes_dir)}")
