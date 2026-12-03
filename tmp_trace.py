import sys, json, subprocess, tempfile
from pathlib import Path
sys.path.insert(0, r"C:\Users\reese\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal, _final_props
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.memory import MemoryLog
from ledger.journal import Journal, current_run

TEST_CMD = ["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"]

def _git_repo(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir(parents=True, exist_ok=True)
    (repo/".gitignore").write_text("*.pyc\n__pycache__/\n")
    for kw in (["init","-q"],["config","user.name","test"],["config","user.email","test@test"],
               ["add","-A"],["commit","-q","-m","base"]):
        subprocess.run(["git","-C",str(repo),*kw], capture_output=True, check=True)
    (repo/"target.txt").write_text("base\n")
    return repo

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

def _run_kwargs():
    return {"gate": lambda *a, **k: True, "slots": ["target"],
            "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}

def reset(t):
    subprocess.run(["git","-C",str(t),"reset","--hard","-q"], capture_output=True)
    subprocess.run(["git","-C",str(t),"clean","-fdxq"], capture_output=True)
    return t

print("========== TEST 1: warm_start ==========")
cfg = PlanConfig()
root = _git_repo(Path(tempfile.mkdtemp()))
memory = str(root/".ledger"/"memory.jsonl")
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal",
                root=root, cfg=cfg, max_episodes=2, memory_path=memory)
n1 = goal.run(warm=True, **_run_kwargs())
print("n1 =", n1, type(n1))
loopdir = root/".ledger"/"episodes"/"loop"
jpath = loopdir/"run.jsonl"
print("journal exists:", jpath.exists())
if jpath.exists():
    entries = current_run(Journal.read(str(jpath)))
    print("current entries count:", len(entries))
    ends = [e for e in reversed(entries) if e.get("t")=="END"]
    print("END count:", len(ends))
    for e in ends[:3]:
        print("END keys:", sorted(e.keys()))
        print("  final_props:", e.get("final_props"))
        print("  success:", e.get("success"), "next:", e.get("next"))
        print("  final_props type:", type(e.get("final_props")))
print("final_props via _final_props:", sorted(_final_props(jpath)))
dg = goal.read_digest()
print("what_is_true:", sorted(dg.what_is_true))
print("is_goal(repo.clean,tests.pass:unit) =", is_goal(["repo.clean","tests.pass:unit"], set(dg.what_is_true)))
print()
print("========== TEST 2: resumable ==========")
root2 = _git_repo(Path(tempfile.mkdtemp()))
memory2 = str(root2/".ledger"/"memory.jsonl")
g2 = GoalLoop(["repo.clean","tests.pass:unit"], task_id="goal", root=root2, cfg=cfg,
              max_episodes=3, memory_path=memory2)
rk2 = _run_kwargs()
n1 = g2.run(warm=False, **rk2)
print("n1 =", n1, "(expected 1)")
dg1 = g2.read_digest()
print("what_is_true:", sorted(dg1.what_is_true))
print("is_goal:", is_goal(["repo.clean","tests.pass:unit"], set(dg1.what_is_true)))
n2 = g2.run(warm=False, **rk2)
print("n2 =", n2, "(expected 1)")
