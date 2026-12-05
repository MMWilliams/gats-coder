"""Trace the exact goal-loop flow in the test, with the test responder."""
import json, subprocess, tempfile
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.goal_loop import GoalLoop, loop_dir
from ledger.journal import Journal, current_run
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
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                    "patch.applied:target"],
                    "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"},
                    {"action": "Commit"},
                    {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


root = _git_repo(Path(tempfile.mkdtemp()))
memory = str(root / ".ledger" / MEMORY)
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=PlanConfig(),
                max_episodes=1, memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": TEST_CMD,
    "backend": FakeBackend(_respond),
}
n = goal.run(warm=False, **run_kwargs)
print("loop_n:", n)

logs = list((root / ".ledger" / "episodes").glob("episode*.jsonl"))
print("found logs:", [str(l) for l in logs])
for jl in logs:
    print("=" * 40, jl.parent.name, "=" * 40)
    log = Journal.read(str(jl))
    for e in current_run(list(log)):
        print("---", e.get("t"))
        for k, v in e.items():
            print("   ", k, "=", v)
