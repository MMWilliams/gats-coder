import json, subprocess, tempfile
from pathlib import Path
from ledger.goal_loop import GoalLoop
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run
from ledger.goal import GoalDigest

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "--no-header"]
MEMORY = "memory.jsonl"

def git_repo(tmp):
    repo = tmp / "repo"; repo.mkdir()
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
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit", "patch.applied:target"], "rationale": "x"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"}, {"action": "ApplyPatch:target"}])
    if prompt.strip().strip("[]{} \"").lower() == "runsuite":
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

tmp = Path(tempfile.mkdtemp())
root = git_repo(tmp)
memory = str(root / ".ledger" / MEMORY)
cfg = PlanConfig()

run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=1, memory_path=memory)
n = goal.run(warm=True, **run_kwargs)
print("n =", n)
ep = root/'.ledger'/  "episodes"
for e in sorted(ep.glob('*')):
    print("EPDIR", e)
    jpath = e / "episode.jsonl"
    if jpath.exists():
        print("== journal ==")
        for r in current_run(Journal.read(str(jpath))):
            t = r.get('t') if isinstance(r, dict) else '?'
            extra = {k:v for k,v in r.items() if k not in ('t',)} if isinstance(r, dict) else {}
            print("  ", t, {k:v for k,v in extra.items()} if isinstance(extra,dict) else extra)
