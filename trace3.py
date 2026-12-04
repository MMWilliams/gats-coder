import subprocess, tempfile, os, json, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop, is_goal, loop_dir
from ledger.llm import FakeBackend, LLMBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal
from ledger.goal import goal_vocabulary
from ledger import executor as ex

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
                           "rationale": "x"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

cfg = PlanConfig(budget=10, max_steps=20)
tmp = Path(tempfile.mkdtemp(prefix="gl-"))
root = _git_repo(tmp)
kw = {"gate": lambda *a, **k: True, "slots": ["target"],
      "test_cmd": TEST_CMD, "backend": FakeBackend(_respond, id="fake")}

# Single run_repo_episode call, test path, no task_text, goal passed directly, slots on.
run_dir = loop_dir(root, n=0)
goal = ["repo.clean","tests.pass:unit"]
result, executor, jpath = ex.run_repo_episode(
    root, run_dir, goal, cmd=TEST_CMD, cfg=cfg,
    gate=lambda *a, **k: True, slots=["target"],
    backend=FakeBackend _respond(id="fake"))
