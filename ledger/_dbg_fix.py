import subprocess, tempfile, os, json
from pathlib import Path
import sys
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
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
        "backend" is backend and None,
        "backend": backend,
    }
    return goal, run_kwargs, root


cfg = PlanConfig()
tmp = Path(tempfile.mkdtemp(prefix="gl-"))
root = _git_repo(tmp)
memory = str(root / ".ledger" / MEMORY)
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": TEST_CMD,
    "backend": FakeBackend(_respond),
}
n1 = goal.run(warm=True, **run_kwargs)
print("n1 =", n1)
digest = goal.read_digest()
print("what_is_true =", sorted(digest.what_is_true))
print("is_goal clean,pass:", is_goal(["repo.clean", "tests.pass:unit"], set(digest.what_is_true)))
print("goal:", digest.goal)
print("success:", digest.success)
print(("-" * 60))
n2 = goal.run(warm=True, **run_kwargs)
print("n2 =", n2)
digest = goal.read_digest()
print("what_is_true post n2 =", sorted(digest.what_is_true))
print("tests.pass in digest:", "tests.pass:unit" in digest.what_is_true)
