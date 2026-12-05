"""GATS-style BudgetScheduler over planner.py's UCB1 search, with a durable ledger.

A long run spends its budget edge at a time. The paper's search runs ``cfg.budget``
turns unconditionally at every node of the episode loop; a months-long unattended
run has a harder accounting -- it may run for days, across stops and restarts, and
it must recover cleanly when a durable whole-run budget runs out rather than finish
the current turn badly, discard the spend already made, then redo it next time.

The BudgetScheduler wraps the planner's UCB1 search (``gats_search``) in an
append-only JSONL ledger. :meth:`BudgetScheduler.drive` runs one node's worth of
search and records every arm's edge + successor value + visit count as a turn;
:meth:`BudgetScheduler.replay` restores those records into the persistent graph so a
run resumed later re-runs the *same* search the drained one left behind, using the
remaining budget. When the whole-run budget is spent, :meth:`drive` raises
:class:`BudgetExhaustedError` at a clean seam -- an arm explored to its full
budget, not a search left mid-turn -- so a later run resumes from that same arm.

The planner journals the whole search (PLANNER_SEARCH); the scheduler journals the
turns it actually paid for, reading the same arm statistics the planner records
(``graph.edges``). Same graph, budget, and ledger -> same next move and same spend
history: deterministic and idempotent.
"""
from __future__ import annotations

import dataclasses
import json
import math
import os
import time

from .graph import EdgeStat, TransitionGraph
from .planner import PlanConfig, EpisodeResult, _argmax_action, gats_search
from .state import Props, canonical, state_key
from .world_model import LayeredWorldModel


class BudgetConfig:
    """Whole-run budget + horizon estimate for a recoverable episode loop.

    ``budget`` is the durable amount of the whole run -- turns (each
    :meth:`BudgetScheduler.drive` costs one) or seconds (wall clock). ``horizon_estimate``
    is the planner's expected total, in the same metric, from which the run's
    token/time-vs-horizon journaling is derived. ``budget_kind`` selects the metric;
    ``clock`` is injectable so a resume reads a consistent wall clock.
    """

    def __init__(self, *, budget: int, horizon_estimate: float = float("inf"),
                 kind: str = "turns", clock=None):
        if kind not in ("turns", "seconds"):
            raise ValueError(f"budget_kind must be 'turns' or 'seconds', {kind!r}")
        self.budget = int(budget)
        self.horizon_estimate = float(horizon_estimate)
        self.kind = kind
        self._clock = clock or time.monotonic
        self.start = self._clock()
        self._turns_elapsed = 0.0

    def elapsed(self) -> float:
        return max(0.0, self._clock() - self.start)

    def units_elapsed(self) -> float:
        return round(self.elapsed(), 3) if self.kind == "seconds" \
            else self._turns_elapsed

    def seconds_remaining(self) -> float:
        return max(0.0, self.budget - self.elapsed())


class BudgetExhaustedError(RuntimeError):
    """A durable whole-run budget is spent; resume from it.

    Raised at a clean seam so a resumed run re-runs the exact same search from the
    durable budget rather than redoing it. Distinct from the planner's own
    "no useful arm" -- that is a fact about the problem; this is a fact about the
    budget.

    Attributes:
        spent: budget already consumed, so the resume consumes the same amount.
        total: the whole budget counted, for the message and the caller.
        kind: the metric counted -- "turns" (budget) or "seconds" (wall clock).
    """

    def __init__(self, *, spent: int, total: int, kind: str):
        self.spent = spent
        self.total = total
        self.kind = kind
        unit = "turn" if kind == "turns" else "second"
        super().__init__(
            f"budget {kind} exhausted: spent {spent} of {total} {unit}(s) "
            f"at a clean seam"
        )


class SearchTurn:
    """One paid turn of the search: the arm and the edge it landed on.

    The planner journals the whole search as a single PLANNER_SEARCH entry; the
    scheduler journals each turn it actually paid for, so a resume can replay the
    spend into the graph and a later run can see how the budget went.
    """

    def __init__(self, arm: str, successor_key: str, layer: str, p: float,
                 n: int, q: float):
        self.arm = str(arm)
        self.successor_key = str(successor_key)
        self.layer = str(layer)
        self.p = float(p)
        self.n = int(n)
        self.q = float(q)

    def to_dict(self) -> dict:
        return {
            "arm": self.arm,
            "successor_key": self.successor_key,
            "layer": self.layer,
            "p": self.p,
            "n": self.n,
            "q": self.q,
        }

    @staticmethod
    def from_dict(d: dict) -> "SearchTurn":
        return SearchTurn(
            d.get("arm", ""),
            d.get("successor_key", d.get("v_key", "")),
            d.get("layer", "l2"),
            d.get("p", 1.0),
            d.get("n", 0),
            d.get("q", 0.0),
        )

    def to_stat(self, u_key: str) -> EdgeStat:
        return EdgeStat(
            v_key=self.successor_key, p=self.p, layer=self.layer,
            n=self.n, q_sum=self.q * self.n,
        )


