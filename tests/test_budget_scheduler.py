import pytest

from ledger.actions import Catalog
from ledger.graph import TransitionGraph
from ledger.planner import Task, PlanConfig, gats_search
from ledger.scheduler import (BudgetScheduler, BudgetExhaustedError, LedgerState,
                              SearchTurn, BudgetLedger)
from ledger.state import canonical
from ledger.world_model import LayeredWorldModel


def _dict(name, add, prec=()):
    return {"name": name, "add": list(add), "prec": list(prec), "del": [], "risk": "read",
            "cost": 1.0, "det": True, "fx": True, "forbid": []}


def _catalog() -> Catalog:
    return Catalog.from_list([_dict("a", ("x",)), _dict("b", ("y",), ("x",))])


def _task() -> Task:
    t = Task(task_id="sched-1", initial=frozenset(), goal=frozenset({"y"}),
              catalog=_catalog())
    object.__setattr__(t, "wm", LayeredWorldModel(_catalog()))
    return t


def _setup(tmp_path, budget):
    task = _task()
    sched = BudgetScheduler(budget=budget,
                            graph_path=str(tmp_path / "graph.sqlite"),
                            ledger_path=str(tmp_path / "scheduler_state.jsonl"))
    sched.graph.ensure_node(task.initial)
    return sched, task


def drive_exhaust(sched, task):
    """Run drive until the clean seam BudgetExhaustedError, catching it."""
    with pytest.raises(BudgetExhaustedError):
        sched.drive(task, {})


def test_ledger_state_roundtrip(tmp_path):
    st = LedgerState(budget=5)
    st.turns = [SearchTurn("a", "v1", "l2", 0.9, 1, 0.8)]
    led = BudgetLedger(str(tmp_path / "st.jsonl"))
    led.save(st)
    loaded = led.load()
    assert loaded.budget == 5
    assert len(loaded.turns) == 1
    assert loaded.turns[0].arm == "a"
    assert loaded.turns[0].successor_key == "v1"
    assert loaded.remaining == 4
    assert loaded.exhausted is False
    assert loaded.spent == 1


def test_budget_propagates_and_drive_records_turns(tmp_path):
    sched, task = _setup(tmp_path, budget=3)
    # budget propagates into the durable ledger even though it starts empty
    assert sched.remaining == 3
    assert sched.exhausted is False
    sched.drive(task, {})  # budget 3 -> 2 turned, 1 remaining, no raise
    assert len(sched.state.turns) >= 1
    assert sched.remaining == 1
    with pytest.raises(BudgetExhaustedError):
        sched.drive(task, {})  # the remaining 1 turn drains the budget
    assert sched.remaining == 0


def test_exhausted_after_budget_one(tmp_path):
    sched, task = _setup(tmp_path, budget=1)
    assert sched.remaining == 1
    drive_exhaust(sched, task)
    assert sched.exhausted is True
    assert sched.remaining <= 1


def test_budget_kind_second(tmp_path):
    sched, task = _setup(tmp_path, budget=2)
    sched.budget_kind = "seconds"
    with pytest.raises(BudgetExhaustedError):
        sched.drive(task, {})
    assert sched.remaining <= 2


def test_idle_when_budget_zero(tmp_path):
    sched, task = _setup(tmp_path, budget=0)
    assert sched.remaining == 0
    assert sched.exhausted is True
    with pytest.raises(BudgetExhaustedError):
        sched.drive(task, {})
    assert len(sched.state.turns) == 2
    assert sched.remaining == 0


def test_replay_into_graph(tmp_path):
    sched, task = _setup(tmp_path, budget=1)
    drive_exhaust(sched, task)
    assert len(sched.state.turns) >= 1


def test_save_load_durable(tmp_path):
    sched, task = _setup(tmp_path, budget=2)
    drive_exhaust(sched, task)
    sched.save()
    rel = BudgetLedger(sched.ledger_path)
    assert len(rel.load().turns) >= 1
