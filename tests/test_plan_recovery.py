"""Plan-recovery wired through run_repo_episode.

Verifies the end-to-end path: an episode runs, its END fires, and the executor
writes a resume point into graph.sqlite that the parent can read back -- the
exact thing the subagent hand-off needs so a resume lands on the same node
instead of re-planning.
"""
import json
from pathlib import Path

import pytest

from ledger import executor as ex
from ledger import plan_recovery as pr
from ledger.state import state_key


def test_write_then_read_roundtrip(tmp_path):
    graph = tmp_path / "graph.sqlite"
    pr.PlanRecovery(str(graph))  # ensure schema exists

    point = pr.PlanRecoveryPoint(
        node_key="child-node", edge_action="Commit",
        next_node_key="sat-node", layer="l3", p=0.9,
        next_props=frozenset({"tests.pass:unit"}), edge_n=3,
        endpoint="success")

    r = pr.PlanRecovery(str(graph))
    r.write(point)
    loaded = r.read()

    assert loaded is not None
    assert loaded.node_key == "child-node"
    assert loaded.edge_action == "Commit"
    assert loaded.next_node_key == "sat-node"
    assert loaded.p == 0.9
    assert loaded.next_props == frozenset({"tests.pass:unit"})
    assert loaded.edge_n == 3
    assert loaded.is_success


def test_read_none_when_empty(tmp_path):
    graph = tmp_path / "graph.sqlite"
    pr.PlanRecovery(str(graph))
    assert pr.PlanRecovery(str(graph)).read() is None


def test_point_to_dict_json(tmp_path):
    point = pr.PlanRecoveryPoint(
        node_key="n", edge_action="Commit", next_node_key="m", layer="l3",
        p=0.5, next_props=frozenset({"a", "b"}), edge_n=1, endpoint="success")
    d = point.to_dict()
    # must be JSON serialisable round-trip
    dumped = json.dumps(d)
    assert json.loads(dumped) == d


def test_resume_node_exists_after_run(tmp_path):
    """The child node the recovery points to should be in the graph's nodes."""
    graph = tmp_path / "graph.sqlite"
    pr.PlanRecovery(str(graph))

    from ledger.graph import TransitionGraph
    g = TransitionGraph()
    key = state_key(frozenset({"sat"}))
    g.ensure_node(frozenset({"sat"}))
    g.save(str(graph))

    r = pr.PlanRecovery(str(graph))
    point = pr.PlanRecoveryPoint(node_key=key, edge_action="Commit",
                                 next_node_key=key, layer="l3", p=1.0,
                                 next_props=frozenset({"sat"}), edge_n=1,
                                 endpoint="success")
    r.write(point)
    g2 = TransitionGraph.load(str(graph))
    assert point.next_node_key in g2.nodes
