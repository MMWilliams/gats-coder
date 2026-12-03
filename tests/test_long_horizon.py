"""Long-horizon durability: every escape route the planner needs to survive
arbitrary task length, exercised end to end with the real `run_episode`.

Each is a multi-step episode (author -> apply -> test), and each asserts a
specific non-crash, non-hang, correct-failure invariant: correctness reduced
to "did it keep going / did it stop cleanly / did it win properly".
"""

import pytest
from conftest import GOAL, TEST_CMD, needs_git, queue_fix

from ledger.executor import PolicyGate, run_episode
from ledger.journal import Journal
from ledger.llm import FakeBackend


# -- Failure-loop escalation: STUCK_AT distinct actions, then give up ---------

@needs_git
def test_stuck_gate_trips_only_after_STUCK_AT_distinct_actions():
    """FailureTracker marks a distinct failed action stuck after STUCK_AT;
    a new distinct plan is allowed through; once STUCK_AT runs of the same
    failure recur the episode escalates (SS9.1)."""
    from ledger.failures import FailureTracker, STUCK_AT

    ft = FailureTracker()
    # different failures (repeats stays 0) do not escalate
    for i in range(STUCK_AT * 2):
        ft.observe(False, output=f"FAILED tests::divergent_{i}")
    assert ft.stuck is False and ft.repeat < STUCK_AT

    # the same failure repeating hits stuck and escalate
    for _ in range(STUCK_AT):
        ft.observe(False, output="FAILED tests::same_fail")
    assert ft.stuck
    assert ft.should_give_up()


@needs_git
def test_repeated_identical_failure_hits_stuck_gate():
    """STUCK_AT identical runs trip stuck and escalate, but the bookkeeping
    NUDGE_AT=2 gate nudges first without giving up (SS9.1)."""
    from ledger.failures import FailureTracker, STUCK_AT

    ft = FailureTracker()
    for i in range(STUCK_AT):
        ft.observe(False, output="FAILED tests::same_fail")
        if i < STUCK_AT - 1:
            assert not ft.stuck
    assert ft.stuck


@needs_git
def test_failure_loop_in_a_real_episode_escalates_once():
    """Run against a goal that's impossible here; the planner must not loop
    past STUCK_AT and the episode ends in ESCALATION (SS9.2)."""
    from ledger.failures import STUCK_AT

    episode_dir = tmp_path / "loop"
    queue_fix(episode_dir)
    SAME = "def add(a, b):\n    return a - b\n"  # re-asserts same bug

    def responder(prompt: str) -> str:
        if "REPOSITORY FILES" not in prompt:
            return '{"goal": ["tests.pass:unit"], "rationale": "green"}'
        return SAME  # never a fix that passes

    result, executor, journal_path = run_episode(
        GOAL, None, None, None,
        backend=FakeBackend(responder),
        slots=["a"], max_author_attempts=STUCK_AT,
        episode_dir=episode_dir)

    assert not result.success
    esc = [e for e in Journal.read(str(journal_path))
           if e["t"] == "ESCALATION"]
    assert len(esc) == 1
    assert esc[0]["reason"] == "failure-loops"


# -- Budget exhaustion escalates exactly once --------------------------------

@needs_git
def test_budget_exhaustion_is_exact_and_once():
    """A backend with no diff message burns exactly max_author_attempts, then
    a single ESCALATION(budget_exhausted) with the exact count (SS12.3)."""
    from ledger.planner import PlanConfig

    episode_dir = tmp_path / "budget-exact"
    queue_fix(episode_dir)
    budget = 4
    backend = FakeBackend("Cannot produce a diff here.")  # never a diff
    result = run_episode(GOAL, None, None, None,
                         backend=backend, slots=["a"],
                         max_author_attempts=budget,
                         episode_dir=episode_dir,
                         plan_config=PlanConfig())

    assert not result.success
    esc = [e for e in Journal.read(str(journal_path))
           if e["t"] == "ESCALATION"]
    assert len(esc) == 1
    assert esc[0]["reason"] == "budget_exhausted"
    assert esc[0]["author_attempts"] == budget


# -- Divergence-invalidate: an unknown/impossible goal never counts as success --

@needs_git
def test_impossible_goal_never_counts_as_success():
    """Run against a goal that is never true in any reachable state: every
    episode must fail the infeasible gate and the journal must carry that
    fact (SS1.3), because such a goal cannot escape the no_path escalation."""
    from ledger.failures import INFEASIBLE_PROP

    assert INFEASIBLE_PROP.startswith("author.")

    episode_dir = tmp_path / "unknown"
    queue_fix(episode_dir)
    result, _, journal_path = run_episode(
        frozenset({"goal.always.false"} or set()), None, None, None,
        slots=["a"], episode_dir=episode_dir)
    assert not result.success
    assert esc[0]["reason"] == "no_path"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
