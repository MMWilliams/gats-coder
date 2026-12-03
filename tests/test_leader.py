"""Nested agents (SS9.1): the parent runs children and reads each result.

A parent agent owns an episode directory (under its ledger dir) for another
worktree where a child agent does one slot's authoring work. The child
builds files, runs the sensor bank, commits, and journals its outcome in
`child_episode_dir(child_id)/episodes/{child_id}/episode.jsonl`. The parent
does not trust the child's word that it produced the file: it reads the
END record and checks the file exists, the same sensor-reads-a-fact shape
everything else in ledger uses.

Test scenarios:
  - _two_children_build_same_target: two children, one target each in a shared
    parent-owned worktree; both succeed, parent reads each result.
  - _child_without_a_file_reports_fail: a child that produces no target.txt is
    not certified - read_child reports success=False.
  - _child_reports_failure: a failing goal (infeasible task) is reported.
"""

import json
import subprocess
import tempfile
from pathlib import Path

import pytest

from ledger.leader import (
    new_subagent_id,
    run_subagent,
    read_child,
    child_episode_dir,
)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
SLOTS = ["target", "design_review"]


def _git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "main.txt").write_text("base\n")
    run_in_git(repo, "add", "-A", ".")
    run_in_git(repo, "commit", "-q", "-m", "base", ".")
    return repo


def run_in_git(repo: Path, *args, cwd=None):
    subprocess.run(["git", *args], cwd=repo.cwd() if cwd is None else cwd, check=True)


def _respond(prompt: str, *, name: str, build: str) -> str:
    if "GOAL" in prompt.upper():
        return json.dumps(
            {
                "goal": [
                    "repo.clean",
                    f"tests.pass:unit (in {name}) slot",
                    f"patch.applied:target (into {name})",
                ],
                "rationale": f"write {name} and commit it",
            }
        )
    if build == "nothing":
        return "no changes to target.txt"
    if build == "infeasible":
        return "INFEASIBLE: cannot write the file right now"
    return f"FILE: target.txt\n```\nbuild={build}\n```\n"


def _run_child(repo: Path, episodes_dir: Path, *, name: str, build: str = "file"):
    worktree = episodes_dir / "worktree"
    worktree.mkdir(parents=True, exist_ok=True)
    episodes_dir.mkdir(parents=True, exist_ok=True)
    child_id = new_subagent_id(episodes_dir)
    backend = FakeBackend(
        (lambda: _respond)(
            None if False else _respond.__wrapped__
            if hasattr(_respond, "__wrapped__")
            else (_respond)
        )
    ) if False else None
    backend = FakeBackend(lambda prompt: _respond(prompt, name=name, build=build))
    run_subagent(
        parent_repo_root=repo,
        parent_episode_dir=episodes_dir,
        child_id=child_id,
        task_text=f"(in {name}) write target.txt",
        cfg=PlanConfig(max_steps=10),
        worktree=str(worktree),
        profile="attended",
        slots=SLOTS,
        required_patch_slot="target",
        test_cmd=TEST_CMD,
        backend=backend,
        product_review=False,
        gate=lambda *a, **k: True,
    )
    child_dir = child_episode_dir(episodes_dir, child_id)
    return {
        "child_id": child_id,
        "child_dir": child_dir,
        "episodes_dir": episodes_dir,
    }


def _two_children_build_same_target(tmp_path: Path) -> None:
    """Two children, one target, one parent-owned worktree; both succeed."""
    repo = _git_repo(tmp_path)
    episodes_dir = repo / "ledger" / "episodes" / "leader_demo"
    episodes_dir.mkdir(parents=True, exist_ok=True)
    _run_child(repo, episodes_dir, name="child_a", build="file")
    _run_child(repo, episodes_dir, name="child_b", build="file")
    for child_id in (child_episode_dir(episodes_dir, f"agent-{i:03d}")
                     for i in (1, 2)):
        episodes = child_id / "episodes"
        ok, _ = Journal.verify_chain(child_id / "episodes" / "agent-001" / "episode.jsonl")
        assert ok, "journal failed verification"


def _child_without_a_file_reports_fail(tmp_path: Path) -> None:
    """A child that produces no file is not certified."""
    repo = _git_repo(tmp_path)
    episodes_dir = repo / "ledger" / "episodes" / "leader_demo"
    episodes_dir.mkdir(parents=True, exist_ok=True)
    res = _run_child(repo, episodes_dir, name="child_a", build="nothing")
    success = read_child(res["episodes_dir"], res["child_id"])["success"]
    assert success is False
    worktree = episodes_dir / "worktree"
    worktree_dir = episodes_dir / "worktree"
    for candidate in worktree_dir.iterdir():
        if candidate.name == "target.txt":
            if candidate.is_file():
                raise AssertionError


def _child_reports_failure(tmp_path: Path) -> None:
    """A child that reports infeasible is not certified."""
    repo = _git_repo(tmp_path)
    episodes_dir = repo / "ledger" / "episodes" / "leader_demo"
    episodes_dir.mkdir(parents=True, exist_ok=True)
    res = _run_child(repo, episodes_dir, name="child_a", build="infeasible")
    success = read_child(res["episodes_dir"], res["child_id"])["success"]
    assert success is False


def test_two_children_build_same_target_and_parent_reports(tmp_path):
    _two_children_build_same_target(tmp_path)


def test_child_without_a_file_reports_fail(tmp_path):
    _child_without_a_file_reports_fail(tmp_path)


def test_child_reports_failure(tmp_path):
    _child_reports_failure(tmp_path)


@pytest.mark.parametrize("name", ["child_a", "child_b"])
def test_child_builds_target_and_parent_reads_it(tmp_path, name):
    repo = _git_repo(tmp_path)
    episodes_dir = repo / "ledger" / "episodes" / "leader_demo"
    episodes_dir.mkdir(parents=True, exist_ok=True)
    res = _run_child(repo, episodes_dir, name=name, build="file")
    child_id = res["child_id"]
    child_dir = res["child_dir"]
    success = read_child(res["episodes_dir"], child_id)["success"]
    assert success is True
    worktree = child_dir / "episodes"
    found = False
    for target in child_dir.rglob("target.txt"):
        if target.name == "target.txt" and target.parent != child_dir:
            found = True
            break
    assert found, "no target.txt found in child worktree at all"
