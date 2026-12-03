import tempfile, os
from ledger.scheduler import BudgetScheduler, BudgetExhaustedError
from ledger.actions import Catalog
from ledger.planner import Task, gats_search
from ledger.world_model import LayeredWorldModel

def _dict(n, a, pr=()):
    return {"name": n, "add": list(a), "prec": list(pr), "del": [], "risk": "read",
            "cost": 1.0, "det": True, "fx": True, "forbid": []}

def _cat():
    return Catalog.from_list([_dict("a", ("x",)), _dict("b", ("y",), ("x",))])

def _task():
    t = Task("sched-", frozenset(), frozenset({"y"}), _cat())
    object.__setattr__(t, "wm", LayeredWorldModel(_cat()))
    return t

d = tempfile.mkdtemp()

def setup(b, kd="turns"):
    s = BudgetScheduler(budget=b, budget_kind=kd,
                        graph_path=os.path.join(d, "g_%d.sqlite" % b),
                        ledger_path=os.path.join(d, "s_%d.jsonl" % b))
    t = _task()
    s.graph.ensure_node(t.initial)
    return s, t

for b in (0, 1, 3):
    s, t = setup(b)
    print("== budget=%d turns INIT rem=%d exh=%s" % (b, s.remaining, s.exhausted))
    try:
        s.drive(t, {})
        print("  drive NO raise; turns=%d rem=%d" % (len(s.state.turns), s.remaining))
    except BudgetExhaustedError as e:
        print("  drive RAISE spent=%d total=%d turns=%d rem=%d"
              % (e.spent, e.total, len(s.state.turns), s.remaining))

s, t = setup(2, "seconds")
print("== budget=2 seconds INIT rem=%d" % s.remaining)
try:
    s.drive(t, {})
    print("  drive NO raise; turns=%d rem=%d" % (len(s.state.turns), s.remaining))
except BudgetExhaustedError as e:
    print("  drive RAISE kind=%s spent=%s total=%s turns=%d rem=%d"
          % (e.kind, e.spent, e.total, len(s.state.turns), s.remaining))
