import subprocess, sys, json, tempfile, sqlite3
from pathlib import Path

sys.path.insert(0, r'C:\Users\reese\gats-coder')
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.executor import run_repo_episode
from ledger.journal import Journal, current_run
from ledger.plan_recovery import read_resume

def _git_repo(root):
    repo = root / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    (repo / "target.txt").write_text("base\n")
    for kw in (["init","-q"],["config","user.name","test"],["config","user.email","test@test"],
               ["add","-A"],["commit","-q","-m","base"]):
        subprocess.run(["git","-C",str(repo),*kw], capture_output=True)
    return repo

def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE" in up:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

_root = Path(tempfile.gettempdir())/"debuggoal2"
root = _git_repo(_root)
run_dir = root/".ledger"/"episodes"/"loop"
run_dir.mkdir(parents=True, exist_ok=True)
cfg = PlanConfig()
backend = FakeBackend(_respond)

res, exec2, jp = run_repo_episode(
    root, run_dir, ["repo.clean","tests.pass:unit","patch.applied:target"],
    test_cmd=["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"],
    gate=lambda *a, **k: True, task_text="write target.txt",
    backend=backend, slots=["target"], cfg=cfg)

print("=== RESULT ===")
print("type:", type(res))
print("final_props:", sorted(getattr(res,"final_props",None)))
print("success:", getattr(res,"success",None))
print("plan:", getattr(res,"plan",None))
print("journal_path:", jp)

print("=== END RECORD ===")
entries = current_run(Journal.read(str(jp)))
END = [e for e in reversed(entries) if isinstance(e,dict) and e.get("t")=="END"]
print(json.dumps(END[0], indent=2) if END else "no END")

print("=== RECOVERY ===")
rp = read_resume(str(run_dir/"graph.sqlite"))
print("read_resume:", rp)
