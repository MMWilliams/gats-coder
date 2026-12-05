import json, subprocess, tempfile, sys, os
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    def run(*a, cwd):
        subprocess.run(["git"] + list(a), cwd=cwd, check=True, capture_output=True)
    run("init", "-q", cwd=repo)
    run("config", "user.name", "test", cwd=repo)
    run("config", "user.email", "test@test", cwd=repo)
    (repo / "target.txt").write_text("base\n")
    run("add", "-A", cwd=repo)
    run("commit", "-q", "-m", "base", cwd=repo)
    return repo


def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                     "patch.applied:target"],
                           "rationale": "write target.txt and commit them"})
    if "PROPOSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n`\nHello World\n`\n"


def loop(warm, max_episodes, task_goal):
    from ledger.goal_loop import GoalLoop, is_goal
    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig
    from ledger.journal import Journal

    root = _git_repo(Path(tempfile.mkdtemp()))
    memory = str(root / ".ledger" / MEMORY)
    cfg = PlanConfig()
    goal = GoalLoop(task_goal, task_id="goal", root=root, cfg=cfg,
                    max_episodes=max_episodes, memory_path=memory)
    lkw = dict(gate=lambda *a, **k: True, slots=["target"], test_cmd=TEST_CMD,
               backend=FakeBackend(_respond))
    n = goal.run(warm=warm, **lkw)
    d = goal.read_digest()
    print("warm=%s  run() returned n=%d  (max=%d)" % (warm, n, max_episodes))
    print("  digest.is_goal:", is_goal(["repo.clean", "tests.pass:unit"],
                                         set(d.what_is_true)))
    print("  digest what_is_true =", sorted(d.what_is_true))
    print("  digest next=", repr(d.next), "success=", d.success)
    print("  END final_props:", _last_final(root))
    print()


def _last_final(root):
    from ledger.journal import current_run
    ep = sorted((root / ".ledger" / "episodes").glob("loop*"))[-1]
    jp = ep / "episode.jsonl"
    try:
        entries = current_run(_all(jp))
    except Exception:
        return None
    for e in reversed(entries):
        if e.get("t") == "END":
            return e.get("final_props")
    return None


def _all(jp):
    from ledger.journal import Journal
    return list(Journal.read(str(jp)))


if __name__ == "__main__":
    warm = bool("-warm" in sys.argv)
    task_goal = (["repo.clean", "tests.pass:unit"]
                 if not warm else
                 ["repo.clean", "tests.pass:unit", "patch.applied:target"])
    goal = ["repo.clean", "tests.pass:unit"]
    if warm:
        # test_warm_start_graph_between_runs: max=2, then warm again
        loop(warm=True, max_episodes=2, task_goal=goal)
        loop(warm=True, max_episodes=2, task_goal=goal)
    else:
        # test_resumable_loop: max=3, warm=False; expect n1==1, goal met, n2==1
        loop(warm=False, max_episodes=6, task_goal=goal)
