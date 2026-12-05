"""Nested agents (SS9.1): a parent agent runs another episode to fill one gap.

A coding agent that does everything in one session is bounded by how much
context it can hold and how many tokens it can spend before it forgets the
goal. Cline and Claude Code fork work into subagents, each with its own
scope and its own journal, and the parent reads them back as facts. Ledger
already runs one episode per worktree with a journaled result; the parent
runs a *second* episode in a directory it owns, then reads the child's own
END record to learn whether the child reached its target -- the same
sensor-reads-a-fact shape everything else uses.

The child worktree lives inside the parent's own directory (under
``<episode_dir>/<child_id>/worktree`` by default), so the child's files land
in the parent's repo and its journal is under the parent's ``.ledger`` where
the parent reaches them. The child runs with the same backend, the same risk
gate, the same sensor bank -- a nested agent is not a free-running process,
it is another episode the parent can hold in its hands and check.
"""

from __future__ import annotations

from pathlib import Path

from .executor import EpisodeResult, RepoExecutor, run_repo_episode
from .journal import Journal


def child_episode_dir(parent_episode_dir: Path, child_id: str) -> Path:
    """Where the child's own episode files go, under the parent's directory.

    The child's journal lives at ``<child_dir>/episode.jsonl`` and its work in
    ``<child_dir>/worktree``; the parent reads that file to learn whether the
    child reached its target. Both live inside the parent so the child's files
    and its own record stay together.
    """
    d = Path(parent_episode_dir) / child_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def new_subagent_id(parent_episode_dir: Path) -> str:
    """A unique child id inside the parent's episode directory.

    ``run_repo_episode`` derives the worktree branch from the episode dir, so
    the id must be stable across retries of the same parent. Count the
    parent's ``agent-*`` ids and append the first free one.
    """
    agents_dir = Path(parent_episode_dir) / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    seen = set()
    for agent in agents_dir.glob("agent-*"):
        try:
            seen.add(agent.name)
        except OSError:  # pragma: no cover - agent vanished mid-scan
            continue
    i = 1
    while True:
        cand = f"agent-{i:03d}"
        if cand not in seen:
            return cand
        i += 1


def run_subagent(*, parent_repo_root, parent_episode_dir, child_id,
                 task_text="", goal=None, goal_extra=None, backend=None,
                 cfg=None, gate=None, skill_overrides=None, slots=None,
                 context_files=None, test_cmd=None, l2_path=None,
                 l3_cache_path=None, profile="attended",
                 max_author_attempts=6, author_timeout=None,
                 strategise=False, research=True, design_review=False,
                 design_threshold=6.5, design_model="", product_kind="",
                 product_require=None, product_review=True, push=False,
                 pr=False, resume=False, hooks=None, progress=None,
                 seed_graph_path=None, mcp_config=None,
                 required_patch_slot=None, worktree=None) -> \
        tuple[EpisodeResult, RepoExecutor, Path]:
    """Run a nested agent episode; return (result, executor, episode_dir).

    The child runs in ``worktree`` if the parent passes one, otherwise under
    ``parent_episode_dir/<child_id>/worktree`` in the parent's repo. It
    compiles ``task_text`` into a goal (or uses a parent-supplied ``goal``,
    which skips compilation), builds the authoring catalog from ``slots``, and
    journals its run. The parent reads the child's END record through
    :func:`read_child` to learn the outcome.
    """
    parent_episode_dir = Path(parent_episode_dir)
    from .executor import _protect_scratch, attended_gate
    if worktree is not None:
        worktree_dir = Path(worktree)
        _protect_scratch(parent_episode_dir)
        _protect_scratch(worktree_dir)
        worktree_dir.mkdir(parents=True, exist_ok=True)
    else:
        worktree_dir = child_episode_dir(parent_episode_dir, child_id) / "worktree"
        worktree_dir.mkdir(parents=True, exist_ok=True)
    _protect_scratch(parent_episode_dir)
    work = child_episode_dir(parent_episode_dir, child_id)

    if gate is None:
        gate = attended_gate()
    if test_cmd is None:
        test_cmd = ["python", "-c", "import sys; sys.exit(0)"]

    result, executor, _child_dir = run_repo_episode(
        parent_repo_root, work, goal, test_cmd,
        cfg=cfg, gate=gate,
        task_text=task_text, backend=backend,
        skill_overrides=skill_overrides, slots=slots,
        context_files=context_files,
        l2_path=l2_path, l3_cache_path=l3_cache_path,
        profile=profile, max_author_attempts=max_author_attempts,
        author_timeout=author_timeout, strategise=strategise,
        research=research, design_review=design_review,
        design_threshold=design_threshold, design_model=design_model,
        product_kind=product_kind, product_require=product_require,
        product_review=product_review, push=push, pr=pr, resume=resume,
        hooks=hooks, progress=progress, seed_graph_path=seed_graph_path,
        mcp_config=mcp_config, required_patch_slot=required_patch_slot,
    )
    _protect_scratch(parent_episode_dir)
    # The child's own episode files live in the child dir; the parent looks up
    # the child's verdict there, so the parent's reported episode directory is
    # its own -- read_child(parent_episode_dir, child_id) reaches the child.
    return result, executor, parent_episode_dir


