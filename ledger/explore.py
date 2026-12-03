import inspect
from ledger.scheduler import BudgetScheduler, BudgetExhaustedError, LedgerState, SearchTurn
import tempfile, os

d = tempfile.mkdtemp()
def _dict(name, add, prec=()):
    return {"name": name, "add": list(add), "prec": list(prec), "del": [], "risk": "read",
            "cost": 1.0, "det": True, "fx": True, "forbid": []}
scheduler._dict = _dict

sched = BudgetScheduler(budget=2, graph_path=d+"/g.sqlite", ledger_path=d+"/s.jsonl")
print("budget_kind default:", repr(sched.budget_kind))
print("budget attr default:", sched.budget)

def _runnable():
    return sched

print("remaining type:", type(sched).remaining)
print("remaining prop ->", sched.remaining)
print("exhausted prop ->", sched.exhausted)
print("spent prop ->", sched.spent)

print("=== _node_budget ===")
print(inspect.getsource(sched._node_budget))
print("=== _record ===")
print(inspect.getsource(sched._record))
print("=== _v_props ===")
print(inspect.getsource(sched._v_props))
print("=== LedgerState ===")
print(inspect.getsource(LedgerState))
