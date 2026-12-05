import json
import subprocess
import tempfile
from pathlib import Path

import sys
sys.path.insert(0, "C:\\Users\\reese\\gats-coder")

from ledger.goal_loop import (GoalLoop, is_goal, loop_dir, _end, _final_props,
                              _next_edge, _success)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"


def _git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=root if False else repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo


def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit", "patch.applied:target"],
                           "rationale": "write target.txt and commit it"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"}, {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


cfg = PlanConfig()
tmp = Path(tempfile.mkdtemp(prefix="gl-"))
root = _git_repo(tmp)
memory = str(root / ".ledger" / MEMORY)
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=2, memory_path=memory)
run_kwargs = {
    "gate": lambda *a, **k: True,
    "slots": ["target"],
    "test_cmd": TEST_CMD,
    "backend": FakeBackend(_respond),
    "logger": None,
}
print("=== RUN 1 (warm=True, budget 2) ===")
n1 = goal.run(warm=True, **run_kwargs)
print("n1 =", n1)
d = goal.read_digest()
print("what_is_true =", sorted(d.what_is_true))
print("success =", d.success)
print("next =", d.next)
print("is_goal(repo.clean, tests.pass) =", is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))
print()
ep_list = sorted((root / ".ledger" / "episodes").glob("loop*"))
print("episode dirs:", [str(e) for e in ep_list])
for ep in ep_list:
    jp = ep / "episode.jsonl"
    print("\n---", ep.name, "journal exists:", jp.exists())
    if jp.exists():
        entries = Journal.read(str(jp))
        for e in entries:
            t = e.get("t")
            if t in ("EXEC", "OBSERVE", "INCIDENT", "PLAN", "ESCALATION"):
                if t in ("EXEC", "OBSERVE"):
                    print(f"   {t}: action={e.get('action')} ok={e.get('ok')} claimed={e.get('claimed_props')} obs={e.get('obs_props')} diverged={e.get('diverged')} denied={e.get('denied')}")
                else:
                    print("   PLAN:", e.get("chosen")) if t == "PLAN" else print("   ESC:", e.get("reason") if e.get("reason") else "")
        en = _end(jp)
        print("   END:", json.dumps({k: en[k] for k in en if k in ("final_props", "success", "plan")}))
        print("   next_edge:", _next_edge(jp)[0], "| success:", _success(jp))
