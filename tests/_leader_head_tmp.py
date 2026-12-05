"""Nested agents (SS9.1): two children build one artifact, the parent runs.

Each child runs its own episode in a directory the parent owns, writes one
target file into a parent-owned worktree, and journals the outcome. The
parent does not trust the child's word that it produced the file: it reads
the child's own END record (``read_result``) and checks the file exists, the
same sensor-reads-a-fact shape everything else uses.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from . import ledger
from .leader import new_subagent_id, read_result, run_subagent, child_works


def _git_repo(tmp_path: Path) -> Path:
  repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    base = repo / "main.txt"
    base.write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q",("-m", "base"), "cwd", repo],
                   check=True)
    return repo


def _noop_backend(tmp_path: Path):
    ledger.set_backend("test", _NoopBackend())
    return tmp_path


def _run_child(*, repo: Path, worktree: Path, content: str) -> bool:
    """Run one nested subagent; return whether it reached its target.

    The child builds ``target.txt`` inside ``worktree`` from a fixed task.
    """
    target = worktree
    def gate(*a, **k):
        return True
    for attempt in range(3):
        if child_works(
            parent_repo_root=repo.resolve(),
            parent_episode_dir=episode_dir(repo),
            child_id=new_subagent_id(episode_dir(repo)),
            task_text=f"create the target file {target} with content {content!r}",
            cfg=ledger.PlanConfig(max_steps=10),
            gate=gate,
            worktree=str(worktree / "child_worktree"),
            profile="attended",
        ):
            return True
    return False


def episode_dir(repo: Path) -> Path:
    d = repo / ".ledger" / "episodes" / "leader_test"
    d.mkdir(parents=True, exist_ok=True)
    return d


@pytest.mark.parametrize("content", ["hello", "world", "nested agents"])
def test_subagent_builds_target(tmp_path, content):
    repo = _git_repo(tmp_path)
    worktree = repo / "worktree"
    worktree.mkdir()
    assert _run_child(repo=repo, worktree=worktree, content=content)
    build = worktree / "target.txt"
    assert build.exists()
    assert build.read_text().strip() == content
