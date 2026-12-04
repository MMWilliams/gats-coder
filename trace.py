import json, subprocess, tempfile
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.goal_loop import GoalLoop, is_goal
from ledger.memory import GoalDigest

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _git_repo(p):
    p.mkdir(exist_ok=True)
    (p / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    for c in (["init", "-q"],
              ["config", "user.name", "test"],
              ["config", "user.email", "test@test"],
              ["add", "-A"],
              ["commit", "-q", "-m", "base"]):
        subprocess.run(["git", *c], cwd=p, check=True)
    (p / "target.txt").write_text("base\n")
    return p

def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"], "rationale": "x"})
    if "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

def run_case(warm, name):
    tmp = Path(tempfile.mkdtemp()); root = _git_repo(tmp)
    mem = str(root / ".ledger" / "memory.jsonl")
    cfg = PlanConfig()
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=2, memory_path=mem)
    rk = {"gate": lambda *a, **k: True, "slots": ["target"], "test_cmd": TEST_CMD,
          "backend": FakeBackend(_respond)}
    n = goal.run(warm=warm, **rk)
    out = {}
    out["n"] = n
    dg = goal.read_digest()
    out["what_is_true"] = sorted(dg.what_is_true)
    out["success"] = dg.success
    out["goal_is_goal_repo_clean_testspass"] = is_goal(
        ["repo.clean", "tests.pass:unit"], set(dg.what_is_true))
    out["goal_is_goal_all3"] = is_goal(
        ["repo.clean", "tests.pass:unit", "patch.applied:target"], set(dg.what_is_true))
    return out

if __name__ == "__main__":
    print(json.dumps(run_case(True, "warm"), indent=2))
    print(json.dumps(run_case(False, "cold"), indent=2))
