import sys, json, subprocess, tempfile, inspect
from pathlib import Path
sys.path.insert(0, r"C:\Users\reese\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal, _final_props, _success, _next_edge, goal_digest_at
from ledger.llm import Backend
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run
from ledger import executor as ex

TEST_CMD = ["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"]

print("=== run_repo_episode sig ===")
print(inspect.signature(ex.run_repo_episode))
print()
print("=== _run_episode in goal_loop ===")
# GoalLoop stores self._run_episode? or _run_repo_episode?
g = GoalLoop.__init__
src = inspect.getsource(GoalLoop.__init__)
print(src)
