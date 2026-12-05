import subprocess, tempfile, time
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.goal_loop import (GoalLoop, is_goal, _end, _final_props,
                              _success, _next_edge)
from ledger.memory import MemoryLog

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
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
        return '{"goal": ["repo.clean","tests.pass:unit","patch.applied:target"], "rationale": "x"}'
    if "PROPOSE" in up:
        return '[{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}]'
    if "RunSuite" in up:
        return '{"ok": true}'
    return "FILE: target.txt\n```\nHello World\n```\n"


tmp = Path(tempfile.mkdtemp())
print("tmp:", tmp)
root = _git_repo(tmp)
memory = str(root / ".ledger" / MEMORY)
cfg = PlanConfig(max_steps=20)

goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
print("running warm=False")
n1 = goal.run(warm=False, **run_kwargs)
print("n1:", n1)
episodes = root / ".ledger" / "episodes"
d = episodes / "loop"
jpath = d / "episode.jsonl"
print("episodes children:", [p.name for p in episodes.iterdir()])
print("journal_path:", str(jpath), "exists:", jpath.exists())
print("final_props:", _final_props(jpath))
print("success:", _success(jpath))
end = _end(jpath)
print("END keys:", list(end.keys()) if end else "NO END")
if end:
    for k in ("final_props", "success", "next", "reason", "steps", "final"):
        print("  ", k, "=", end.get(k))

print("\n=== digest ===")
dg = goal.read_digest()
print("what_is_true:", dg.what_is_true)
print("success:", dg.success)
print(is_goal(["repo.clean", "tests.pass:unit"], set(digest.what_is_true) if (digest := dg) else set()))

print("\n=== memory entries ===")
mem = MemoryLog(memory).entries()
for e in mem:
    if e.get("t") == "CHANGE":
        print("CHANGE true_after:", e.get("true_after"), "success:", e.get("success"))
        print("    final_props field:", e.get("final_props"))
    if e.get("t") == "DIGEST":
        print("DIGEST what_is_true:", e.get("what_is_true"), "success:", e.get("success"))
        print("    task_id:", e.get("task_id"))
