import json
import os
import subprocess
import shutil
from pathlib import Path

from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.goal_loop import GoalLoop, is_goal
from ledger.journal import Journal, current_run

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]


def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"], "rationale": "x"})
    if "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello\n```\n"


def _git_repo(p):
    subprocess.run(["git", "init", "-q"], cwd=p, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=p, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=p, check=True)
    (p / ".gitignore").write_text("x\n")
    subprocess.run(["git", "add", "-A"], cwd=p, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=p, check=True)
    (p / "target.txt").write_text("base")
    return p


def run_case(name, warm):
    tmp = Path(f"tmp_{name}").resolve()
    if tmp.exists():
        shutil.rmtree(tmp)
    (tmp / "repo").mkdir(parents=True)
    root = _git_repo(tmp / "repo")
    mem = str(root / ".ledger" / "memory.jsonl")
    cfg = PlanConfig()
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=2,
                    memory_path=mem)
    rk = {"gate": lambda *a, **k: True, "slots": ["target"],
          "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
    n = goal.run(warm=warm, **rk)
    dg = goal.read_digest()
    jf = root / ".ledger" / "episodes" / "loop" / "episode.jsonl"
    entries = current_run(Journal.read(str(jf))) if jf.exists() else []
    end = None
    for e in entries:
        if isinstance(e, dict) and e.get("t") == "END":
            end = e
    res = {"name": name, "n": n,
           "what_is_true": sorted(dg.what_is_true),
           "success": dg.success,
           "is_goal_2": is_goal(["repo.clean", "tests.pass:unit"], set(dg.what_is_true)),
           "is_goal_3": is_goal(["repo.clean", "tests.pass:unit", "patch.applied:target"], set(dg.what_is_true))}
    if end is not None:
        res["final_props"] = end.get("final_props")
        res["success_end"] = end.get("success")
        res["next"] = end.get("next")
    elif jf.exists():
        res["END_missing_in_journal"] = True
    else:
        res["no_journal"] = True
    # Also dump full journal END for debugging
    res["all_journal_types"] = [e.get("t") for e in entries
                                if isinstance(e, dict)]
    return res


out = {name: run_case(name, warm)
       for name, warm in (("warm", True), ("cold", False))}

with open("trace_out.txt", "w", encoding="utf-8") as f:
    f.write(json.dumps(out, indent=2, default=str))
