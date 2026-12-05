import json, subprocess, tempfile
from pathlib import Path
import sys
sys.path.insert(0, "C:\\Users\\reese\\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal, _end, _final_props, _next_edge
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"

def _git_repo(tmp_path):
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

tmp_path = Path(tempfile.mkdtemp())
root = _git_repo(tmp_path)
cfg = PlanConfig()
memory = str(root / ".ledger" / MEMORY)

def run_and_log(tag):
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=2,
                    memory_path=memory)
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
    }
    n = goal.run(warm=True, **run_kwargs)
    print(f"--- {tag}: n={n} digest={goal.read_digest()}")
    print("  final_props:", is_goal(["repo.clean", "tests.pass:unit"],
                                   set(goal.read_digest().what_is_true)))
    for ep in sorted((root/".ledger/episodes").glob("loop*")):
        jp = ep / "episode.jsonl"
        if jp.exists():
            end = _end(jp)
            print("  EP", ep.name, "success=", end.get("success") if end else "NOEND",
                  "next=", end.get("next") if end else None)
            print("    final_props=", end.get("final_props") if end else None)

run_and_log("run1")
run_and_log("run2")
