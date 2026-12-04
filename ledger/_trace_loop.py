"""Trace: one GoalLoop.run with full journal + worktree + git status dump."""
import json, subprocess, tempfile, sys, os
from pathlib import Path

from pathlib import Path
import logging
logging.getLogger("ledger").setLevel(logging.WARNING)



TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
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
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


def _end(root):
    def ep_root():
        return root / ".ledger" / "episodes"
    from ledger.journal import current_run, Journal
    eps = sorted(ep_root().glob("loop*"))
    if not eps:
        return ["<no episode>"]
    jp = eps[-1] / "episode.jsonl"
    try:
        entries = current_run(Journal.read(str(jp)))
    except Exception as ex:
        return ["<read err {}>".format(ex)]
    last = None
    for e in reversed(entries):
        if e.get("t") == "END":
            last = e
    out = [e["t"] for e in entries] + (["END props=" + str(last.get("final_props")) if last else ""])
    return out


def ep_tree(root):
    from ledger.journal import current_run, Journal
    ep = sorted((root / ".ledger" / "episodes").glob("loop*"))[-1]
    lines = ["--- {}".format(ep.name)]
    # queue + applied patches
    for d in ("queue", "applied"):
        dd = ep / d
        if dd.is_dir():
            lines.append("  {d}: {a}".format(d=d, a=sorted(p.name for p in dd.glob("*.patch"))))
    # worktree git state
    wt = ep / "worktree"
    if (wt / ".git").exists():
        def g(*a):
            return subprocess.run(["git"] + list(a), cwd=wt, capture_output=True, text=True).stdout.strip()
        lines.append("  wt branch: {}".format(g("rev-parse", "--abbrev-ref", "HEAD")))
        st = g("status", "--porcelain")
        lines.append("  wt status:\n{}".format(st if st else "  (clean)"))
        lines.append("  ls files in wt:\n{}".format(g("ls-files")))
    # journal events
    jp = ep / "episode.jsonl"
    try:
        entries = current_run(Journal.read(str(jp)))
    except Exception as ex:
        lines.append("END read err {}".format(ex))
    else:
        for e in entries:
            body = {k: v for k, v in e.items() if k not in ("h", "prev")}
            lines.append("  EVENT {} {}".format(e["t"], json.dumps(body, default=str)))
    return "\n".join(lines)


def loop(warm):
    from ledger.goal_loop import GoalLoop, is_goal
    from ledger.llm import FakeBackend
    from ledger.journal import Journal

    root = _git_repo(Path(tempfile.mkdtemp()))
    memory = str(root / ".ledger" / MEMORY)
    from ledger.planner import PlanConfig
    cfg = PlanConfig()
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=2,
                    memory_path=memory)
    if not warm:
        goal.goal = ["repo.clean", "tests.pass:unit"]
    lkw = dict(gate=lambda *a, **k: True, slots=["target"], test_cmd=TEST_CMD,
               backend=FakeBackend(_respond))
    n = goal.run(warm=True if warm else False, **lkw)
    d = goal.read_digest()
    print("WARM={} run()={} max=2".format(warm, n))
    print("  is_goal(clean,pass) =", is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))
    print("  next = {!r} success = {}".format(d.next, d.success))
    print("  END props =", _end(root)[-1])
    print(ep_tree(root))
    print()


if __name__ == "__main__":
    warm = "-warm" in sys.argv
    loop(warm=warm)
