"""Plan-recovery wired through run_repo_episode.

Verifies the end-to-end path: an episode runs, its END fires, and the executor
writes a resume point into graph.sqlite that the parent can read back -- the
exact thing the subagent hand-off needs so a resume lands on the same node
instead of re-planning.
"""
import json
import subprocess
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


def test_parent_reads_child_resume_point_from_graph(tmp_path):
    """A child hands the parent a resume point stored in graph.sqlite; the
    parent reads back which node it left the work in plus the verified
    successor edge (GATS TranspositionTable node + EdgeStat)."""
    from ledger.graph import TransitionGraph
    graph = tmp_path / "graph.sqlite"
    pr.PlanRecovery(str(graph))  # schema
    g = TransitionGraph()
    node_key = state_key(frozenset({"mid"}))
    leaf = state_key(frozenset({"done:True"}))
    g.ensure_node(frozenset({"mid"}))
    g.ensure_node(frozenset({"done:True"}))
    edge = g.add_edge(node_key, "Commit",
                      frozenset({"done:True"}), p=1.0, layer="l3")
    g.edges[(node_key, "Commit")] = edge
    g.save(str(graph))

    point = pr.PlanRecoveryPoint(node_key=str(node_key), edge_action="Commit",
                                 next_node_key=str(leaf), layer="l3", p=1.0,
                                 next_props=frozenset({"Done"}), edge_n=1,
                                 endpoint="success")
    rid = pr.write_resume(str(graph), point)
    assert rid == "Commit:" + str(leaf)

    # The parent lands on the node the child left it in, not re-planning from
    # the start: the recorded successor edge is the verified transition.
    resumed = pr.read_resume(str(graph))
    assert resumed is not None
    assert resumed.node_key == str(node_key)
    assert resumed.edge_action == "Commit"
    assert resumed.next_node_key == str(leaf)
    # EdgeStat survives the round trip: the child's edge is one the graph
    # carries (verified), so the parent can walk it.
    assert resumed.is_success
    assert resumed.endpoint == "success"


def test_stuck_resume_point_is_not_success(tmp_path):
    """A child that finished mid-run (endpoint 'stuck') hands up less than a
    saturated goal so the parent knows it did not reach the goal."""
    from ledger.graph import TransitionGraph
    from ledger import plan_recovery as pr

    graph = tmp_path / "graph.sqlite"
    pr.PlanRecovery(str(graph))
    g = TransitionGraph()
    g.save(str(graph))
    point = pr.PlanRecoveryPoint(node_key="child", edge_action="Attempt",
                                 next_node_key="child", layer="l2", p=0.5,
                                 next_props=frozenset(), edge_n=0,
                                 endpoint="stuck")
    pr.write_resume(str(graph), point)
    resumed = pr.read_resume(str(graph))
    assert resumed.endpoint == "stuck"
    assert not resumed.is_success


def test_write_back_lands_in_recovery_sibling(tmp_path):
    """The child's END hands the parent a resume point stored in a dedicated
    recovery.sqlite next to graph.sqlite (one file), not nested *inside* the
    graph.sqlite file -- the regression fixed by _write_resume_point."""
    graph = tmp_path / "graph.sqlite"
    pr.PlanRecovery(str(graph))
    from ledger.graph import TransitionGraph
    g = TransitionGraph()
    node_key = state_key(frozenset({"mid"}))
    leaf_key = state_key(frozenset({"done:True"}))
    g.ensure_node(frozenset({"mid"}))
    g.ensure_node(frozenset({"done:True"}))
    edge = g.add_edge(node_key, "Commit", frozenset({"done:True"}), p=1.0, layer="l3")
    g.edges[(node_key, "Commit")] = edge
    g.edges[(node_key, "Commit")].n = 1
    g.save(str(graph))

    from ledger import executor as ex
    rid = ex._write_resume_point(
        graph=g, graph_path=str(graph),
        initial=frozenset(), final_props=frozenset({"done:True"}),
        goal=[f"done:{True}"], success=True)
    # wrote back to the sibling recovery.sqlite, not nested inside graph.sqlite
    rec = tmp_path / "recovery.sqlite"
    assert rec.is_file()
    assert not (graph.parent / graph.name / "recovery.sqlite").exists()
    resumed = pr.read_resume(str(rec))
    assert resumed is not None
    assert resumed.edge_action == "Commit"
    assert resumed.next_node_key == str(leaf_key)
    assert resumed.is_success


def _git_repo(repo):
    (repo / ".gitignore").write_text("*.pyc\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "main.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)


def _respond(props):
    GOAL = ["repo.clean", "tests.pass:unit", "patch.applied:target"]
    if "GOAL" in props.upper():
        return json.dumps({"goal": GOAL, "rationale": "write target.txt"})
    return "FILE: target.txt\n```\nHello World\n```\n"


def test_run_subagent_hands_parent_resume_point(tmp_path):
    """Through leader.run_subagent, a child's END fires _write_resume_point,
    so a later parent lands on the child's terminal node instead of
    re-planning (TASK #6 hand-off)."""
    subprocess.run(["git", "config", "--global", "init.defaultBranch", "main"])
    repo = tmp_path / "repo"; repo.mkdir(); _git_repo(repo)
    ep = tmp_path / "episodes"; ep.mkdir(parents=True, exist_ok=True)
    worktree = tmp_path / "worktree"; worktree.mkdir()

    from ledger.leader import new_subagent_id, run_subagent
    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig
    import ledger.plan_recovery as pr

    child_id = new_subagent_id(ep)
    run_subagent(
        parent_repo_root=repo, parent_episode_dir=ep, child_id=child_id,
        task_text="create target.txt", cfg=PlanConfig(max_steps=10),
        worktree=str(worktree), profile="attended", slots=["target"],
        required_patch_slot="target", backend=FakeBackend(_respond),
        product_review=False, gate=lambda *a, **k: True)

    point = pr.read_resume(str(ep / child_id / "recovery.sqlite"))
    assert point is not None
    assert point.endpoint == "success"
    assert point.edge_action == "Commit"
    assert point.next_props  # the terminal node's verified props survive
    assert point.is_success  # the run ended saturated, node stays for the parent
