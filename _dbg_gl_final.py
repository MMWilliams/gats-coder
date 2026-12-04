import json, subprocess, tempfile
from pathlib import Path

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"],
                           "rationale": "x"})
    if "POSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

tmp = tempfile.mkdtemp()
root = Path(tmp) / "repo"
root.mkdir()
(root / ".gitignore").write_text("*.pyc\n__pycache__/\n")
subprocess.run(["git", "init", "-q"], cwd=root, check=True)
subprocess.run(["git", "config", "user.name", "test"], cwd=root, check=True)
subprocess.run(["git", "config", "user.email", "test@test"], cwd=root, check=True)
(root / "target.txt").write_text("base\n")
subprocess.run(["git", "add", "-A"], cwd=root, check=True)
subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=root, check=True)

from ledger.goal_loop import GoalLoop, is_goal, _final_props, _success, _next_edge, loop_dir
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

cfg = PlanConfig()
memory = str(root / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
print("=== RUN 1 (warm=True) ===")
n1 = goal.run(warm=True, **run_kwargs)
print("n1 =", n1)
d = goal.read_digest()
print("digest after run1: what_is_true = ", sorted(d.what_is_true))
print("digest after run1: next =", repr(d.next), "success =", d.success)
for e in sorted((root/".ledger/episodes").glob("loop*")) + ([root/".ledger/episodes"]):
    ep = e
    jp = ep / "run" / "journal.jsonl"
    if not jp.exists():
        jp = ep / "journal.jsonl"
    if not jp.exists():
        for f in ep.rglob("journal*.jsonl"):
            print("   journal found at", f)
            jp = f
            break
    print(f"\n--- episode dir: {ep.name} ---")
    print("  journal:", jp, "exists=", jp.exists())
    if jp.exists():
        lines = jp.read_text().strip().splitlines()
        print("  ts:", [json.loads(l).get("t") for l in lines])
        props = _final_props(jp)
        print("  final_props:", sorted(props))
        print("  success:", _success(jp))
        n, g = _next_edge(jp)
        print("  next_edge:", n)
print("\nEND RUN 1")
