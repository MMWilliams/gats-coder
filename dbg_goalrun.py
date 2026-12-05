import subprocess, sys, json, time
from pathlib import Path
import tempfile

import ledger.goal_loop as gl

_orig_final_props = gl._final_props
def traced_final_props(journal_path):
    r = _orig_final_props(journal_path)
    print("   [loop] final_props:", sorted(r))
    return r
gl._final_props = traced_final_props

_orig_success = gl._success
def traced_success(journal_path):
    r = _orig_success(journal_path)
    print("   [loop] success:", r, "next_action:", repr(gl._next_edge(journal_path)))
    return r
gl._success = traced_success

sys.path.insert(0, "C:/Users/reese/gats-coder")
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.memory import MemoryLog
from ledger.journal import Journal, current_run

def _git_repo(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git","init","-q"], cwd=repo, check=True)
    subprocess.run(["git","config","user.name","test"], cwd=repo, check=True)
    subprocess.run(["git","config","user.email","test@test"], cwd=repo, check=True)
    (repo/"target.txt").write_text("base\n")
    subprocess.run(["git","add","-A"], cwd=repo, check=True)
    subprocess.run(["git","commit","-q","-m","base"], cwd=repo, check=True)
    return repo

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"write target.txt and commit it"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

def _loop_for(tmp_path, goal_props, *, max_episodes, cfg=None, backend=None):
    root = _git_repo(tmp_path)
    memory = str(root/".ledger"/"memory.jsonl")
    backend = backend or FakeBackend(_respond)
    goal = GoalLoop(goal_props, task_id="goal", root=root, cfg=cfg, max_episodes=max_episodes, memory_path=memory)
    run_kwargs = {"gate":lambda *a,**k:True,"slots":["target"],"cfg":cfg,"test_cmd":["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"],"backend":backend}
    return goal, run_kwargs, root

tmp = Path(tempfile.mkdtemp())
cfg = PlanConfig()
backend, _, root = _loop_for(tmp, ["repo.clean","tests.pass:unit","patch.applied:target"], max_episodes=2, cfg=cfg, backend=FakeBackend(_respond))
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal", root=root, cfg=cfg, max_episodes=2, memory_path=str(root/".ledger"/"memory.jsonl"))
run_kwargs = {"gate":lambda *a,**k:True,"slots":["target"],"test_cmd":["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"],"backend":FakeBackend(_respond)}
t0=time.time()
n1 = goal.run(warm=True, **run_kwargs)
print("RUN finished at elapsed=%.1fs" % (time.time()-t0))
print("n1=", n1, "type", type(n1).__name__)
print("assert n1 >= 1:", n1 >= 1)
d = goal.read_digest()
print("read_digest:", d)
print("is_goal(repo.clean+tests.pass)=", is_goal(["repo.clean","tests.pass:unit"], set(d.what_is_true)), "what_is_true=", sorted(d.what_is_true))
