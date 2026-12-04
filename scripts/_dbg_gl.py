import tempfile
import json
import subprocess
from pathlib import Path
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger import journal as J


def git_repo(tmp):
    repo = tmp / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo


d = Path(tempfile.mkdtemp())
root = git_repo(d)
cfg = PlanConfig()
memory = str(root / ".ledger" / "memory.jsonl")

goal_list = ["repo.clean", "tests.pass:unit"]
goal = GoalLoop(goal_list, task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
res = goal.run(warm=False, gate=lambda *a, **k: True, slots=["target"],
               test_cmd=["python", "-c", "sys.exit(0)"], backend=FakeBackend(lambda p: "FILE: target.txt"))
print("RAN", res, "goal_attr", set(goal.goal))
print("DIGEST", goal.read_digest().to_dict())
ep1 = root / ".ledger" / "episodes" / "loop" / "episode.jsonl"
print("ep1 exists", ep1.exists())
try:
    ent = J.current_run(J.Journal.read(str(ep1)))
    for e in reversed(ent):
        d = {k: v for k, v in e.items() if k in ("final_props", "success", "next", "reason", "gap", "met")}
        print("ENTRY", e.get("t"), d)
except Exception as ex:
    import traceback; traceback.print_exc()
