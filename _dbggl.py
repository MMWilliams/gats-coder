"""Diagnostic: reproduce the goal loop and trace per-run plan + final props.

Run:  cd C:\Users\reese\gats-coder
      python _dbggl.py
"""
import json
import subprocess
import tempfile
from pathlib import Path

# ---- minimal git repo (mirrors test) ----
tmp = Path(tempfile.mkdtemp(prefix="dbggl_"))
print("tmp:", tmp)
repo = tmp / "repo"
repo.mkdir()
(repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
(repo / "target.txt").write_text("base\n")
subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)

from ledger.goal_loop import GoalLoop, _end, _final_props, _success, _next_edge
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"
memory = str(repo / ".ledger" / MEMORY)


def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"],
                           "rationale": "write target.txt and commit it"})
    if "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


cfg = PlanConfig()


# Run once raw to capture journal + END records
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=repo, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": TEST_CMD,
    "backend": FakeBackend(_respond),
}

n1 = goal.run(warm=True, **run_kwargs)
print("n1 =", n1)
import ledger.goal_loop as gl
# show journal dirs
episodes_dir = repo / ".ledger" / "episodes"
print("episodes dirs:", sorted(p.name for p in episodes_dir.glob("*") if p.is_dir()))
for d in sorted(episodes_dir.glob("*")) if episodes_dir.exists() else []:
    jpath = d / "journal.jsonl"
    if jpath.exists():
        print(f"\n--- journal for {d.name} ---")
        entries = current_run(Journal.read(str(jpath)))
        for e in reversed(entries):
            if e.get("t") == "END":
                print("END props:", e.get("final_props"))
                print("END success:", e.get("success"), "next:", e.get("next"))
        # print EXEC/PLAN actions in order
        print("SEQUENCE:")
        for e in entries:
            if e.get("t") in ("PLAN", "GATE", "EXEC", "OBSERVE", "END"):
                a = e.get("action") if isinstance(e, dict) else None
                print("  ", e.get("t"), a, "| plan=", e.get("plan"))

print("\nDIGEST:")
d = goal.read_digest()
print("what_is_true:", sorted(d.what_is_true))
print("next:", d.next, "success:", d.success)
print("target.txt exists:", (repo / "target.txt").exists(), "content:", (repo/"target.txt").read_text() if (repo/"target.txt").exists() else None)
