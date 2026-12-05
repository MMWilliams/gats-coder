import json, subprocess, tempfile
from pathlib import Path

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp):
    repo = tmp / "repo"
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
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit", "patch.applied:target"],
                           "rationale": "wtt"})
    if "POSE" in up:
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "runsuite" in up:
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

cfg = PlanConfig()
tmp = Path(tempfile.mkdtemp())
root = _git_repo(tmp)
mem = str(root / ".ledger" / MEMORY)

goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"], task_id="goal",
                root=root, cfg=cfg, max_episodes=1, memory_path=mem)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": TEST_CMD,
    "backend": FakeBackend(_respond),
}
n = goal.run(warm=False, **run_kwargs)
print("n =", n)
d = goal.read_digest()
print("what_is_true:", list(d.what_is_true))
print("next:", d.next)
print("is_goal(clean,pass):", is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))

base = root / ".ledger" / "episodes"
for d2 in sorted(base.glob("loop*")):
    jp = d2 / "episode.jsonl"
    if jp.exists():
        print("---", d2.name)
        for e in Journal.read(str(jp)):
            if isinstance(e, dict) and e.get("t") == "END":
                print("   END final_props:", e.get("final_props"))
                print("   END next:", e.get("next"))
                print("   END success:", e.get("success"))
