import subprocess, tempfile, os, json, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp_path) -> Path:
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo


def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit", "patch.applied:target"],
                           "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite", "provenance": []},
                           {"action": "Commit", "provenance": []},
                           {"action": "ApplyPatch:target", "provenance": []}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


def print_end(journal_path):
    from ledger.journal import Journal
    try:
        entries = current_run(Journal.read(str(journal_path)))
        end = next((e for e in reversed(entries) if e.get("t") == "END"), None)
        if end:
            print("   END keys:", sorted(end.keys()))
            print("   END final_props:", end.get("final_props"))
            print("   END next:", repr(end.get("next")), "success:", end.get("success"))
            print("   END goals:", sorted(end.get("goals", [])))
    except Exception as exc:
        print("   END read error:", exc)
    print("    journal has entries:", len(list(Journal.read(str(journal_path)))))


cfg = PlanConfig()
tmp = Path(tempfile.mkdtemp(prefix="gl-"))
root = _git_repo(tmp)
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=3,
                memory_path=str(root / ".ledger" / MEMORY))
kw = {"gate": lambda *a, **k: True, "slots": ["target"],
      "test_cmd": TEST_CMD, "backend": FakeBackend(_respond, id="fake")}

print("=== run warm=True ===")
n = goal.run(warm=True, **kw)
print("n =", n)
dg = goal.read_digest()
print("what_is_true =", sorted(dg.what_is_true))
print("is_goal clean+pass:", is_goal(["repo.clean", "tests.pass:unit"], set(dg.what_is_true)))
from ledger.goal_loop import loop_dir
rd = loop_dir(root, n=0)
print("loop_dir:", rd, "exists:", rd.exists())
if rd.exists():
    jp = rd / "episode.jsonl"
    print("journal:", jp)
    if jp.exists():
        print_end(jp)
print("=== run warm=False ===")
n2 = goal.run(warm=False, **kw)
print("n2 =", n2)
