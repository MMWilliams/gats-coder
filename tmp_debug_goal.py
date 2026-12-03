import subprocess, sys, json, tempfile
from pathlib import Path

sys.path.insert(0, r'C:\Users\reese\gats-coder')
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.memory import MemoryLog
from ledger.journal import Journal, current_run

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _git_repo(root):
    repo = root / "repo"
    if repo.exists():
        subprocess.run(["git","-C",str(repo),"config","user.name","test"],capture_output=True)
    repo.mkdir(exist_ok=True)
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    (repo / "target.txt").write_text("base\n")
    for kw in (["init","-q"],["config","user.name","test"],["config","user.email","test@test"],
               ["add","-A"],["commit","-q","-m","base"]):
        subprocess.run(["git","-C",str(repo),*kw], capture_output=True)
    return repo

def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE" in up:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n```\nHello World\n```\n"

_root = Path(tempfile.gettempdir())/"debuggoal"
print("ROOT:", _root)
root = _git_repo(_root)
memory = str(root/".ledger"/"memory.jsonl")
cfg = PlanConfig()
backend = FakeBackend(_respond)

run_kwargs = {"gate": lambda *a, **k: True, "slots":["target"],
              "test_cmd":TEST_CMD, "backend":backend}
goal = GoalLoop(["repo.clean","tests.pass:unit"], task_id="goal", root=root, cfg=cfg,
                max_episodes=3, memory_path=memory)
n = goal.run(warm=False, **run_kwargs)
print("n =", n)
print("digest:", goal.read_digest())
print("is_goal:", is_goal(["repo.clean","tests.pass:unit"], set(goal.read_digest().what_is_true)))

# find the episode dir + journal
for p in sorted((root/".ledger"/"episodes").glob("*")):
    print("EP DIR:", p)
    g = p / "graph.sqlite"
    print("  graph.sqlite:", g.exists())
# read the journal under episodes/loop (n=0)
for jf in (root/".ledger"/"episodes"/"loop").glob("*.jsonl"):
    print("JOURNAL:", jf)
    entries = current_run(Journal.read(str(jf)))
    print("  #entries:", len(entries))
    END = [e for e in reversed(entries) if isinstance(e,dict) and e.get("t")=="END"]
    print("  END:", json.dumps(END[0]) if END else "no END", )
