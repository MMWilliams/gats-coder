import json, subprocess, tempfile, os
from pathlib import Path
import sys
sys.path.insert(0, "ledger")
sys.path.insert(0, ".")

from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.goal_loop import GoalLoop, is_goal
from ledger.memory import MemoryLog, goal_digest

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    repo.mkdir(exist_ok=True)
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


def run_case(warm, testname):
    tmp = Path(tempfile.mkdtemp())
    root = _repo(tmp)
    memory = str(root / ".ledger" / MEMORY)
    cfg = PlanConfig()
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=3,
                    memory_path=memory)
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
    }
    n = goal.run(warm=warm, **run_kwargs)
    print(f"\n===== run warm={warm} n={n} =====")
    print("after: what_is_true =")
    dg = goal.read_digest()
    for p in sorted(set(dg.what_is_true)):
        print("   ", p)
    print("goal goals:", dg.goal)
    print("goal is_goal(target 3-props):", is_goal(["repo.clean","tests.pass:unit","patch.applied:target"], set(dg.what_is_true)))
    print("digest.success:", dg.success)
    # print all journal episodes
    es = root / ".ledger" / "episodes"
    for ep in os.listdir(es):
        print(f"\n--- episode dir: {ep} ---")
        jf = es / ep
        for jn in os.listdir(jf):
            if not jn.endswith("jsonl"):
                continue
            full = jf / jn
            print("   file:", jn)
            for line in open(full, "r", encoding="utf-8"):
                line = line.strip()
                if not line:
                    continue
                e = json.loads(line)
                t = e.get("t")
                if t in ("PLAN", "EXEC", "END", "OBSERVE"):
                    print("     " + t + ": " + json.dumps({k: e[k] for k in e if k not in ('table','seeded_graph')})[:400])
    print("\n\n=== raw memory.jsonl ===")
    print(open(memory).read())
    return goal, tmp


if __name__ == "__main__":
    run_case(warm=True, testname="warm")
