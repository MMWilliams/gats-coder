"""Trace each loop iteration separately + a single episode."""
import json, copy, sys, tempfile
from pathlib import Path

sys.path.insert(0, "tests")
from test_goal_loop import _git_repo, _respond  # noqa
from ledger.goal_loop import GoalLoop, is_goal  # noqa
from ledger.llm import FakeBackend  # noqa
from ledger.planner import PlanConfig  # noqa
from ledger.executor import run_repo_episode

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def main():
    tmp = Path(tempfile.mkdtemp())
    root = _git_repo(tmp)
    memory = str(root / ".ledger" / MEMORY)
    goal = ["repo.clean", "tests.pass:unit", "patch.applied:target"]
    cfg = PlanConfig()
    loop = GoalLoop(goal, task_id="goal", root=root, cfg=cfg, max_episodes=2,
                    memory_path=memory)

    orig = loop._run_repo_episode
    def traced(*a, **k):
        res = orig(*a, **k)
        ep_res, ex, jp = res
        print("  [run] dir=%s" % a[1])
        print("  [run] success=%s final_props=%s steps=%d plan=%s" % (
            ep_res.success, sorted(ep_res.final_props), ep_res.steps, ep_res.plan))
        return res
    loop._run_repo_episode = traced

    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
    }
    print("=== RUN warm=True (max_episodes=2) ===")
    n1 = loop.run(warm=True, **run_kwargs)
    print("n1:", n1, "is_goal(all)=", is_goal(goal, set(loop.read_digest().what_is_true)))
    print()

    # Single episode at loop-10 from scratch
    print("=== SINGLE fresh episode at /episodes/loop-10 ===")
    run_dir = _git_repo(root) / ".ledger" / "episodes" / "loop-99"
    run_dir.mkdir(parents=True, exist_ok=True)
    res = run_repo_episode(root, run_dir, goal, TEST_CMD,
                           cfg=cfg, gate=lambda *a, **k: True,
                           slots=["target"], backend=FakeBackend(copy.deepcopy(_respond)),
                           write_resume_point=False)
    ep_res, ex, jp = res
    print("success:", ep_res.success)
    print("final_props:", sorted(ep_res.final_props))
    print("plan:", ep_res.plan)
    # journal END
    from ledger.journal import Journal, current_run
    entries = current_run(Journal.read(str(jp)))
    ends = [e for e in reversed(entries) if e.get("t") == "END"]
    if ends:
        e = ends[0]
        print("END success:", e.get("success"), "final_props:", e.get("final_props"))
    # graph
    print("graph path:", str(run_dir / "graph.sqlite"), "(exists)",
          (run_dir / "graph.sqlite").exists())


if __name__ == "__main__":
    main()
