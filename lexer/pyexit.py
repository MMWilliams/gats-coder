import subprocess, tempfile, os, json
from pathlib import Path
import sys
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop, is_goal, loop_dir, _end, _final_props, _next_edge, _success
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.executor import run_repo_episode
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"

def _git_repo(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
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
        return json.dumps({"goal": ["repo.clean","tests.pass:unit","patch.applied:target"],
                           "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

cfg = PlanConfig(budget=10, max_steps=20)
tmp = Path(tempfile.mkdtemp(prefix="gl-"))
root = _git_repo(tmp)
memory = str(root / ".ledger" / MEMORY)
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=1, memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "task_text": "write target.txt and commit it",
    "test_cmd": TEST_CMD,
    "backend": FakeBackend(_respond, id="fake"),
}
n1 = goal.run(warm=True, **run_kwargs)
print("n1 =", n1)
wd = loop_dir(root, n=0) / "worktree"
print("worktree tree:", [str(p.relative_to(wd)) for p in wd.rglob("*")])
jp = loop_dir(root, n=0) / "episode.jsonl"
print("journal exists:", jp.exists())
print("=== journal ===")
for e in Journal.read(str(jp)):
    t = e.get("t")
    if t in ("HEADER","PROPOSE","PLAN","OBSERVE","SUB","ESCALATION","END"):
        print(t, json.dumps({k:v for k,v in e.items() if k not in ("table","plan")}, default=str)[:300])
print("END:", json.dumps(_end(str(jp)), default=str))
