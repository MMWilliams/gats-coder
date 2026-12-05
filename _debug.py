"""Reproduce EXACT test responder, show what props each _respond emits and the plan."""
import json, subprocess, tempfile
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.goal_loop import GoalLoop, is_goal
from ledger.journal import Journal, current_run
from ledger.planner import PlanConfig

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo() -> Path:
    repo = Path(tempfile.mkdtemp()) / "repo"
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
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                    "patch.applied:target"],
                    "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in prompt.upper():
        return json.dumps([{"action": "RunSuite"},
                    {"action": "Commit"},
                    {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


for label, warm in [("warm=False", False), ("warm=True", True)]:
    root = _git_repo()
    memory = str(root / ".ledger" / MEMORY)
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=PlanConfig(),
                    max_episodes=2, memory_path=memory)
    run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
                  "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
    n = goal.run(warm=warm, **run_kwargs)
    digest = goal.read_digest()
    print("=" * 60, label, "loop_n=", n, "=" * 60)
    print("what_is_true:", sorted(digest.what_is_true))
    print("goal met?", is_goal(["repo.clean", "tests.pass:unit"],
          set(digest.what_is_true)), "digest.next:", digest.next)
    episodes = list((root / ".ledger" / "episodes").glob("episode*.jsonl"))
    for jp in sorted(episodes):
        entries = current_run(list(Journal.read(str(jl))) if (jl := jp) else [])
        log = Journal.read(str(jp))
        entries = current_run(list(log))
        for e in entries:
            if e.get("t") == "END":
                print("###", jp.parent.name, "END success=", e.get("success"))
                print("    final_props:", e.get("final_props"))
                print("    plan:", e.get("plan"))
