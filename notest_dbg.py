import subprocess, tempfile, os, json
from pathlib import Path
import sys
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop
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

TESTS = []
if len(sys.argv) > 1 and sys.argv[1] == "notask":
    # emulate the TEST: pass goal, NO task_text
    goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=2,
                    memory_path=str(root / ".ledger" / MEMORY))
    RUN_KW = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond, id="fake")}
    n1 = goal.run(warm=True, **RUN_KW)
    print("TASK_PATH = test-path (goal passed, no task_text)")
    print("n1 =", n1)
else:
    goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=2,
                    memory_path=str(root / ".ledger" / MEMORY))
    RUN_KW = {"gate": lambda *a, **k: True, "slots": ["target"],
              "task_text": "write target.txt and commit it",
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond, id="fake")}
    n1 = goal.run(warm=True, **RUN_KW)
    print("TASK_PATH = dbg-path (task_text passed)")
    print("n1 =", n1)

wd = root / ".ledger" / "episodes"
for ep in sorted(wd.rglob("episode.jsonl")):
    print("="*40, "episode:", ep.relative_to(root))
    jp = ep
    j = Journal.read(str(jp))
    for e in j:
        t = e.get("t")
        if t in ("HEADER","PROPOSE","PLAN","OBSERVE","END","ESCALLATION"):
            sub = {k:v for k,v in e.items() if k not in ("table","plan","sensor_set_hash")}
            if t == "PLAN":
                print("PLAN chosen=", sub.get("chosen"), "pred_state=", sub["pred_state"][:80])
            else:
                print(t, json.dumps(sub, default=str)[:300])
print("FINAL digest what_is_true:", sorted(goal.read_digest().what_is_true))