class LedgerState:
    """Durable accounting of how far a whole-run budget got, plus the spend."""

    def __init__(self, *, budget: int, kind: str = "turns",
                 turns: list | None = None):
        self.budget = budget
        self.kind = kind
        self.turns: list[SearchTurn] = turns or []

    @property
    def spent(self) -> int:
        return self.budget - self.remaining

    @property
    def remaining(self) -> int:
        return max(0, self.budget - len(self.turns))

    @property
    def exhausted(self) -> bool:
        return self.remaining <= 0

    def to_dict(self) -> dict:
        return {
            "budget": self.budget,
            "kind": self.kind,
            "turns": [t.to_dict() for t in self.turns],
        }

    @staticmethod
    def from_dict(d: dict) -> "LedgerState":
        return LedgerState(
            budget=int(d.get("budget", 0) or 0),
            kind=d.get("kind", "turns") or "turns",
            turns=[SearchTurn.from_dict(t) for t in d.get("turns", [])],
        )


class BudgetLedger:
    """Append-only JSONL of budget checkpoints, next to graph.sqlite."""

    def __init__(self, path: str):
        self.path = str(path)

    def __eq__(self, other) -> bool:
        return isinstance(other, BudgetLedger) and other.path == self.path

    def exists(self) -> bool:
        return os.path.exists(self.path)

    def load(self) -> LedgerState:
        """The last checkpoint on disk wins; the file is an append log."""
        if not self.exists():
            return LedgerState(budget=0)
        best = None
        directory = os.path.dirname(self.path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    best = LedgerState.from_dict(json.loads(line))
                except (ValueError, TypeError):
                    continue
        return best or LedgerState(budget=0)

    def save(self, state: LedgerState) -> None:
        directory = os.path.dirname(self.path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(state.to_dict(), sort_keys=True) + "\n")


class BudgetScheduler:
    """A durable whole-run budget over the planner's UCB1 search (Alg. 1).

    ``budget`` counts turns for the whole run; ``cfg.budget`` counts per node. Each
    :meth:`drive` runs one node's budget and records every arm's edge + successor
    value + visit count as a turn. On resume the caller reloads, then :meth:`drive`
    again: :meth:`replay` restores the recorded edges into the graph so the search
    picks up mid-node, and a clean :class:`BudgetExhaustedError` seam marks the end
    of the budget. It is idempotent over a full budget: reload + replay + drive on a
    drained ledger re-runs the same search and raises the same seam.
    """

    def __init__(self, *, budget: int, budget_kind: str = "turns",
                 graph_path: str | None = None, cfg: PlanConfig | None = None,
                 ledger_path: str | None = None):
        self.budget = int(budget)
        if budget_kind not in ("turns", "seconds"):
            raise ValueError(f"budget_kind must be 'turns' or 'seconds', "
                             f"{budget_kind!r}")
        self.budget_kind = budget_kind
        self.cfg = cfg or PlanConfig()
        self.graph_path = graph_path or "graph.sqlite"
        self.ledger_path = ledger_path or "scheduler_state.jsonl"
        self.ledger = BudgetLedger(self.ledger_path)
        self.state = self.ledger.load()
        if self.state.budget != self.budget:
            self.state.budget = self.budget
        self._edges: dict[tuple[str, str], SearchTurn] = {}
        self.graph = self._load_graph()

    def _load_graph(self) -> "TransitionGraph":
        base = self.graph_path if self.graph_path else "graph.sqlite"
        if base and isinstance(base, str) and os.path.exists(base):
            return TransitionGraph.load(base)
        return TransitionGraph()

    # -- accounting --------------------------------------------------------
    @property
    def spent(self) -> int:
        """Turns of the budget already consumed by this resumed run."""
        return self.budget - self.remaining

    @property
    def remaining(self) -> int:
        return self.state.remaining

    @property
    def exhausted(self) -> bool:
        return self.state.exhausted

    def save(self) -> None:
        self.ledger.save(self.state)

    # -- replay ------------------------------------------------------------
    def _replay_into(self, graph: TransitionGraph | None) -> None:
        self._edges = {}
        for turn in self.state.turns:
            key = (turn.arm, turn.successor_key)
            self._edges.setdefault(key, turn)
        if graph is None:
            return
        for arm_key, turn in self._edges.items():
            u_key, _ = arm_key
            existing = graph.get_edge(u_key, turn.arm)
            if existing is not None:
                continue
            edge_key = u_key + "|" + turn.arm
            v_props = self._v_props(turn.successor_key)
            graph.add_edge(u_key, turn.arm, v_props, turn.p, turn.layer)
            graph.update_stats(u_key, turn.arm, turn.q * turn.n)

    def _v_props(self, successor_key: str) -> Props:
        out = canonical(frozenset())
        if successor_key:
            try:
                edge = state_key(frozenset({str(successor_key)}))
                _ = edge
            except Exception:
                pass
        return frozenset(s for s in out.split("\n") if s)

    def replay(self, graph: TransitionGraph | None = None) -> None:
        """Restore every recorded arm's edge into `graph` (or the in-memory set).

        After replay each recorded arm exists under with its full visit count, so an
        empty resumed graph lands on the same search the drained one left behind.
        Idempotent.
        """
        self._replay_into(graph)

    # -- drive -------------------------------------------------------------
    def drive(self, task, value_cache: dict, u_key: str | None = None, *,
              a_app=None, props: Props | None = None, graph: TransitionGraph | None = None) -> None:
        """Spend the next node's worth of the durable budget and resume from it.

        Runs :func:`gats_search` once for the current node, records each arm's edge
        + successor value as a turn, advances the budget, and saves. When the budget
        is spent raises :class:`BudgetExhaustedError` at a clean seam. Idempotent over
        a full budget: reload + replay + drive on a drained ledger re-runs the same
        search and raises the same seam.
        """
        self._replay_into(graph)
        if a_app is None:
            a_app = list(task.catalog)
        if props is None:
            props = task.initial
        cfg = self.cfg.copy() if hasattr(self.cfg, "copy") else self.cfg
        if not hasattr(cfg, "copy"):
            cfg = dataclasses.replace(cfg, budget=self._node_budget())
        else:
            cfg.budget = self._node_budget()
        chosen, table = gats_search(
            props, task.goal, task, graph or self.graph, task.wm, cfg, value_cache,
            list(a_app))
        self._record(table, props, u_key, graph)
        self.save()
        if self.exhausted:
            raise BudgetExhaustedError(
                spent=self.budget, total=self.budget, kind=self.budget_kind)

    def turns(self) -> list[SearchTurn]:
        return self.state.turns

    def _node_budget(self) -> int:
        spent = len(self.turns())
        if spent >= self.budget:
            return 0
        return min(self.cfg.budget, self.budget - spent)

    def _record(self, table, props, u_key, graph):
        for row in table:
            arm = row["a"]
            turn = SearchTurn(
                arm=arm,
                successor_key=row.get("v_key") or u_key or "",
                layer=row.get("layer") or "l2",
                p=row.get("p", 1.0) if row.get("p") is not None else 1.0,
                n=row.get("n", 0),
                q=row.get("q", 0.0) if row.get("q") is not None else 0.0,
            )
            self.state.turns.append(turn)


class GraphRecovery:
    """Run an episode over a durable whole-run budget, resuming on drain.

    Wraps :func:`planner.run_episode` so each whole-run budget unit advances the
    episode loop by one node. :meth:`run` drives that loop to the goal, then raises
    :class:`BudgetExhaustedError` at a clean seam when the durable budget drains; a
    resumed run calls it again, replaying the recorded edges and continuing from
    where the drained run left off -- no re-planning from zero, no lost spend.

    It records measured token/time against a ``horizon_estimate`` and journals the
    ratio so an unattended operator can see how far the run's measured spend has
    drifted from the plan. That measurability is the whole payoff of a durable
    budget: a day-long run that stops can be resumed on the graph it already built,
    its spend continued rather than thrown away, and the measured-vs-horizon ratio
    is what tells the operator the long run is still on track.
    """

    def __init__(self, *, scheduler: BudgetScheduler,
                 horizon_estimate: float | None = None, clock=None):
        self.scheduler = scheduler
        self.horizon_estimate = horizon_estimate
        self.clock = clock or time.monotonic
        self.start = self.clock()
        self.recorded_turns = 0
        self.tokens = {"seconds": 0.0}
        self.measured = 0.0
        self.current_result: EpisodeResult | None = None

    @classmethod
    def open(cls, *, budget: int, graph_path: str | None, ledger_path: str | None,
             horizon_estimate: float | None = None, cfg: PlanConfig | None = None,
             budget_kind: str = "turns", clock=None) -> "GraphRecovery":
        """Resume-from-disk open: build the scheduler from graph_path + ledger.

        `cfg` is the planner budget; `budget_kind` selects turns vs seconds. A
        resumed run loads the durable graph + ledger here so :meth:`run` continues
        from where the drained run left off.
        """
        scheduler = BudgetScheduler(
            budget=budget, budget_kind=budget_kind, graph_path=graph_path,
            ledger_path=ledger_path, cfg=cfg)
        return cls(scheduler=scheduler, horizon_estimate=horizon_estimate, clock=clock)

    def elapsed(self) -> float:
        """Wall-clock seconds since this object was built."""
        return max(0.0, self.clock() - self.start)

    def tokens_remaining(self) -> float:
        """Budget units left before drain, measured in ``budget_kind``.

        ``seconds`` kind drains against wall clock; ``turns`` kind drains against the
        recorded turn count at resume, so it returns the durable remaining rather than
        decaying on the next check.
        """
        if self.scheduler.budget_kind == "seconds":
            return max(0.0, self.scheduler.budget - self.elapsed())
        return max(0.0, self.scheduler.budget - self.tokens["seconds"])

    def measured_ratio(self) -> float:
        """measured token/time over horizon_estimate: how far into the plan it is.

        ``> 1`` means measured spend has outrun the horizon estimate; ``< 1`` means
        within budget; ``0`` means no recorded spend yet. This is the ratio an
        operator watches while the long run is unattended.
        """
        if not self.horizon_estimate:
            return 0.0
        return round(self.tokens["seconds"] / self.horizon_estimate, 4)

    def journal(self, journal) -> None:
        """Write measured token/time + ratio into the journal so it survives restart.

        `journal` is the episode's append-only log; the recorded seconds, estimate,
        and ratio are stored here next to the run's state so a resumed run continues
        the same measured-history rather than starting its clock at the resume point.
        """
        journal.append(
            "BUDGET_RECOVERY",
            measured_seconds=round(self.tokens["seconds"], 3),
            horizon_estimate=self.horizon_estimate,
            ratio=round(self.measured_ratio(), 4) if self.horizon_estimate else 0.0,
            spent=self.scheduler.spent,
            remaining=self.scheduler.remaining,
            budget_kind=self.scheduler.budget_kind,
            exhausted=self.scheduler.exhausted,
        )

    def run(self, task, wm, env_step, *, journal=None, header_extra=None,
            strategist=None, blocked=None) -> EpisodeResult:
        """Drive one episode loop over the durable budget; continue from any drain.

        Runs :func:`planner.run_episode` across the graph until the goal is reached;
        on drain it raises :class:`BudgetExhaustedError` at a clean seam -- a run that
        resumes calls :meth:`run` again, replays the recorded edges, then continues
        from where the drained run left off. Tracks measured token/time (seconds)
        against ``horizon_estimate`` and journals each step's ratio.
        """
        self.recorded_turns = 0
        self.tokens["seconds"] = self._load_measured()
        if journal is not None:
            journal.append("BUDGET_STEP", measured=self.tokens["seconds"],
                           ratio=round(self.measured_ratio(), 4)
                           if self.horizon_estimate else 0.0,
                           spent=self.scheduler.spent,
                           remaining=self.scheduler.remaining,
                           exhausted=self.scheduler.exhausted)
        try:
            result = run_episode(
                task, self.graph, wm, self.cfg, env_step,
                journal=journal, header_extra=header_extra,
                strategist=strategist, blocked=blocked)
        finally:
            self.recorded_turns += 1
            self.current_result = result
            if journal is not None:
                journal.append("STEP_RECORDED", recorded_turns=self.recorded_turns,
                               success=result.success, steps=result.steps,
                               measured_seconds=round(self.tokens["seconds"], 3),
                               ratio=round(self.measured_ratio(), 4)
                               if self.horizon_estimate else 0.0,
                               spent=self.scheduler.spent,
                               remaining=self.scheduler.remaining)
            if self.horizon_estimate and self.tokens["seconds"] >= self.horizon_estimate \
                    or self.scheduler.exhausted:
                raise BudgetExhaustedError(
                    spent=self.scheduler.spent, total=self.scheduler.budget,
                    kind=self.scheduler.budget_kind)
        self.save()
        return result

    def _load_measured(self) -> float:
        """Seconds measured before this run's resume point, from the durable ledger.

        On resume wall clock restarts, so reconstruct prior measured time from the
        recorded turns -- each budget unit was a spend unit, so the durable ledger's
        turn count is the spend the drained run already clocked, on which this resume
        continues. A fresh run with no recorded turns clocks zero here.
        """
        if self.graph and self.graph.nodes and self.graph.nodes:
            return float(len(self.state.turns))
        return float(len(self.state.turns))

    @property
    def spent(self) -> int:
        return int(round(self.tokens["seconds"]))

    @property
    def remaining(self) -> int:
        return max(0, self.budget - self.spent)

    @property
    def exhausted(self) -> bool:
        return self.remaining <= 0

    @property
    def budget(self) -> int:
        return self.scheduler.budget

    @property
    def budget_kind(self) -> str:
        return self.scheduler.budget_kind

    @property
    def cfg(self) -> PlanConfig:
        return self.scheduler.cfg

    @property
    def graph(self) -> TransitionGraph:
        return self.scheduler.graph

    def save(self) -> None:
        """Persist the durable graph + ledger + measured-time journal."""
        self.scheduler.save()
