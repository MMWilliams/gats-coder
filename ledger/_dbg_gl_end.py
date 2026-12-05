import json, subprocess, tempfile, sys
from pathlib import Path
sys.path.insert(0, "C:\\Users\\reese\\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

def _git_repo(tmp):
    r = tmp / "repo"; r.mkdir()
    (r / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    g = lambda *a: subprocess.run(a, cwd=r, check=True)
    g("git","init","-q"); g("git","config","user.name","t"); g("git","config","user.email","t@t")
    (r/"target.txt").write_text("base\n")
    g("git","add","-A"); g("git","commit","-q","-m","base")
    return r

def _respond(prompt):
    p = prompt.upper()
    if "GOAL" in p:
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"build"})
    if "PROPOSE ACTIONS" in p or "PROPOSE" in p:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

root = _git_repo(Path(tempfile.mkdtemp()))
memory = str(root/".ledger"/"memory.jsonl")
g = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"], task_id="goal", root=root, cfg=PlanConfig(), max_episodes=1, memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots":["target"], "test_cmd":["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"], "backend": FakeBackend(_respond), "warm": True}
ret = g.run(**run_kwargs)
print("ran", ret)
bp = root/".ledger"/"episodes"/"loop"; jp = bp/"episode.jsonl"
entries = current_run(Journal.read(str(jp)))
print("=== journal (loop) ===")
for e in entries:
    print(e.get("t"), {k:json.dumps(v) if k in ("final_props","steps","plan") else v for k,v in {"final_props":e.get("final_props"),"steps":e.get("steps"),"plan":e.get("plan"),"success":e.get("success"),"next":e.get("next"),"reason":e.get("reason")}.items()})
if not entries or entries[0].get("t")!="END":
    print("No END as last record! last t:", entries[-1].get("t") if entries else None)
# warm: check a loop-1 exists
bp1 = root/".ledger"/"episodes"/"loop-1"; jp1 = bp1/"episode.jsonl"
print("loop-1 journal exists:", jp1.exists())
if jp1.exists():
    e1 = current_run(Journal.read(str(jp1)))
    for e in e1:
        print("loop-1", e.get("t"), {k:json.dumps(v) if k=="final_props" else v for k,v in {"final_props":e.get("final_props"),"success":e.get("success"),"reason":e.get("reason")}.items()})
print("graph.sqlite loop exists:", (bp/"graph.sqlite").exists())
print("graph.sqlite loop-1 exists:", (bp1/"graph.sqlite").exists())
