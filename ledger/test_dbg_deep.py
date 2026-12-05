import json, subprocess, tempfile
from pathlib import Path
import sys
sys.path.insert(0, "C:\\Users\\reese\\gats-coder")
from ledger.goal_loop import GoalLoop, is_goal, _end, _final_props, _next_edge
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"

def _git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo

def _respond(tmp_path, tag):
    def r(prompt):
        up = prompt.upper()
        if "GOAL" in up:
            return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                          "patch.applied:target"],
                               "rationale": "write target.txt and commit it"})
        if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
            return json.dumps([{"action": "RunSuite"},
                               {"action": "Commit"},
                               {"action": "ApplyPatch:target"}])
        if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
            return json.dumps({"ok": True})
        return "FILE: target.txt\n```\nHello World\n```\n"
    return r

tmp_path = Path(tempfile.mkdtemp())
root = _git_repo(tmp_path)
cfg = PlanConfig()
memory = str(root / ".ledger" / MEMORY)

backend = FakeBackend(_respond(tmp_path, "run1"))
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": TEST_CMD,
    "backend": backend,
}
n = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=3,
                memory_path=memory).run(warm=False, **run_kwargs)

print("=== n =", n)
for ep in sorted((root/".ledger/episodes").glob("*")):
    for jp in sorted(ep.glob("episode*.jsonl")):
        print("=== EP", ep.relative_to(root), jp.name)
        entries = Journal.read(str(jp))
        # print HEADER + all PLAN/OBSERVE/EXEC/gate
        for e in entries:
            if e["t"] in ("HEADER","PLAN","OBSERVE","EXEC","END","GATE"):
                print("  ", e["t"], json.dumps(e, default=str)[:400])
