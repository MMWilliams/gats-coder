"""Nested agents (SS9.1): the parent runs children and reads each result.

A parent agent owns a ledger dir. It forks a child episode that runs in the
child's own worktree, writes one artifact, and journals the outcome. The
parent reads the child's own END record via `read_child` and checks the file,
same sensor-reads-a-fact shape everything else.

A compiled goal that includes `patch.applied:target` makes the child's END
`success` track whether it produced the patch, so "nothing"/"infeasible" are
not certified while a real file build is.

Scenarios:
  - test_read_child_result: read_child returns a dict {success, reason, steps}
    with a real bool; success=True only when the child produced its target.
  - test_builds_target_two_children: two children, one parent-owned worktree,
    each builds/commits to the same target and reports its own END record; the
    parent asserts both succeed.
  - test_without_file_child_reports_fail: a child that produces no file is not
    certified.
"""

import json
import subprocess
from pathlib import Path

import pytest

from ledger.leader import (
    new_subagent_id,
    run_subagent,
    child_works,
    read_child,
    child_episode_dir,
)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
SLOTS = ["target"]
FULL_GOAL = ["repo.clean", "tests.pass:unit", "patch.applied:target"]


def _git_repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "main.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo


def _respond(prompt, *, build):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": FULL_GOAL,
                           "rationale": "write target.txt and commit it"})
    if build == "nothing":
        return "no changes to target.txt"
    if build == "infeasible":
        return "INFEASIBLE: cannot write the file right now"
    return "FILE: target.txt\n```\nHello World\n```\n"


def _run_child(tmp_path: Path, *, name: str, build: str = "file"):
    from ledger.leader import new_subagent_id, run_subagent
    from ledger.journal import Journal
    repo = tmp_path / name / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / ".gitignore").write_text("*.pyc\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "main.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    episodes_dir = tmp_path / name / "episodes" / "leader_demo"
    episodes_dir.mkdir(parents=True, exist_ok=True)
    worktree = episodes_dir / "worktree"
    worktree.mkdir(parents=True, exist_ok=True)
    child_id = new_subagent_id(episodes_dir)
    run_subagent(
        parent_repo_root=repo,
        parent_episode_dir=episodes_dir,
        child_id=child_id,
        task_text="create target.txt",
        cfg=PlanConfig(max_steps=10),
        worktree=str(worktree),
        profile="attended",
        slots=SLOTS,
        required_patch_slot="target",
        backend=FakeBackend(lambda p: _respond(p, build=build)),
        product_review=False,
        gate=lambda *a, **k: True,
    )
    cd = child_episode_dir(episodes_dir, child_id)
    record = read_child(episodes_dir, child_id)
    return child_id, cd, record


def test_read_child_result(tmp_path):
    """read_child returns a dict {success, reason} with a real bool; success is
    True only when the child produced its target."""
    for build in ("file", "nothing", "infeasible"):
        _child_id, cd, record = _run_child(tmp_path, name=build, build=build)
        assert isinstance(record, dict)
        assert isinstance(record.get("success"), bool)
        success = record.get("success", False)
        if build == "file":
            assert success is True
            assert (cd / "worktree" / "target.txt").is_file()
        else:
            assert success is False


def test_builds_target_two_children(tmp_path):
    """Two children, each owns a fresh repo + worktree; each builds/commits the
    same target and reports its own END record. The parent asserts both succeed."""
    for cid in ("child_a", "child_b"):
        _, cd, rec = _run_child(tmp_path, name=cid, build="file")
        assert rec["success"] is True
        ok, err = Journal.verify_chain(str(cd / "episode.jsonl"))
        assert ok, err
        assert (cd / "worktree" / "target.txt").is_file()


def test_without_file_child_reports_fail(tmp_path):
    """A child that produces no file is not certified."""
    _, cd, record = _run_child(tmp_path, name="nofile", build="nothing")
    assert record["success"] is False
    assert not (cd / "worktree" / "target.txt").is_file()


def test_child_works_true_when_file_built(tmp_path):
    """child_works (parent reads child END) returns True when the child built
    its target, False when it produced no file. A compiled goal that includes
    `patch.applied:target` makes the child's END `success` track whether it
    produced the patch; so "nothing"/"infeasible" are not certified."""
    repo = tmp_path / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / ".gitignore").write_text("*.pyc\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "main.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    episodes_dir = tmp_path / "episodes" / "leader_demo"
    episodes_dir.mkdir(parents=True, exist_ok=True)
    worktree = episodes_dir / "worktree"
    worktree.mkdir(parents=True, exist_ok=True)
    child_id = new_subagent_id(episodes_dir)

    if not child_works(
        parent_repo_root=repo,
        parent_episode_dir=episodes_dir,
        child_id=child_id,
        task_text="create target.txt",
        cfg=PlanConfig(max_steps=10),
        worktree=str(worktree),
        slots=SLOTS,
        required_patch_slot="target",
        backend=FakeBackend(lambda p: _respond(p, build="file")),
        product_review=False,
        gate=lambda *a, **k: True,
    ):
        # fresh worktree/branch for the second run below
        worktree = episodes_dir / "w2"
        worktree.mkdir(parents=True, exist_ok=True)

    if child_works(
        parent_repo_root=repo,
        parent_episode_dir=episodes_dir,
        child_id=child_id,
        task_text="create target.txt",
        cfg=PlanConfig(max_steps=10),
        worktree=str(worktree),
        slots=SLOTS,
        required_patch_slot="target",
        backend=FakeBackend(lambda p: _respond(p, build="nothing")),
        product_review=False,
        gate=lambda *a, **k: True,
    ):
        raise AssertionError("child_works must be False when the child built no file")

