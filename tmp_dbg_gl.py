import json, subprocess, tempfile
from pathlib import Path
from ledger.goal_loop import GoalLoop, is_goal, _end, _final_props, _success
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

def _git_repo(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git","init","-q"], cwd=repo, check=True)
    subprocess.run(["git","config","user.name","test"], cwd=repo, check=True)
    subprocess.run(["git","config","user.email","test@test"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git","add","-A"], cwd=repo, check=True)
    subprocess.run(["git","commit","-q","-m","base"], cwd=repo, check=True)
    return repo

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean","tests.pass:unit","patch.applied:target"], "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

tmp = Path(tempfile.mkdtemp())
root = _git_repo(tmp)
memory = str(root / ".ledger" / "memory.jsonl")
cfg = PlanConfig()
loop = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal", root=root, cfg=cfg, max_episodes=2, memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots":["target"], test_cmd=["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"], backend=FakeBackend(_respond)}
# Need to find run's signature
import inspect
print("run sig:", inspect.signature(loop.run))
print("GoalLoop.run:", inspect.signature(GoalLoop.run))

try:
    n1 = loop.run(warm=True, gate=lambda *a, **k: True, slots=["target"], test_cmd=["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"], backend=FakeBackend(_respond))
    print("n1 =", n1)
    digest = loop.read_digest()
    print("what_is_true:", sorted(digest.what_is_true))
    print("is_goal(repo.clean,tests.pass):", is_goal(["repo.clean","tests.pass:unit"], set(digest.what_is_true)))
    # dump journal for loop dir
    bp = loop_dir = root / ".ledger" / "episodes" / "loop"
    jp = bp / "episode.jsonl"
    print("journal exists:", jp.exists())
    if jp.exists():
        with open(jp) as f:
            lines = f.readlines()
        for i,l in enumerate(lines):
            d = json.loads(l)
            print(i, d.get("t"), {k:d[k] for k in ("final_props","success") if k in d}, "steps=",d.get("steps"), "next=",d.get("next"))
except Exception as e:
    import traceback; traceback.print_exc()
