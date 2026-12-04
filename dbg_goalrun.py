"""Trace one GoalLoop run to find the bug."""
import copy, json, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, "tests")
from test_goal_loop import _git_repo, _respond  # noqa
from ledger.goal_loop import GoalLoop, is_goal  # noqa
from ledger.llm import FakeBackend  # noqa
from ledger.planner import PlanConfig  # noqa
from ledger.memory import MemoryLog  # noqa

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def main():
    tmp = Path(tempfile.mkdtemp())
    root = _git_repo(tmp)
    memory = str(root / ".ledger" / MEMORY)
    goal = ["repo.clean", "tests.pass:unit", "patch.applied:target"]
    cfg = PlanConfig()
    goal_loop = GoalLoop(goal, task_id="goal", root=root, cfg=cfg, max_episodes=2,
                         memory_path=memory)
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
    }
    n1 = goal_loop.run(warm=True, **run_kwargs)
    d = goal_loop.read_digest()
    print("=== RUN warm=True run 1 (goal=%s) ===" % goal)
    print("n1:", n1)
    print("digest what_is_true:", sorted(d.what_is_true))
    print("is_goal(goal=clean+tests):", is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))
    print("is_goal(all):", is_goal(goal, set(d.what_is_true)))
    print("digest.next:", repr(d.next), "success:", d.success, "task_id:", d.task_id)
    print("\n--- episodes/journal ---")
    episodes = root / ".ledger" / "episodes"
    for ep in sorted(episodes.glob("*"), key=lambda p: p.stat().st_mtime):
        for jn in ep.glob("*.jsonl"):
            lines = jn.read_text().splitlines()
            print(f"--- {ep.name}/{jn.name} ({len(lines)} lines)")
            for i, line in enumerate(lines):
                try:
                    parsed = json.loads(line)
                    keys = {k: parsed[k] for k in parsed if k in ('t','final_props','success','next')}
                    print("  ", json.dumps(keys))
                except Exception as e:
                    print("  ", line[:160])
    print("\n--- memory.jsonl ---")
    ml = MemoryLog(memory)
    for i, e in enumerate(ml.entries()):
        print(f"  [{i}] t={e.get('t')} task={e.get('task_id')} end={json.dumps(e.get('end',{}))[:200]}")


if __name__ == "__main__":
    main()
