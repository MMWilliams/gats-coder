import json, subprocess, tempfile
from pathlib import Path
import sys
import os
os.chdir("C:\\Users\\reese\\gats-coder")

from ledger.executor import run_repo_episode
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal
import os
from ledger.goal_loop import _end, loop_dir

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
wd = Path(loop_dir(root, n=0)) / "worktree"
print("worktree before:", list(wd.glob("*")))
end = Path(wd / ".gitignore")

run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "task_text": "write target.txt and commit it",
    "backend": FakeBackend(_respond, id="fake"),
}
import json
j, ex, jp = run_repo_episode(root, wd, ["repo.clean","tests.pass:unit","patch.applied:target"], TEST_CMD,
                              cfg=cfg, **run_kwargs)
print("success:", j.success)
print("plan:", j.plan)
print("final_props:", j.final_props)
print("worktree after:", [p.name for p in wd.glob("*")])
print("target.txt exists:", (wd/"target.txt").exists(), "content:", (wd/"target.txt").read_text() if (wd/"target.txt").exists() else None)
subprocess.run(["git","-C",str(wd),"status","--porcelain"], check=False)
print("git status in worktree:")
print(subprocess.run(["git","-C",str(wd),"status","--porcelain"],check=False,stdout=subprocess.PIPE).stdout.decode())
end = _end(str(jp))
print("END:", json.dumps(end, indent=2, default=str))
print("=== journal ===")
for e in Journal.read(str(jp)):
    if e.get("t") in ("PLAN","OBSERVE","END","HEADER","PROPOSE"):
        print(e["t"], json.dumps({k:v for k,v in e.items() if k!="table"}, default=str)[:300])