def applied_marker_dir(episode_dir: Path, child_id: str) -> Path:
    """Where the child records applied patches: ``<episode_dir>/<child_id>/applied/``.

    A child that applied the required patch moves it here as
    ``<slot>.patch`` (see ``ApplyPatchSkill``); a child that built nothing
    applies nothing, so this directory stays empty. The parent uses presence
    of a patch in it as the sensor that the child's own END ``success`` was
    about a real build, not an empty pass over stale state.
    """
    d = Path(episode_dir) / child_id / "applied"
    return d


def applied_marker_present(episode_dir: Path, child_id: str) -> bool:
    """True when the child left a ``<slot>.patch`` in its applied dir.

    The applied patch is the child's own sensor-verified artifact. Checking
    it here gates the parent on what the child *did* rather than what the
    child's END ``success`` *claims*, which is exactly where a "built no file"
    run self-certifies: the suite is green over the previous run's stale file,
    so the END still says True even though the child applied nothing this run.
    """
    d = applied_marker_dir(episode_dir, child_id)
    try:
        for f in d.iterdir():
            if f.is_file() and f.suffix == ".patch":
                return True
        return False
    except OSError:
        return False


def read_child(episode_dir: Path, child_id: str) -> dict:
    """Read a child episode's own END record so the parent can trust it.

    The journal's END is the child's verdict, written by the child's executor,
    not by the child's author. ``success`` is True only when the child reached
    its goal under its own run. The parent reads this, never the author's word,
    the same way everything else in ledger becomes a fact only after a sensor.

    A child that built no file applies no patch, so the applied-patch marker
    under ``applied/`` is empty; the parent treats such an END as
    not-``success`` even though the child's green suite over stale state can
    make the END say True. Presence of a ``<slot>.patch`` is the sensor that
    the build was real.
    """
    try:
        entries = Journal.read(str(episode_dir / child_id / "episode.jsonl"))
    except (OSError, ValueError):
        return {"success": False, "reason": f"child journal missing"}
    for entry in entries:
        if entry.get("t") == "END" or entry.get("t") == "ESCALATION":
            ok = entry.get("success", False)
            reason = entry.get("reason", "") if ok else entry.get("reason")
            if ok and not applied_marker_present(episode_dir, child_id):
                # A green suite over a stale file self-certifies; the applied
                # patch is the sensor the build was real. No patch -> no build.
                ok = False
                reason = "" if reason else "no patch applied this run"
            return {"success": bool(ok), "steps": int(entry.get("steps", 0)),
                    "reason": reason or ""}
    return {"success": False, "reason": "child did not END"}


def child_works(*, parent_repo_root, parent_episode_dir, child_id,
                task_text="", goal=None, goal_extra=None, backend=None,
                cfg=None, gate=None, skill_overrides=None, slots=None,
                context_files=None, test_cmd=None, l2_path=None,
                l3_cache_path=None, profile="attended",
                max_author_attempts=6, author_timeout=None,
                strategise=False, research=True, design_review=False,
                design_threshold=6.5, design_model="", product_kind="",
                product_require=None, product_review=True, push=False,
                pr=False, resume=False, hooks=None, progress=None,
                seed_graph_path=None, mcp_config=None,
                required_patch_slot=None, worktree=None) -> bool:
    """Run a subagent and return True only if it reached its own target.

    A convenience around :func:`run_subagent` + :func:`read_child`: the parent
    gets a fact (did the child succeed) to gate the next move, not a result
    object it has to interpret again. Reads the child's END from the child's
    journal under the parent's ``.ledger``.
    """
    from .goal import GoalCompileError
    child_dir = child_episode_dir(parent_episode_dir, child_id)
    # Start the child from a clean slate: drop a stale target.txt from an
    # earlier run, its journal, snapshots and any left-over worktree lock, so
    # `patch.applied:target` reflects this run only.
    import shutil as _shp
    if child_dir.exists():
        for _ in range(8):
            try:
                _shp.rmtree(child_dir)
                break
            except OSError:
                import time as _t
                _t.sleep(0.3)
    try:
        run_subagent(
            parent_repo_root=parent_repo_root,
            parent_episode_dir=parent_episode_dir,
            child_id=child_id,
            task_text=task_text, goal=goal, goal_extra=goal_extra,
            backend=backend, cfg=cfg, gate=gate,
            skill_overrides=skill_overrides, slots=slots,
            context_files=context_files, test_cmd=test_cmd,
            l2_path=l2_path, l3_cache_path=l3_cache_path,
            profile=profile, max_author_attempts=max_author_attempts,
            author_timeout=author_timeout, strategise=strategise,
            research=research, design_review=design_review,
            design_threshold=design_threshold, design_model=design_model,
            product_kind=product_kind, product_require=product_require,
            product_review=product_review, push=push, pr=pr, resume=resume,
            hooks=hooks, progress=progress, seed_graph_path=seed_graph_path,
            mcp_config=mcp_config, required_patch_slot=required_patch_slot,
            worktree=worktree,
        )
    except GoalCompileError:
        return False
    work = child_episode_dir(parent_episode_dir, child_id)
    return read_child(parent_episode_dir, child_id)["success"]
