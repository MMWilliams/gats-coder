import subprocess, tempfile, os
from pathlib import Path
import sys
sys.path.insert(0, os.getcwd())
from ledger.repo import git
from ledger.goal_loop import loop_dirger.goal_loop import loop_dir

tmp = Path(tempfile.mkdtemp(prefix="gl-"))
repo = tmp / "repo"; repo.mkdir()
(repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
git(repo, "init", "-q"); git(repo, "config", "user.name", "test"); git(repo, "config", "user.email", "test@test")
(repo / "target.txt").write_text("base\n")
git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")

wd = Path(loop_dir(repo, n=0)) / "worktree"
print("worktree tree:", [str(p) for p in wd.rglob("*")][:40])

cmd = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
r = subprocess.run(cmd, cwd=wd, capture_output=True, text=True)
print("EMPTY pytest exit:", r.returncode)
print(r.stdout[-300:])

(wd / "target.txt").write_text("base\n")
(wd / "test_dummy.py").write_text("def test_ok():\n    assert True\n")
r = subprocess.run(cmd, cwd=wd, capture_output=True, text=True)
print("WITH PASSING TEST exit:", r.returncode)
print(r.stdout[-300:])
