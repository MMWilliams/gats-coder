"""Debug: reproduce _dbg_warm.txt trajectory and inspect executor internals."""
import json, subprocess, tempfile, sys
from pathlib import Path
from contextlib import redirect_stdout

import logging
logging.getLogger("ledger").setLevel(logging.ERROR)

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    ( repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    def run(*a, cwd):
        subprocess.run(["git"] + list(a), cwd=cwd, check=True, capture_output=True)
    run("init", "-q", cwd=repo)
    run("config", "user.name", "test", cwd=repo)
    run("config", "user.email", "test@test", cwd=repo)
    (repo / "target.txt").write_text("base\n")
    run("add", "-A", cwd=repo)
    run("commit", "-q", "-m", "base", cwd=repo)
    return repo


def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"],
                           "rationale": "write target.txt and commit them"})
    if "PROPOSE" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n`\nHello World\n`\n"


from ledger.goal_loop import GoalLoop, digest


def show(goal, warm):
    with redirect_stdout(sys.stdout):
        goal.run(warm=warm, gate=lambda *a, **k: True, slots=["target"],
                 cfg=goal.cfg, test_cmd=TEST_CMD, backend=FakeBackend(_respond))
        d = goal.read_digest()
    print("  warm=%s  isgoal(set(what)) = %s" % (warm,
                 is_goal(["repo.clean","tests.pass:unit"],
                         set(d.what_is_true))))
    print("  warm=%s  what_is_true=%s" % (warm, sorted(d.what_is_true)))


main(warm=False)
main(warm=True)
