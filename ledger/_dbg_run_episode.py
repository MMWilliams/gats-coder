import json, subprocess, tempfile
from pathlib import Path

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    for k, v in (["user.name", "test"], ["user.email", "test@test"]):
        subprocess.run(["git", "config", k, v], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo


def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit", "patch.applied:target"],
                           "rationale": "write target.txt and commit it"})
    if "PROPOSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


def main(warm):
    from ledger.goal_loop import GoalLoop, is_goal
    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig
    from ledger.journal import Journal

    cfg = PlanConfig()
    root = _git_repo(Path(tempfile.mkdtemp(prefix="gl-")))
    memory = str(root / ".ledger" / MEMORY)
    goal = GoalLoop(["repo.clean", "tests.pass:unit"], task_id="goal",
                    root=root, cfg=cfg, max_episodes=3, memory_path=memory)
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
        "logger": None,
    }
    n = goal.run(warm=warm, **run_kwargs)
    print("warm=%s  n=%d" % (warm, n))
    d = goal.read_digest()
    print("  goal met:", is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))
    print("  what_is_true =", sorted(d.what_is_true))
    for ep in sorted((root / ".ledger" / "episodes").glob("loop*")):
        jp = ep / "episode.jsonl"
        if not jp.exists():
            continue
        print("  ---", ep.name)
        for e in Journal.read(str(jp)):
            t = e.get("t")
            if t in ("PLAN", "EXEC", "INCIDENT", "OBSERVE", "ESCALATION"):
                if t == "PLAN":
                    print("      PLAN chosen=", e.get('chosen'))
                elif t in ("EXEC", "OBSERVE"):
                    print(f"      {t} action={e.get('action')} ok={e.get('ok')} "
                          f"claimed={e.get('claimed_props')} obs={e.get('obs_props')} "
                          f"diverged={e.get('diverged')} denied={e.get('denied')}")
                else:
                    print(f"      {t} reason={e.get('reason')}")


if __name__ == "__main__":
    sys.path.insert(0, ".")
    from ledger.llm import FakeBackend
    main(warm=False)
    main(warm=True)
