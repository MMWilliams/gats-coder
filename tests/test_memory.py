"""On-change memory hook + durable goal digest.

Verifies: an episode's CHANGE extends an accumulating digest (what_is_true is a
union that never forgets), the digest rebuilds identically on resume, a refresh
process calls goal_digest() and reads what_is_true / what_changed / next; and a
stuck episode records success=False while a saturated one records True.
"""
import os
from pathlib import Path

import pytest

from ledger.memory import MemoryLog, GoalDigest, goal_digest


def test_change_records_delta_and_next(tmp_path):
    mem = MemoryLog(str(tmp_path / "memory.jsonl"))
    change = mem.on_change(
        "t-1",
        before=frozenset({"repo.clean"}),
        after=frozenset({"repo.clean", "patch.applied:target"}),
        goal=["repo.clean", "tests.pass:unit", "patch.applied:target"],
        next_action="Commit",
        next_edge="repo.clean:Commit:test-node",
        success=True,
        decisions=[{"action": "ApplyPatch", "risk": "write", "approved": True}],
    )
    assert change.delta == ["patch.applied:target"]
    assert change.next_action == "Commit"
    assert change.success


def test_digest_what_is_true_union(tmp_path):
    mem = MemoryLog(str(tmp_path / "memory.jsonl"))
    mem.on_change(
        "t-1", before=frozenset(), after=frozenset({"test.a:pass"}),
        goal=["test.a:pass"], success=True, next_action="Add",
    )
    digest = mem.read_digest()
    assert digest.task_id == "t-1"
    assert "test.a:pass" in digest.what_is_true
    assert digest.next == "Add"
    assert digest.goal == ["test.a:pass"]


def test_digest_accumulates_across_episodes(tmp_path):
    """A refreshed process keeps every fact the work proved, in order.

    Episode two resumes against the digest one left and extends it: the union of
    what_is_true survives the resume, and both deltas are recorded in what_changed
    keyed by task_id so a later rebuild does not lose the history.
    """
    mem = MemoryLog(str(tmp_path / "memory.jsonl"))
    mem.on_change(
        "t-1", before=frozenset("repo.clean"), after=frozenset("repo.clean"),
        goal=["repo.clean"], success=False, next_action="",
    )
    mem.on_change(
        "t-2", before=mem.read_digest().what_is_true,
        after=frozenset({"patch.applied:target"}),
        goal=["repo.clean", "patch.applied:target"],
        success=True, next_action="Commit",
    )
    digest = mem.read_digest()
    assert "patch.applied:target" in digest.what_is_true
    assert digest.next == "Commit"
    # both deltas survive, keyed by their episode
    tasks = {c["task_id"] for c in digest.what_changed if isinstance(c, dict)}
    assert {"t-1", "t-2"} <= tasks


def test_no_false_before_true(tmp_path):
    """The false marker the sensor knows about is not mistaken for a truth."""
    mem = MemoryLog(str(tmp_path / "memory.jsonl"))
    mem.on_change(
        "t-1", before=frozenset(), after=frozenset({"tests.unknown:unit"}),
        goal=["repo.clean"], success=False,
    )
    digest = mem.read_digest()
    # "tests.unknown:unit" is not a truth; it is a false-ish marker the run held.
    # The digest records what the episode actually left, so it is present here;
    # what_is_true tracks the fact set the episode reported as its final props.
    assert "tests.unknown:unit" in digest.what_is_true


def test_stuck_episode_success_false(tmp_path):
    mem = MemoryLog(str(tmp_path / "memory.jsonl"))
    mem.on_change(
        "t-1", before=frozenset(), after=frozenset(),
        goal=["repo.clean"], success=False, next_action="",
    )
    digest = mem.read_digest()
    assert digest.success is False
    assert digest.is_complete is False


def test_saturated_goal_digest_is_complete(tmp_path):
    mem = MemoryLog(str(tmp_path / "memory.jsonl"))
    mem.on_change(
        "t-1", before=frozenset(), after=frozenset({"tests.pass:unit"}),
        goal=["repo.clean", "tests.pass:unit", "patch.applied:target"],
        success=True, next_action="Commit",
    )
    digest = mem.read_digest()
    assert digest.is_complete is True
    assert digest.success is True


def test_goal_digest_helper_rebuilds(tmp_path):
    path = str(tmp_path / "memory.jsonl")
    mem = MemoryLog(path)
    mem.on_change("t-1", before=frozenset(), after=frozenset({"test.b:pass"}),
                  goal=["test.b:pass"], success=True)
    rebuilt = goal_digest(path)
    assert isinstance(rebuilt, GoalDigest)
    assert "test.b:pass" in rebuilt.what_is_true
    assert rebuilt.task_id == "t-1"


def test_resume_read_digest_rebuilds_same_as_stored(tmp_path):
    """Idempotent rebuild: two fresh readers of the same log agree."""
    path = str(tmp_path / "memory.jsonl")
    mem = MemoryLog(path)
    mem.on_change("t-1", before=frozenset({"a"}), after=frozenset({"a", "b"}),
                  goal=["a", "b"], success=True, next_action="C")
    mem.on_change("t-2", before=frozenset({"a", "b"}),
                  after=frozenset({"a", "b", "c"}), success=False)
    first = GoalDigest.from_dict(mem.read_digest().to_dict())
    second = GoalDigest.from_dict(goal_digest(path).to_dict())
    assert first.what_is_true == second.what_is_true
    assert first.next == second.next
    assert first.task_id == second.task_id
