"""Durable memory for `ledger`: an on-change hook plus a goal digest.

An episode's journal is the whole truth, but it is episode-scoped: when the
process is refreshed (a stop/restart months later, a fresh `run` call) there is
nothing that says *what is true, what changed, what is next* without re-reading
the entire journal from scratch. That is a slow, lossy way to resume a long run.

This module is that fast summary, written append-only so it can grow as work
accrues. It has two halves that share one file, ``memory.jsonl`` next to
``graph.sqlite``:

* an **on-change hook** (:meth:`MemoryLog.on_change`) that records, at each
  episode END, what propositions became true in this run versus the durable
  digest at that moment -- the *delta* -- plus a ``decisions`` log of the gated
  picks that drove it. A refreshed process reads the deltas to learn ``changed``
  without replaying the whole journal.
* a **goal digest** (:func:`goal_digest`, :meth:`MemoryLog.read_digest`) that
  compresses the latest episode into ``what_is_true`` (the union of every delta
  so far -- the durable facts a resume can act on), ``what_changed``, ``next``
  (the best-known next action from the persistent graph's verified successor
  edge, when one exists) and ``success`` (the episode's outcome). Same journal,
  same digest -> deterministic, so a resume rebuilds the digest the same way.

The digest is a roll-up, never a rewrite: it accumulates. Each :meth:`on_change`
re-derives the delta against the previously persisted digest and *extends* the
``what_is_true`` union, so a later process knows every fact the work proved, in
order, from whatever it last read forward.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field

from .journal import Journal, canonical

_CHANGE = re.compile(r"^(?P<base>.+?)(?:\.r(?P<n>\d+))?\.jsonl$")


@dataclass
class EpisodeChange:
    """The deltas one episode left: what became true, the next move, the pick."""

    task_id: str
    goal: list = field(default_factory=list)
    true_before: set = field(default_factory=set)
    true_after: set = field(default_factory=list)
    what_changed: list = field(default_factory=list)
    next_action: str = ""
    next_edge: str = ""
    success: bool = False
    timestamp: float = field(default_factory=time.time)
    decisions: list = field(default_factory=list)

    @property
    def delta(self) -> list:
        """Propositions newly true in this run (not already durable)."""
        return sorted(set(self.true_after) - set(self.true_before))

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "goal": list(self.goal),
            "true_before": sorted(self.true_before),
            "true_after": sorted(self.true_after),
            "what_changed": list(self.what_changed),
            "next_action": self.next_action,
            "next_edge": self.next_edge,
            "success": self.success,
            "timestamp": self.timestamp,
            "decisions": self.decisions,
        }

    @staticmethod
    def from_dict(d: dict) -> "EpisodeChange":
        return EpisodeChange(
            task_id=d.get("task_id", ""),
            goal=list(d.get("goal", ())),
            true_before=frozenset(d.get("true_before", ())),
            true_after=frozenset(d.get("true_after", ())),
            what_changed=list(d.get("what_changed", [])),
            next_action=d.get("next_action", ""),
            next_edge=d.get("next_edge", ""),
            success=bool(d.get("success", False)),
            timestamp=float(d.get("timestamp", 0.0) or 0.0),
            decisions=list(d.get("decisions", [])),
        )

    @staticmethod
    def from_json(text: str) -> "EpisodeChange":
        return EpisodeChange.from_dict(json.loads(text))


@dataclass
class GoalDigest:
    """The durable, accumulating fact + plan summary a resume can act on.

    Attributes:
        task_id:  the episode the digest was written for
        goal:          the goal contract the episodes worked toward
        what_is_true:  union of every delta so far -- facts a resume can rely on
        what_changed:  what each recent episode did to change the picture
        next:          best-known next action (from the verified successor edge)
        success:       the latest episode's outcome
        updated_at:    when it was last rewritten
    """

    task_id: str
    goal: list = field(default_factory=list)
    what_is_true: list = field(default_factory=list)
    what_changed: list = field(default_factory=list)
    next: str = ""
    success: bool = False
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "goal": list(self.goal),
            "what_is_true": sorted(self.what_is_true),
            "what_changed": list(self.what_changed),
            "next": self.next,
            "success": self.success,
            "updated_at": self.updated_at,
        }

    @staticmethod
    def from_dict(d: dict) -> "GoalDigest":
        return GoalDigest(
            task_id=d.get("task_id", ""),
            goal=list(d.get("goal", ())),
            what_is_true=list(d.get("what_is_true", ())),
            what_changed=list(d.get("what_changed", ())),
            next=d.get("next", ""),
            success=bool(d.get("success", False)),
            updated_at=float(d.get("updated_at", 0.0) or 0.0),
        )

    @staticmethod
    def from_json(text: str) -> "GoalDigest":
        return GoalDigest.from_dict(json.loads(text))

    @property
    def is_complete(self) -> bool:
        """The run succeeded and every ``tests.*`` proposition the goal aimed for
        is in ``what_is_true`` -- the signal a resume waits on before it declares
        the goal met. ``patch.applied`` / ``repo.clean`` follow a green suite, so
        they are not separate checks here; they ride on the same ``success``.
        """
        checks = [g for g in self.goal if g.startswith("tests.")]
        return self.success and all(g in self.what_is_true for g in checks)


class MemoryLog:
    """Append-only JSONL of per-episode changes + a goal digest (design memory).

    ``memory.jsonl`` is the durable stream. Its entries are either ``CHANGE``
    (one per episode: the delta + next action + gated decisions) or
    ``DIGEST`` (a re-written summary). :meth:`on_change` is the on-change hook an
    episode fires at its END; :meth:`read_digest` rebuilds the goal digest the
    same way a refreshed process would, so resume and first-run agree.
    """

    def __init__(self, path: str):
        self.path = str(path)

    def __eq__(self, other) -> bool:
        return isinstance(other, MemoryLog) and other.path == self.path

    def exists(self) -> bool:
        return os.path.exists(self.path)

    def entries(self) -> list:
        if not self.exists():
            return []
        with open(self.path, "r", encoding="utf-8") as f:
            return [json.loads(line) for line in f
                    if line.strip() and line.strip() != "{}"]

    # -- the on-change hook --------------------------------------------------
    def _ensure(self) -> None:
        parent = os.path.dirname(self.path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        if not os.path.exists(self.path):
            with open(self.path, "w", encoding="utf-8") as f:
                f.write("")

    def on_change(self, task_id: str, *, before, after,
                  goal=None, next_action: str = "", next_edge: str = "",
                  success: bool = False, decisions=None) -> EpisodeChange:
        """Record one episode's delta against the durable digest and extend it.

        `before` is the fact set true at this episode's start (the durable
        digest it resumed from, or the empty set for a fresh goal); `after` is
        what it left behind (the episode's final props). The delta is what was
        newly true -- the ``changed`` of the moment -- and it *extends* the
        accumulating digest so a later process knows every fact the work proved.
        `next_action` is the verified successor edge to carry forward; `decisions`
        are the gated picks that drove the run. Idempotent-ish over the same
        task: each call writes one CHANGE and one DIGEST entry.
        """
        self._ensure()
        change = EpisodeChange(
            task_id=task_id, goal=list(goal) if goal is not None else [],
            true_before=frozenset(before),
            true_after=frozenset(after), what_changed=list(set(after) - set(before)),
            next_action=next_action, next_edge=next_edge, success=success,
            decisions=decisions or [])
        with open(self.path, "a", encoding="utf-8", newline="\n") as f:
            entry = {"h": "", "t": "CHANGE", "goal": goal, **change.to_dict()}
            f.write(canonical(entry))
            f.write("\n")
            digest = self.digest_for(change)
            digest_entry = {"h": "", "t": "DIGEST", "change_id": len(self.entries()) + 1,
                            **digest.to_dict()}
            f.write(canonical(digest_entry))
            f.write("\n")
            f.flush()
        return change

    def digest_for(self, change: EpisodeChange) -> GoalDigest:
        """The durable digest *after* applying `change` -- what a resume would read."""
        prior = self.read_digest()
        true = set(prior.what_is_true)
        true |= set(change.true_after)
        changed = list(prior.what_changed)
        if change.what_changed:
            prior_ids = {c["task_id"] for c in changed if isinstance(c, dict)
                         and c.get("task_id") == change.task_id}
            changed = [c for c in changed if not (
                isinstance(c, dict) and c.get("task_id") == change.task_id)]
            changed.append({"task_id": change.task_id,
                            "delta": change.delta, "success": change.success})
        next_action = change.next_action or prior.next
        return GoalDigest(
            task_id=change.task_id, goal=prior.goal or list(change.goal),
            what_is_true=sorted(true), what_changed=changed, next=next_action,
            success=change.success or prior.success, updated_at=change.timestamp)

    # -- resume reads --------------------------------------------------------
    def read_digest(self) -> GoalDigest:
        """Rebuild the goal digest from the durable stream (resume or first read).

        Walks every CHANGE, applying each delta to the accumulating facts, so the
        digest a refreshed process builds equals the one the last writer left.
        Returns an empty digest if the log has none yet.
        """
        entries = self.entries()
        if not entries:
            return GoalDigest(task_id="")
        goal: list = []
        what_true: set = set()
        what_changed: list = []
        next_action = ""
        success = False
        updated_at = 0.0
        for e in entries:
            if e.get("t") == "CHANGE":
                task_id = e.get("task_id", "")
                true_after = e.get("true_after", [])
                if isinstance(true_after, str):
                    true_after = [true_after]
                what_true |= set(true_after)
                delta = e.get("what_changed")
                prior = [c for c in what_changed
                         if isinstance(c, dict) and c.get("task_id") == task_id]
                if prior:
                    for c in prior:
                        what_changed.remove(c)
                what_changed.append({"task_id": task_id, "delta": delta,
                                     "success": e.get("success", False)})
                next_action = e.get("next_action") or next_action
                success = e.get("success", False) or success
                updated_at = e.get("timestamp", updated_at)
                goal = e.get("goal", goal) or goal
        return GoalDigest(task_id=entries[-1].get("task_id", ""), goal=goal,
                          what_is_true=sorted(what_true), what_changed=what_changed,
                          next=next_action, success=success, updated_at=updated_at)


def goal_digest(memory_path: str) -> GoalDigest:
    """Convenience: rebuild the goal digest for `memory_path` (resume entry point)."""
    return MemoryLog(memory_path).read_digest()
