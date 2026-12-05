import json, subprocess, tempfile, sys
from pathlib import Path
sys.path.insert(0, "C:\\Users\\reese\\gats-coder")
from ledger.executor import run_repo_episode
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

def _git_repo(tmp):
    r = tmp / "repo"; r.mkdir()
    (r / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    g = lambda *a: subprocess.run(a, cwd=r, check=True)
    g("git","init","-q"); g("git","config","user.name","t"); g("git","config","user.email","t@t")
    (r/"target.txt").write_text("base\n")
    g("git","add","-A"); g("git","commit","-q","-m","base")
    return r

def _respond(prompt):
    p = prompt.upper()
    if "GOAL" in p:
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"build"})
    if "PROPOSE" in p:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" in p:
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

root = _git_repo(Path(tempfile.mkdtemp()))
def run_episode(root, worktree):
    return run_repo_episode(
        root=".",
        worktree=worktree,
        goal=["repo.clean","tests.pass:unit","patch.applied:target"],
        test_cmd=["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"],
        cfg=PlanConfig(),
        slots=["target"],
        gate=lambda *a, **k: True,
        backend=FakeBackend(_respond),
    )

res, executor, journal_path = run_episode(root, "tmp_episode")
print("JOURNAL_PATH:", journal_path)
print("FINAL_PROPS:", executor.final_props if hasattr(executor,'final_props') else 'n/a')
entries = current_run(Journal.read(str(journal_path)))
for e in entries:
    print(json.dumps({k:v for k,v in e.items() if k in ("t","final_props","success","next","reason","kind","steps")}, ensure_ascii=False)[:400])
