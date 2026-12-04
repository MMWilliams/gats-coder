import subprocess, tempfile, os
from pathlib import Path
from ledger.repo import git
from ledger.goal_loop import loop_dir

tmp = Path(tempfile.mkdtemp(prefix="gl-"))
repo = tmp / "repo"; repo.mkdir()
(repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
git(repo, "init", "-q"); git(repo, "config", "user.name", "test"); git(repo, "config", "user.email", "test@test")
(repo / "target.txt").write_text("base\n")
git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")

wd = Path(loop_dir(repo, n=0)) / "worktree"
print("worktree files:", [p.name for p in wd.rglob("*")])

cmd = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
r = subprocess.run(cmd, cwd=wd, capture_output=True, text=True)
print("empty pytest exit:", r.returncode)
print("output:", repr(r.stdout[-300:]))

# add a passing test
(wd / "test_dummy.py").write_text("def test_ok():\n    assert True\n")
r = subprocess.run(cmd, cwd=wd, capture_output=True, text=True)
print("one-passing-test exit:", r.returncode)
print("output:", repr(r.stdout[-300:]))
