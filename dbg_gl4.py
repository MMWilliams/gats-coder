import sys
sys.path.insert(0, "ledger")
import numpy as np, random
from ledger.goal_loop import GoalLoop
from tests.test_goal_loop import _git_repo, _respond, TEST_CMD, FakeBackend
from ledger.memory import GoalDigest, OnChange
from ledger.planner import PlanConfig
from ledger.utils import to_json

def main():
    for k in [0,1]:
        root = _git_repo(k)
        gl = GoalLoop(root, ["a","b","c","d"], max_budget=20)
        backend = FakeBackend(_respond)
        cfg = PlanConfig(seed=7, temperature=0.4, max_proposal_steps=5, max_plan_budget=4)
        test_cmd=TEST_CMD
        gl.load()
        run_kwargs={"gate": lambda *a, **k: True, "slots":["target"],
                    "test_cmd":TEST_CMD, "backend":FakeBackend(_respond)}
        n1 = gl.run(**run_kwargs)
        end = None
        import glob
        js = sorted(glob.glob(os.path.join(str(root / ".ledger" / "episodes"), "loop*", "episode*.jsonl")))
        last = js[-1] if js else ""
        print(f"=== run {k} n1={n1} ===")
        print("last journal:", last)
        for j in js:
            print("----", j)
            print(open(j).read())
        print()

if __name__ == "__main__":
    main()
