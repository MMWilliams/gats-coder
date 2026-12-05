"""Reproduce the failing loop and dump EXEC/OBSERVE/END per episode."""
import json, os, tempfile, subprocess
from pathlib import Path

root = Path(tempfile.mkdtemp()) / "repo"
root.mkdir()
(root / ".gitignore").write_text("*.pyc\n__pycache__/\n")
env = dict(os.environ)
for k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL",
          "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
    env[k] = "test@test"
def g(*a):
    return subprocess.run(["git", *a], cwd=root, capture_output=True,
                          text=True, env=env)
g("init", "-q"); g("config", "user.name", "test")
g("config", "user.email", "test@test")
(root / "target.txt").write_text("base\n")
g("add", "-A"); g("commit", "-q", "-m", "base")

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header",
            "-p", "no:cacheprovider"]

def _respond(p):
    up = p.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                     "patch.applied:target"],
                           "rationale": "x"})
    if "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RUNSUIT" in up:
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

from ledger.goal_loop import GoalLoop
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger import journal as Jmodule

cfg = PlanConfig()
memory = str(root / ".ledger" / "memory.jsonl")
gl = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
              task_id="goal", root=root, cfg=cfg, max_episodes=6,
              memory_path=memory)
gl.run(warm=False, gate=lambda *a, **k: True, slots=["target"],
       test_cmd=TEST_CMD, backend=FakeBackend(_respond))

eps = root / ".ledger" / "episodes"
dirs = sorted(eps.glob("loop*"))
print("episode dirs:", [d.name for d in dirs])
for ep in dirs:
    jf = ep / "episode.jsonl"
    if not jf.exists():
        continue
    print("\n###", ep.name, "###")
    entries = Jmodule.current_run(Jmodule.Journal.read(str(jf)))
    for e in entries:
        t = e.get("t")
        if t in ("EXEC", "OBSERVE"):
            if t == "EXEC":
                print(f"  EXEC {e.get('action'):12} "
                      f"claimed={e.get('claimed_props')} ok={e.get('ok')}")
            else:
                print(f"       obs_props={e.get('obs_props')}")
        if t == "END":
            print(f"  END success={e.get('success')} "
                  f"final_props={e.get('final_props')} next={e.get('next')!r}")
    print(f"  worktree {ep.name}/worktree:")
    wt = ep / "worktree"
    r1 = subprocess.run(["git", "-C", str(wt), "status", "--porcelain"],
                        capture_output=True, text=True)
    r2 = subprocess.run(["git", "-C", str(wt), "log", "--oneline", "-3"],
                        capture_output=True, text=True)
    print("    porcelain:", repr(r1.stdout.strip()), "branches:",
          [b.strip() for b in
           subprocess.run(["git", "-C", str(wt), "branch"],
                          capture_output=True, text=True).stdout.split()])
    print("    log:\n" + "\n".join("      " + l for l in
          r2.stdout.strip().splitlines()[:6]))
