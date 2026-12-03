"""Recovery point handed from a subagent child to the parent.

The ledger has, per episode:

* ``graph.sqlite`` -- the persistent state-transition graph the child learned
  into (nodes = state keys, edges = verified transitions with UCB stats), the
  GATS TranspositionTable + EdgeStat the planner reads.
* the episode journal segment -- what went, in order.

A child that finishes mid-run should be resumable from whatever it left behind
without re-planning from the start. This module defines the single, well-defined
resume point a child can give the parent: which graph node the child left the
work in plus the verified successor edge it produced. The parent reads it and
lands on the same node rather than a fresh plan.

The resume point is stored inside graph.sqlite in a dedicated ``node/edge``
pair of tables (the GATS plan-recovery layer) so all persistence is one file,
next to the graph the planner reads.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from sqlite3 import connect
from typing import Optional

from ledger.state import Props, state_key


@dataclass
class PlanRecoveryPoint:
    """A resume point: the node a child left the work in, and where it left off.

    Attributes:
        node_key:     which graph node the child's run ends in
        edge_action:  an action the child took from node_key (the successor edge)
        next_node_key: the node reached after edge_action (child's goal state if
                       it succeeded)
        layer:        which world-model layer verified the edge ("l2"/"l3")
        p:            predicted probability of the edge (1.0 once verified)
        next_props:   propositions at the child's leaf node (what to resume on)
        edge_n:       how many edges exist down this path so far
        endpoint:     "success" | "failure" | "stopped"
    """

    node_key: str
    edge_action: str
    next_node_key: str
    layer: str = ""
    p: float = 0.0
    next_props: Props = ()
    edge_n: int = 0
    endpoint: str = ""

    @property
    def is_success(self) -> bool:
        return self.is_goal_saturated

    @property
    def is_goal_saturated(self) -> bool:
        return self.edge_n > 0

    def to_dict(self) -> dict:
        return {
            "node_key": self.node_key,
            "edge_action": self.edge_action,
            "next_node_key": self.next_node_key,
            "layer": self.layer,
            "p": self.p,
            "next_props": list(self.next_props),
            "edge_n": self.edge_n,
            "endpoint": self.endpoint,
        }

    def from_dict(self, d: dict) -> "PlanRecoveryPoint":
        for k, v in d.items():
            setattr(self, k, v)
        return self

    @staticmethod
    def from_json(text: str) -> "PlanRecoveryPoint":
        return PlanRecoveryPoint.from_dict(json.loads(text))


def _table_sql(label: str) -> str:
    """Table schema for plan-recovery persistence."""
    return (
        "CREATE TABLE IF NOT EXISTS " + label
        + " (edge_id TEXT PRIMARY KEY, edge_n INT DEFAULT 0, layer TEXT DEFAULT '',"
        + " p REAL DEFAULT 0, edge_action TEXT DEFAULT '', node TEXT DEFAULT '',"
        + " next_node TEXT DEFAULT '', next_props TEXT DEFAULT '',"
        + " is_goal INT DEFAULT 0, edge_count INT DEFAULT 0)"
    )


class PlanRecovery:
    """Persist resume points inside graph.sqlite as node/edge tables.

    Instances are cheap (just a path), so callers may build a fresh one to
    write, read, or just ensure the schema exists (``PlanRecovery(path)``).
    """

    def __init__(self, graph_path: str):
        self.graph_path = graph_path

    def ensure(self) -> None:
        con = connect(self.graph_path)
        try:
            con.execute("DROP TABLE IF EXISTS node")
            con.execute("DROP TABLE IF EXISTS edge")
            con.execute(_table_sql("node"))
            con.execute(_table_sql("edge"))
            con.commit()
        finally:
            con.close()

    def write(self, point: PlanRecoveryPoint) -> str:
        """Store one resume point keyed by its node. Returns its edge_id.

        The edge is appended under the same node so the parent can walk the
        successor edge to learn what the child did and resume from it.
        """
        self.ensure()
        node_key = point.node_key
        con = connect(self.graph_path)
        try:
            edge_key = f"{node_key}:edge"
            con.execute(
                "INSERT INTO node (edge_id, node) VALUES (?, ?) "
                "ON CONFLICT(edge_id) DO UPDATE SET node=excluded.node",
                (edge_key, node_key),
            )
            edge_d = point.to_dict()
            edge_id = f"{point.edge_action}:{point.next_node_key}"
            edge_d["edge_id"] = edge_id
            is_goal = int(point.is_goal_saturated)
            con.execute(
                "INSERT INTO edge (edge_id, edge_n, layer, p, edge_action, node,"
                + " next_node, next_props, is_goal, edge_count) VALUES "
                + "(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(edge_id) DO UPDATE SET"
                + " edge_n=excluded.edge_n, layer=excluded.layer,"
                + " p=excluded.p, edge_action=excluded.edge_action,"
                + " node=excluded.node, next_node=excluded.next_node,"
                + " next_props=excluded.next_props, is_goal=excluded.is_goal,"
                + " edge_count=excluded.edge_count",
                (
                    edge_d["edge_id"], point.edge_n, point.layer, point.p,
                    point.edge_action, node_key, point.next_node_key,
                    "\n".join(sorted(point.next_props)),
                    is_goal, point.edge_n + 1,
                ),
            )
            con.commit()
        finally:
            con.close()
        return edge_d["edge_id"]

    def read(self) -> Optional[PlanRecoveryPoint]:
        """Reload the most recently stored resume point."""
        import sqlite3 as _sqlite
        con = connect(self.graph_path)
        con.row_factory = _sqlite.Row
        try:
            con.execute(_table_sql("node"))
            con.execute(_table_sql("edge"))
            con.commit()
            cur = con.execute(
                "SELECT * FROM edge ORDER BY edge_n DESC, edge_id DESC"
            ).fetchone()
        finally:
            con.close()
        if not cur:
            return None
        row = dict(cur)
        if not row.get("node"):
            return None
        endpoint = "success" if row.get("is_goal") else "stuck"
        props_raw = row.get("next_props")
        if isinstance(props_raw, (str, bytes)):
            next_props = frozenset(
                p for p in props_raw.split("\n") if p)
        else:
            next_props = frozenset(props_raw or [])
        out = PlanRecoveryPoint(
            node_key=row.get("node", ""),
            edge_action=row.get("edge_action", ""),
            next_node_key=row.get("next_node", ""),
            layer=row.get("layer", ""),
            p=float(row.get("p", 0.0) or 0.0),
            next_props=next_props,
            edge_n=int(row.get("edge_n", 0) or 0),
            endpoint=endpoint,
        )
        return out


def write_resume(graph_path: str, point: PlanRecoveryPoint, *, store=None) -> str:
    """Write one child's resume point to graph.sqlite; returns node key."""
    path = os.path.dirname(graph_path)
    if path and not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
    if not os.path.exists(graph_path):
        connect(graph_path).close()
    store = store or PlanRecovery(graph_path)
    return store.write(point)


def read_resume(graph_path: str) -> Optional[PlanRecoveryPoint]:
    """Reload the last written resume point from graph.sqlite."""
    if not os.path.exists(graph_path):
        return None
    return PlanRecovery(graph_path).read()


def edge_exists(graph_path: str, edge_id: str) -> bool:
    """Whether a resume point with that edge id was ever written."""
    con = connect(graph_path)
    try:
        con.execute(_table_sql("edge"))
        row = con.execute(
            "SELECT 1 FROM edge WHERE edge_id=?", (edge_id,)
        ).fetchone()
    finally:
        con.close()
    return bool(row)


def build_resume_point(*, graph_path, point, store=None) -> str:
    """Convenience: write ``point`` to ``graph_path`` and return the edge id.

    Mirrors the ``*_resume`` module helpers without importing both names at
    call sites, for the occasional writer that wants one call.
    """
    return write_resume(graph_path, point, store=store)
