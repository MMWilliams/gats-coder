import subprocess, tempfile, os, json, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from ledger.loop import run_repo_episode
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal
from ledger.plan_recovery import read_resume

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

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

_CALLS = []
def _respond(prompt):
    _CALLS.append(str(prompt)[:60])
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"target":"write target.txt and commit it",
                           "goal": ["repo.clean","tests.pass:unit","patch.applied:target"]})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

def run_once(tmp, goal, task_text="write target.txt and commit it", warm=0):
    cfg = PlanConfig(budget=10, max_steps=20)
    _CALLS.clear()
    backend = FakeBackend(_respond, id="fake")
    run_dir = tmp / ".ledger" / "episodes"
    sub = run_dir / f"loop-{warm}"
    sub.mkdir(parents=True, exist_ok=True)
    seed = str(sub / "graph.sqlite") if warm else None
    kw = {"gate": lambda *a, **k: True}
    if goal is not None:
        kw["goal"] = goal
    kw.update({"slots": ["target"], "test_cmd": TEST_CMD, "backend": backend,
               "task_text": task_text, "cfg": cfg, "seed_graph_path": seed})
    res, execv, jpath = run_repo_episode(tmp, sub, goal or [], cmd=TEST_CMD,
                                         cfg=cfg, slots=["target"], backend=backend,
                                        gate=lambda *a, **k: True, task_text=task_text)
    print(">>> success =", res.success)
    print(">>> final_props =", sorted(res.final_props))
    print(">>> final_steps =", res.steps, "calls =", len(_CALLS))
    sub = Journal.read(str(jpath))
    for e in sub:
        t = e.get("t")
        if t in ("HEADER","PROPOSE","PLAN","OBSERVE","ESCALLATION","END"):
            print("    ", t, json.dumps({k:v for k,v in e.items() if k not in ("table","plan","sensor_set_hash","header")})[:260])
    return res, execv, jpath

# DBG PATH: goal passed, no task_text
tmp1 = Path(tempfile.mkdtemp(prefix="dbg-"))
root = _git_repo(tmp1)
print("===== DBG PATH: goal passed, NO task_text =====")
run_once(root, ["repo.clean","tests.pass:unit","patch.applied:target"], None)

# TEST PATH: task_text passed (no goal):
tmp2 = Path(tempfile.mkdtemp(prefix="test-"))
root2 = _git_repo(tmp2)
print("\n===== TEST PATH: task_text passed, NO goal =====")
run_once(root2, None, "write target.txt and commit it")

print("\n===== TEST PATH 2: run again with warm=1 to warm-start =====")
run_once(root2, None, "write target.txt and commit it", warm=1)
