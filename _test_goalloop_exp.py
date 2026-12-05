import json
import subprocess
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, "C:\\Users\\reese\\gats-coder")

from ledger.goal_loop import GoalLoop, is_goal, loop_dir, _end
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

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


def main():
    cfg = PlanConfig()
    root = _git_repo(Path(tempfile.mkdtemp(prefix="gl-")))
    memory = str(root / ".ledger" / MEMORY)
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=3,
                    memory_path=memory)
    run_kwargs = {
        "gate": lambda *a, **k: True,
        "slots": ["target"],
        "test_cmd": TEST_CMD,
        "backend": FakeBackend(_respond),
        "logger": None,
    }
    n1 = goal.run(warm=True, **run_kwargs)
    print("n1 =", n1)
    d = goal.read_digest()
    print("what_is_true =", sorted(d.what_is_true))
    print("success =", d.success, "| next =", repr(d.next))
    print("is_goal(repo.clean, tests.pass) =",
          is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))
    ep_list = sorted((root / ".ledger" / "episodes").glob("loop*"))
    print("\nepisode dirs:", [str(e) for e in ep_list])
    for ep in ep_list:
        jp = ep / "episode.jsonl"
        print("\n---", ep.name, "exists:", jp.exists())
        if jp.exists():
            entries = Journal.read(str(jp))
            for e in entries:
                t = e.get("t")
                if t == "EXEC":
                    print(f"   EXEC action={e.get('action')} ok={e.get('ok')} "
                          f"claimed={e.get('claimed_props')} obs={e.get('obs_props')} "
                          f"diverged={e.get('diverged')} denied={e.get('denied')}")
                elif t == "PLAN":
                    print("   PLAN chosen=", e.get("chosen"))

if __name__ == "__main__":
    main()
