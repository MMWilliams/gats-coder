import subprocess, tempfile, os, json, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.executor import run_repo_episode
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"

def _git_repo(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    print("worktree", check=True)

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

def run_once(tmp, task_text=None, goal=None, warm=False, seed=None):
    root = _git_repo(tmp)
    run_dir = root / ".ledger" / "episodes" / "loop"
    cfg = PlanConfig(budget=10, max_steps=20)
    backend = FakeBackend(_respond, id="fake")
    run_kwargs = {"gate": lambda *a, **k: True}
    if goal is not None:
        run_kwargs["goal"] = goal
    if task_text is not None:
        run_kwargs["task_text"] = task_text
    return repo, run_dir, cfg, backend, run_kwargs

# test path: no task_text, goal passed, slots on
tmp1 = Path(tempfile.mkdtemp(prefix="t1-"))
repo1 = _git_repo(tmp1)
run_dir1 = repo1 / ".ledger" / "episodes" / "loop"
cfg = PlanConfig()
backend = FakeBackend(_respond, id="fake")
kw1 = {"gate": lambda *a, **k: True, "slots": ["target"],
       "test_cmd": TEST_CMD, "backend": backend}
run_dir1.mkdir(parents=True, exist_ok=True)
res1, exec1, jpath1 = run_repo_episode(repo1, run_dir1, ["repo.clean","tests.pass:unit"], cmd=TEST_CMD, cfg=cfg, slots=["target"], backend=backend, gate=lambda *a, **k: True)
