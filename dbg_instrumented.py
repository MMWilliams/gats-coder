"""Instrument the goal loop run to see the two iterations."""
import json, sys
from pathlib import Path

sys.path.insert(0, "tests")
from test_goal_loop import _git_repo, _respond  # noqa
from ledger.goal_loop import GoalLoop, is_goal  # noqa
from ledger.llm import FakeBackend  # noqa
from ledger.planner import PlanConfig  # noqa
from ledger._dbg_loop import _run_episode_trace  # import helper if any

from ledger.executor import run_repo_episode

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def main():
    tmp = Path(tempfile.mkdtemp()) if False else None
    import tempfile as tf
    tmp = Path(tf.mkdtemp())
    root = _git_repo(tmp)
    memory = str(root / ".ledger" / MEMORY)
    goal = ["repo.clean", "tests.pass:unit", "patch.applied:target"]
    cfg = PlanConfig()
    loop = GoalLoop(goal, task_id="goal", root=root, cfg=cfg, max_episodes=2,
                    memory_path=memory)

    # Monkeypatch _run_repo_episode to print its result
    orig = loop._run_repo_episode
    def traced(*a, **k):
        res = orig(*a, **k)
        ep_res, ex, jp = res
        from ledger.goal_loop import _final_props, _success, _next_edge
        print("  [run] dir=%s" % a[1])
        print("  [run] success=%s final_props=%s steps=%d plan=%s" % (
            ep_res.success, sorted(ep_res.final_props), ep_res.steps, ep_res.plan))
        print("  [run] _final_props=%s" % sorted(_final_props(jp)))
        print("  [run] _success=%s next=%r" % (_success(jp), _next_edge(jp)[0]))
        return res
    loop._run_repo_episode = traced

    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
    }
    print("=== RUN warm=True ===")
    n1 = loop.run(warm=True, **run_kwargs)
    d = loop.read_digest()
    print("n1:", n1)
    print("goal:", goal)
    print("digest goal:", d.goal)
    print("what_is_true:", sorted(d.what_is_true))
    print("next=%r success=%s" % (d.next, d.success))


if __name__ == "__main__":
    main()
