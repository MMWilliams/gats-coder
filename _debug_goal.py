"""Trace the goal loop with a FakeBackend matching the test."""
import json, subprocess, tempfile
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.goal_loop import GoalLoop, is_goal, _end
from ledger.executor import run_repo_episode

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header",
            "-p", "no:cacheprovider"]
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


tmp = Path(tempfile.mkdtemp())
print("tmp:", tmp)
root = _git_repo(tmp)
memory = str(root / ".ledger" / MEMORY)
cfg = PlanConfig(max_steps=12)
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD,
              "backend": FakeBackend(_respond)}

print("\n=== run once (warm=False) ===")
n1 = goal.run(warm=False, **run_kwargs)
print("loop_n:", n1)
for name in ["loop", "loop-1"]:
    jp = root / ".ledger" / "episodes" / name / "episode.jsonl"
    print(f"--- {name}: journal exists:", jp.exists(), "---")
    if jp.exists():
        end = _end(jp)
        print("  END:", "success=", end.get("success"),
              "final=", end.get("final_props") if end else "?")
        print("  next=", end.get("next") if end else "?")
        print("  plan=", end.get("plan") if end else "?")

print("\n=== digest ===")
dg = goal.read_digest()
print("what_is_true:", dg.what_is_true)
print("success:", dg.success)
print("\n=== digest after a 2nd run(warm=False) ===")
n2 = goal.run(warm=False, **run_kwargs)
print("loop_n2:", n2)
dg2 = goal.read_digest()
print("what_is_true now:", dg2.what_is_true)
print("is_goal([repo.clean,tests.pass:unit]):",
      is_goal(["repo.clean", "tests.pass:unit"], set(dg2.what_is_true)))
