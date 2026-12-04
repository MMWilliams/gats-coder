import subprocess, tempfile, os, json, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop, is_goal, loop_dir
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
        return json.dumps({"goal": ["repo.clean","tests.pass:unit","patch.applied:target"],
                           "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite", "provenance": []},
                           {"action": "Commit", "provenance": []},
                           {"action": "ApplyPatch:target", "provenance": []}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

cfg = PlanConfig(budget=4, max_steps=10)
tmp = Path(tempfile.mkdtemp(prefix="gl-"))
root = _git_repo(tmp)
goal = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=3)
kw = {"gate": lambda *a, **k: True, "slots": ["target"],
      "test_cmd": TEST_CMD, "backend": FakeBackend(_respond, id="fake")}
n = goal.run(**kw)
print("\n\n=== n =", n, "===")
ep = sorted((root/".ledger"/"episodes").glob("loop*"))
for d in ep:
    print("\n#####", d.name)
    jp = d / "episode.jsonl"
    if not jp.exists():
        print("  (no journal)")
        continue
    entries = current_run(Journal.read(str(jp)))
    for e in entries:
        t = e.get("t")
        body = {k:v for k,v in e.items() if k!="table" and k not in ("plan",)}
        print(f"  {t:12} {json.dumps(body, default=str)[:420]}")
    end = next((e for e in reversed(entries) if e.get("t")=="END"), None)
    if end:
        print("  --- END final_props:", end.get("final_props"))
        print("  --- END next:", repr(end.get("next")), "success:", end.get("success"))
        print("  --- END goals:", sorted(end.get("goals", [])))
