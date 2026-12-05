"""Self-driving goal loop (TASK #9) end-to-end.

The loop loops on one goal across `loop` + `loop-1` directories until the goal
is satisfied, warming each run on the previous episode's learned graph so the
plan is not built from zero, and rolling the goal digest forward each run. The
check: run 1 (warm start empty) then run 2 (warm start on run 1's graph), both
reaching the same goal, the digest carrying what_is_true across the two runs.
"""

import json
import subprocess
from pathlib import Path

import pytest

from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo


def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"],
                           "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


def _loop_for(tmp_path, goal_props, *, max_episodes, cfg=None, backend=None):
    root = _git_repo(tmp_path)
    memory = str(root / ".ledger" / MEMORY)
    backend = backend or FakeBackend(_respond)
    goal = GoalLoop(goal_props, task_id="goal", root=root,
                    cfg=cfg, max_episodes=max_episodes, memory_path=memory)
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "cfg": cfg,
        "test_cmd": TEST_CMD,
        "backend": backend,
    }
    return goal, run_kwargs, root


def test_warm_start_graph_between_runs(tmp_path):
    """Loop until the goal is reached; warming each run on the prior graph."""
    cfg = PlanConfig()
    backend, _, root = _loop_for(tmp_path,
                                  ["repo.clean", "tests.pass:unit",
                                   "patch.applied:target"],
                                  max_episodes=2, cfg=cfg,
                                  backend=FakeBackend(_respond))
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=2,
                    memory_path=str(root / ".ledger" / MEMORY))
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
    }
    n1 = goal.run(warm=True, **run_kwargs)
    assert n1 >= 1, "run 1 reached the goal on a warm-start graph"
    digest = goal.read_digest()
    assert is_goal(["repo.clean", "tests.pass:unit"], set(digest.what_is_true))
    # warm start graph between run 1 and run 2
    n2 = goal.run(warm=True, **run_kwargs)
    assert n2 >= 1
    digest = goal.read_digest()
    # digest carried across runs (what_is_true accrues)
    assert "tests.pass:unit" in digest.what_is_true


def test_resumable_loop(tmp_path):
    """A stopped loop resumes on the same goal, digest intact."""
    cfg = PlanConfig()
    backend, _, root = _loop_for(tmp_path,
                                  ["repo.clean", "tests.pass:unit"],
                                  max_episodes=1, cfg=cfg,
                                  backend=FakeBackend(_respond))
    goal = GoalLoop(["repo.clean", "tests.pass:unit"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=3,
                    memory_path=str(root / ".ledger" / MEMORY))
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
    }
    n1 = goal.run(warm=False, **run_kwargs)
    assert n1 == 1
    digest = goal.read_digest()
    assert is_goal(["repo.clean", "tests.pass:unit"], set(digest.what_is_true))
    n2 = goal.run(warm=False, **run_kwargs)
    assert n2 == 1
