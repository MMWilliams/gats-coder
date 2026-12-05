import json, subprocess, tempfile
from pathlib import Path

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp):
    repo = tmp / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=False)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=False)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=False)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=False)
    return repo


def _prompts(goal):
    """Return an ordered list of (contains-substring, response) prompts."""
    return [
        (lambda p: "GOAL" in p.upper(),
         json.dumps({"goal": goal + ["patch.applied:target"],
                     "rationale": "wtt"})),
        (lambda p: "PROPOSE" in p.upper() or "POSE" in p.upper(),
         json.dumps([{"action": "RunSuite"},
                     {"action": "Commit"},
                     {"action": "ApplyPatch:target"}])),
        (lambda p: "runsuite" == p.strip().strip("[]{} \").\".lower(),
         json.dumps({"ok": True})),
    ]
    return "FILE: target.txt\n```\nHello World\n```\n"


def _respond(prompt, matches):
    for pat, resp in matches:
        if pat(prompt):
            return resp
    return "FILE: target.txt\n```\nHello World\n```\n"


def _loop_for(goal_props, max_episodes, cfg=None):
    from ledger.goal_loop import GoalLoop
    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig
    cfg = cfg or PlanConfig()
    backend = FakeBackend(_respond)
    root = _git_repo(tmp_path)
    memory = str(root / ".ledger" / MEMORY)


def _run(goal, run_kwargs, warm):
    root = goal.root
    backend = FakeBackend(_respond, prompt_queue)
    # reset memory
    mem_dir = root / ".ledger"
    (mem_dir / MEMORY).write_text("")
    goal.run(warm=warm, **run_kwargs)


def _run(goal, run_kwargs, warm=True):
    return GoalLoop(goal=goal.goal, task_id="goal", root=goal.root,
                    cfg=goal.cfg, max_episodes=goal.max_episodes,
                    memory_path=goal.memory_path, warm=warm).run(**run_kwargs)


def test(tmp_path, warm):
    from ledger.goal_loop import GoalLoop, is_goal
    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig
    cfg = PlanConfig()
    root = _git_repo(tmp_path)
    mem = str(root / ".ledger" / MEMORY)
    goal = GoalLoop(["repo.clean", "tests.pass:unit"], task_id="goal", root=root,
                    cfg=cfg, max_episodes=1, memory_path=mem, warm=warm)
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
    }

    def log_journal():
        base = root / ".ledger" / "episodes"
        for d in sorted(base.glob("loop*")):
            jp = d / "episode.jsonl"
            if jp.exists():
                from ledger.journal import Journal
                print("  ---", d.name)
                for e in Journal.read(str(jp)):
                    if isinstance(e, dict) and e.get("t") == "END":
                        print("    END final_props:", e.get("final_props"))
                        print("    END success:", e.get("success"))


print("@@ warm =", warm)
n = GoalLoop(goal=["repo.clean", "tests.pass:unit"], task_id="goal",
             root=root, cfg=cfg, max_episodes=3, memory_path=mem, warm=warm).run(**run_kwargs)
print("n =", n)
d = goal.read_digest()
print("what_is_true:", list(d.what_is_true))
print("next:", d.next)
print("is_goal(clean,pass):", is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))
print("is_goal(all,pass):", is_goal(["repo.clean", "tests.pass:unit", "patch.applied:target"], set(d.what_is_true)))
log_journal()
return goal, run_kwargs


if __name__ == "__main__":
    import sys, tempfile
    tmp_path = Path(tempfile.mkdtemp())
    goal, run_kwargs = test(tmp_path, warm=True)
