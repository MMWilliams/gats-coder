import json, subprocess, tempfile, sys
from pathlib import Path
sys.path.insert(0, "C:\\Users\\reese\\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"

def _git_repo(tmp):
    repo = tmp / "repo"; repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    r = lambda *a: subprocess.run(a, cwd=repo, check=True)
    r("git","init","-q")
    r("git","config","user.name","test")
    r("git","config","user.email","test@test")
    (repo/"target.txt").write_text("base\n")
    r("git","add","-A"); r("git","commit","-q","-m","base")
    return repo

def _respond(prompt):
    p = prompt.upper()
    if "GOAL" in p:
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"build target"})
    if "PROPOSE" in p:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" in p:
        return json.dumps({"ok":True,"failures":[],"passed":3})
    return "FILE: target.txt\n```\nHello World\n```\n"

def _loop(tmp, goal_props, max_episodes, cfg, warm):
    root = _git_repo(tmp)
    memory = str(root/".ledger"/MEMORY)
    goal = GoalLoop(goal_props, task_id="goal", root=root, cfg=cfg, max_episodes=max_episodes, memory_path=memory)
    run_kwargs = {"gate": lambda *a, **k: True, "slots":["target"], "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
    ret = goal.run(warm=warm, **run_kwargs)
    print("---- worktree state ----")
    print("  target.txt exists:", (root/".ledger"/"episodes"/"loop"/"worktree"/"target.txt").exists())
    import subprocess as sp
    for cmd in (("git","status","--porcelain"),("git","rev-parse","--abbrev-ref","HEAD")):
        print("  $ "+cmd[0]+" "+cmd[1], "->", sp.run(cmd, cwd=root/"worktree", capture_output=True, text=True).stdout.strip() if cmd[0]=="git" else sp.run(cmd, cwd=root, capture_output=True, text=True).stdout.strip())
    print("---- applied dir ----")
    ap = root/".ledger"/"episodes"/"loop"/"applied"
    print("  files:", [f.name for f in ap.iterdir()] if ap.exists() else ap)

    digest = goal.read_digest()
    print(f"- max={max_episodes} warm={warm}: ran={ret}")
    print("   what_is_true =", sorted(digest.what_is_true))
    print("   goal field   =", digest.goal)
    for base in list((root/".ledger"/"episodes").glob("loop*")):
        print("---- episode", base.name, "----")
        jpath = base/"episode.jsonl"
        if jpath.exists():
            print("   reading", jpath.name)
            entries = current_run(Journal.read(str(jpath)))
            for e in entries:
                print("   ", e.get("t"), {k:v for k,v in e.items() if k in ("final_props","success","next","reason","kind","steps")})

tmp = Path(tempfile.mkdtemp())
cfg = PlanConfig()
_loop(tmp, ["repo.clean","tests.pass:unit","patch.applied:target"], 2, cfg, True)
