import subprocess, tempfile, os, json
from pathlib import Path
import sys
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal
from ledger.goal_loop import loop_dir, _end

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
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean","tests.pass:unit","patch.applied:target"],
                           "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"},
                            {"action": "Commit"},
                            {"action": "ApplyPatch:target"}])
    n = prompt.strip().strip("[]{} \"").lower()
    if n == "runsuite":
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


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
ep0 = loop_dir(root, n=0)
jp = ep0 / "episode.jsonl"
print("=== journal loop ===")
for e in Journal.read(str(jp)):
    print(e.get("t"), "->", json.dumps(e, default=str)[:500].replace("\n", " "))
print("\nEND:", json.dumps(_end(str(jp)), default=str))
