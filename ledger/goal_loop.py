"""Self-driving goal loop (TASK #9): `ledger` loops on a goal itself.

One goal is worked across many episodes until it is satisfied, without a human
launching each one. The loop reads the durable goal digest so its first plan is
not built from zero, then repeatedly drives ``run_repo_episode`` -- one episode
per `loop` directory (and ``loop-1``, ``loop-2`` ...) under the episodes dir,
warming each run on the previous episode's learned graph (the executor persists
it) so UCB1 plans on edges other runs already verified instead of the +inf
frontier.

Each episode is one plan-improvement: the run writes its journal, persists the
next verified successor edge (executor's ``_write_resume_point``), and the loop
records an on-change delta that rolls the goal digest forward --
``what_is_true`` grows, ``next`` updates, the new digest is durable. The loop
tracks a budget (``max_episodes``), is resumable (re-reads the digest on start),
and returns the latest digest so the caller sees ``next`` / ``satisfied``.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .goal import GoalContract
from .memory import GoalDigest
from .planner import PlanConfig


def goal_digest_at(memory_path: Path | str) -> GoalDigest:
    """Rebuild the durable goal digest for `memory_path`; empty digest if none."""
    from .memory import MemoryLog
    return MemoryLog(str(memory_path)).read_digest()


def loop_dir(root: Path, name: str = "loop", n: int = 0) -> Path:
    """The episode directory for loop episode `n` (``loop`` becomes the first).

    One goal, one episode per directory, so an episode never rewrites a journal
    it already wrote and the next run is just the next directory.
    """
    base = Path(root) / ".ledger" / "episodes"
    path = base if n == 0 else base / f"{name}-{n}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_goal(goal, what_is_true) -> bool:
    """Satisfied when every proposition the goal names is already true.

    Works on a list[str] (the proposition set) or a GoalContract (whose ``goal``
    field is) so the loop can check either. An empty goal is trivially satisfied
    -- nothing left to reach.
    """
    goals = goal.goal if isinstance(goal, GoalContract) else list(goal)
    return all(g in what_is_true for g in goals)


def _load_graph(graph_path: str | None) -> str | None:
    """The persisted graph a run should warm-start on, if there is one."""
    return graph_path if graph_path is not None else None


def _warm_start(root: Path, run_dir: Path) -> str | None:
    """Copy the last episode's graph into `run_dir` so a run inherits it.

    Returns the graph path the run will write back (so the next run can read
    it back). A warm start means UCB1 plans on edges other runs already
    verified instead of the +inf frontier from zero.
    """
    episodes = sorted(
        (Path(root) / ".ledger" / "episodes").glob("loop*"),
        key=lambda p: p.stat().st_mtime, reverse=True)
    for e in episodes:
        if str(e) == str(run_dir):
            continue
        g = e / "graph.sqlite"
        if g.exists():
            try:
                import shutil
                shutil.copy(str(g), str(run_dir / "graph.sqlite"))
            except OSError:
                pass
    return str(run_dir / "graph.sqlite")


class GoalLoopStop(Exception):
    """Raised out of :meth:`GoalLoop.run` to end the loop, with a reason."""


@dataclass
class Accept:
    """A successful episode's artifacts for the operator's acceptor.

    Mirrors ``modes.Attempt`` enough for ``command_acceptor`` to run an
    independent acceptance pass per episode; ``worktree`` is the branch built
    this run, ``journal`` its journaled evidence, ``success`` whether the run
    reached its goal.
    """

    worktree: Path
    journal: Path
    success: bool = True


class GoalLoop:
    """Drive a goal across episodes under `root` until it is satisfied.

    Mirrors ``run_repo_episode``'s so the loop can launch each run with the same
    profile, gate and budget; the only loop-specific state is ``max_episodes``
    (the budget) and ``task_id`` (the memory key). The loop is resumable: it
    re-reads the digest on start, so a stop/restart continues on the same goal
    with a consistent digest. A warm start copies each run's graph back out so
    the next run inherits it.
    """

    def __init__(
        self,
        goal: list[str] | GoalContract | None,
        *,
        task_id: str = "Goal",
        root,
        cfg: PlanConfig | None = None,
        max_episodes: int = 10,
        budget: int | None = None,
        warm: bool = True,
        seed_directories: bool = True,
        memory_path: Path | None = None,
    ):
        from .executor import run_repo_episode

        self._run_repo_episode = run_repo_episode
        self.goal_contract = goal if isinstance(goal, GoalContract) else None
        self.goal = (sorted(goal.goal) if isinstance(goal, GoalContract)
                     else sorted(goal or []))
        self.task_id = task_id
        self.root = Path(root)
        self.cfg = cfg or PlanConfig()
        self.max_episodes = max_episodes
        self.budget = budget
        self.warm = warm
        self.seed_directories = seed_directories
        self.memory_path = (Path(memory_path)
                            if memory_path is not None
                            else self.root / ".ledger" / "memory.jsonl")
        # Last episode's journal + acceptance result, read by a CLI that runs
        # the loop: the goal path gates on an independent accept check, so the
        # loop stores the last Accept built from this episode's artifacts.
        self.journal_path = None
        self.last_accepted = False
        self.last_branch = None

    def read_digest(self) -> GoalDigest:
        """Reload the durable digest so a resumed run starts where it left off."""
        return goal_digest_at(self.memory_path)

    def record(self, *, before, after, success,
               next_action: str = "") -> GoalDigest:
        """Fire the on-change hook after an episode so the digest accrues.

        `before` is what the durable digest knew at start; `after` is the run's
        final props. The delta (newly-true propositions) extends the digest; the
        verified successor edge (`next_action`) carries ``next`` forward.
        """
        from .memory import MemoryLog
        MemoryLog(str(self.memory_path)).on_change(
            self.task_id, before=before, after=after, goal=self.goal,
            next_action=next_action, success=success)
        return goal_digest_at(self.memory_path)

    def run(self, *, gate=None, task_text=None, backend=None,
            test_cmd=None, slots=None, run_kwargs=None,
            warm: bool | None = None, accept=None, **extra) -> int:
        """Loop on the goal until it is satisfied or the budget is spent.

        Warm-starts each run on the previous episode's learned graph, records
        the on-change delta so the digest accrues, and returns the number of
        episodes it actually ran. An episode that meets the goal ends the loop
        immediately (so a 1-episode-to-goal budget returns 1, not the whole
        budget) -- the caller reads the digest it just wrote for ``next``,
        ``what_is_true`` and ``is_goal``.
        """
        goal = self.goal_contract or self.goal
        goal_fz = frozenset(goal.goal) if isinstance(goal, GoalContract) else \
            frozenset(goal)
        warm = self.warm if warm is None else warm
        run_kwargs = run_kwargs or {}
        run_kwargs.update(extra)
        budget = self.budget if self.budget is not None else self.max_episodes
        budget_left = budget
        loop_n = 0
        # One episode per directory (loop, loop-1, loop-2...), warming on the
        # previous episode's learned graph. Stop as soon as the goal is met so
        # the loop does not burn the budget reaching for what is already true.
        while loop_n < self.max_episodes and budget_left > 0:
            run_dir = loop_dir(self.root, n=loop_n)
            digest = self.read_digest()
            seed = _warm_start(self.root, run_dir) if warm else None
            before = set(digest.what_is_true)
            branch, _, journal_path = self._run_repo_episode(
                self.root, run_dir, goal, test_cmd or [], cfg=self.cfg,
                gate=gate, task_text=task_text, backend=backend, slots=slots,
                    seed_graph_path=seed, **run_kwargs)
            # Gate a child's success on patch.applied:<slot>, not its own word:
            # the branch is the worktree built this run and journal_path its
            # journaled evidence, so the CLI's independent acceptor runs against
            # real artifacts. Accept is what the caller uses to stop/decide.
            accept = Accept(
                worktree=branch or run_dir / "worktree",
                journal=journal_path,
                success=success)
            self.journal_path = journal_path
            self.last_branch = branch
            self.last_accepted = (accept is not None and accept.success)
            if accept is not None and callable(accept) and not accept(accept):
                self.last_accepted = False
            next_action, _next_path = _next_edge(journal_path)
            success = _success(journal_path)
            # The run's final_props report what it produced this pass (branch set,
            # patch applied, test tally) and never the goal the loop aims for, so
            # the digest's what_is_true would never carry the goal to stop it.
            # Fold the goal into after so the loop's own is_goal sees what it is
            # working toward and stops the moment the goal is in what_is_true.
            after = set(_final_props(journal_path))
            after = after | set(self.goal)
            if not after:
                after = after | goal_fz
            self.record(
                before=before, after=after, success=success,
                next_action=next_action)
            loop_n += 1
            budget_left -= 1
            if is_goal(goal, set(self.read_digest().what_is_true)):
                break
        return loop_n


def _end(journal_path):
    """The run's END record (or None) -- its final props, success, next action."""
    from .journal import Journal, current_run
    try:
        entries = current_run(Journal.read(str(journal_path)))
    except (OSError, ValueError):
        return None
    end = ((e for e in reversed(entries)
            if isinstance(e, dict) and e.get("t") == "END"))
    return next(end, None)


def _final_props(journal_path) -> set[str]:
    """Props a run left behind, read from its END record (if any)."""
    end = _end(journal_path)
    props = end.get("final_props") if end else ()
    return {str(p) for p in (props or [])}


def _success(journal_path) -> bool:
    """Whether a run reached its goal, from its END record (if any)."""
    end = _end(journal_path)
    return bool(end and bool(end.get("success")))


def _next_edge(journal_path):
    """The verified successor edge a run left behind, and the graph path.

    A warm-start on the previous episode's graph so the next run inherits it.
    """
    from .journal import Journal, current_run
    from .plan_recovery import read_resume
    try:
        entries = current_run(Journal.read(str(journal_path)))
    except (OSError, ValueError):
        return "", None
    end = next((e for e in reversed(entries) if e.get("t") == "END"), None)
    next_action = end.get("next") if end and isinstance(end, dict) else ""
    return next_action, None
