"""Diag: run the goal loop and dump run state + digest."""
import json, sys, tempfile, importlib.util
from pathlib import Path
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
TARGET = "C:/Users/reese/gats-coder/tests/test_goal_loop.py"

def load():
    spec = importlib.util.spec_from_file_location("tg", TARGET)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

def run(goal_props, max_episodes, warm, log=False):
    m = load()
    tmp = Path(tempfile.mkdtemp())
    root = m._git_repo(tmp)
    memory = str(root / ".ledger" / "memory.jsonl")
    cfg = PlanConfig()
    goal = GoalLoop(goal_props, task_id="goal", root=root, cfg=cfg,
                    max_episodes=max_episodes, memory_path=memory)
    rk = {"gate": lambda *a, **k: True, "slots": ["target"],
          "test_cmd": m.TEST_CMD, "backend": FakeBackend(m._respond)}
    ng = goal.run(warm=warm, **rk)
    print(f"max={max_episodes} warm={warm} run() -> {ng}")
    dig = goal.read_digest()
    print("digest.what_is_true:", sorted(dig.what_is_true))
    print("digest.success:", dig.success, "next:", repr(dig.next))
    print("is_goal(rep.clean,tests.pass):",
          is_goal(["repo.clean","tests.pass:unit"], set(dig.what_is_true)))
    print("is_goal(+patch.applied):",
          is_goal(["repo.clean","tests.pass:unit","patch.applied:target"],
                  set(dig.what_is_true)))
    if log:
        for ep in (root/".ledger/episodes").glob("loop*"):
            j = ep/("episode.jsonl")
            if j.exists():
                print(f"--- {ep.name}: {j.relative_to(root)} ---")
                for ln in j.read_text().splitlines():
                    d = json.loads(ln)
                    t = d.get("t")
                    if t == "PLAN":
                        print("  PLAN chosen=%s"%d.get("chosen"))
                    elif t == "EXEC":
                        exit0 = d["commands"][0]["exit"] if d.get("commands") else None
                        print("  EXEC %s ok=%s claimed=%s exit=%s" % (
                            d.get("action"), d.get("ok"), d.get("claimed_props"), exit0))
                    elif t == "END":
                        print("  END success=%s plan=%s"%(d.get("success"),d.get("plan")))
                        print("     final_props=%s"%d.get("final_props"))

if __name__ == "__main__":
    run(["repo.clean","tests.pass:unit","patch.applied:target"], 2, True, log=True)
    print("="*60)
    run(["repo.clean","tests.pass:unit"], 1, False, log=True)
