import json, subprocess, tempfile, os
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.goal_loop import GoalLoop, _end
from ledger.journal import Journal
from ledger.memory import MemoryLog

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

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit","patch.applied:target"], "rationale": "x"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} ").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

tmp = Path(tempfile.mkdtemp())
root = _git_repo(tmp)
memory = str(root / ".ledger" / MEMORY)
cfg = PlanConfig(max_steps=20)

goal = GoalLoop(["repo.clean", "tests.pass:unit","patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
n1 = goal.run(warm=False, **run_kwargs)
print("n1", n1)
episodes = root / ".ledger" / "episodes"
d = episodes / "loop"
jpath = d / "episode.jsonl"
print("journal path exists:", jpath.exists())
entries = list(Journal.read(str(jpath)))
print("num entries:", len(entries))
e = _end(jpath)
print("END keys:", list(e.keys()) if e else "NO END")
if e:
    for k in ("final_props","success","next","reason","steps"):
        print(f"  {k}: {e.get(k)}")

print("=== entries ===")
for e in entries:
    t = e.get("t")
    if t in ("END","HEADER","PLAN","ACTION"):
        print(f"t={t} :: {str(e)[:200]}")

print("=== digest ===")
dg = goal.read_digest()
print("what_is_true:", dg.what_is_true)
print("success:", dg.success)
print("=== memory entries ===")
mem = MemoryLog(memory).entries()
for e in mem:
    if e.get("t")=="CHANGE":
        print("change true_after:", e.get("true_after"))
    if e.get("t")=="DIGEST":
        print("digest what_is_true:", e.get("what_is_true"))
        print("digest success:", e.get("success"))
