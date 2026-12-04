import json, sys, subprocess
from pathlib import Path
import tempfile
sys.path.insert(0, "C:/Users/reese/gats-coder")

from ledger.llm import FakeBackend
from ledger.goal_loop import GoalLoop, is_goal
from ledger.memory import MemoryLog
from ledger.journal import Journal
from ledger.goal import GoalContract

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _respond(prompt):
    p = prompt.upper()
    if "GOAL" in p:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit", "patch.applied:target"], "rationale": "x"})
    if "PROPOSE" in p:
        return json.dumps([{"action": "ApplyPatch:target"}, {"action": "RunSuite"}, {"action": "Commit"}])
    if "runsuite" == prompt.strip().strip("[]{} ").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

repo = Path(tempfile.mkdtemp()) / "repo"
repo.mkdir()
subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
(repo / "target.txt").write_text("base\n")
(repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)

memory = str(repo / ".ledger" / "memory.jsonl")
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=repo, max_episodes=1,
                memory_path=memory, warm=True)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "cmd": TEST_CMD,
    "backend": FakeBackend(_respond),
}
n = goal.run(warm=True, **run_kwargs)
print("run returned:", n, type(n))
print("read_final_props:", sorted(MemoryLog(memory).read_digest().what_is_true))

# Print journal entries of the episode dir
import glob
for d in sorted(glob.glob(str(repo / ".ledger" / "episodes" / "*"))):
    jp = Path(d) / "journal.jsonl"
    print("ENTRY", Path(d).name, "->", jp.name if jp.exists() else "NO JOURNAL")
    if jp.exists():
        for line in jp.read_text().splitlines():
            if '"t":' in line or 't"' in line:
                e = json.loads(line)
                t = e.get("t", e.get("T", "?"))
                if t == "END":
                    print("   END final_props:", sorted(e.get("final_props", [])))
                    print("   END success:", e.get("success"))
                else:
                    print("   ", t, json.dumps(e.get("action", "")))
