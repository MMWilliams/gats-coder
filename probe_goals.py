import sys, subprocess, json
from pathlib import Path
sys.path.insert(0, ".")
from ledger.leader import (run_subagent, child_works, new_subagent_id,
                           read_child, child_episode_dir)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig


def git(*a, cwd):
    subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True)


def make_responder(goal_props):
    def respond(prompt):
        if "GOAL" in prompt.upper():
            target = prompt  # save the prompt to probe
            return json.dumps({"goal": goal_props, "rationale": "ok"})
        return f"FILE: target.txt\n```\nok```\n"
    return respond


def gate(*a, **k):
    return True


def go(goal_props, task_text):
    ep = Path("aep") / "leader_test"
    ep.mkdir(parents=True, exist_ok=True)
    shutil.rmtree("arepo")
    repo = Path("arepo"); repo.mkdir()
    if not repo.joinpath(".git").exists():
        git("init", "-q", cwd=repo); git("config", "user.name", "t", cwd=repo)
        git("config", "user.email", "t@t", cwd=repo)
        (repo / "main.txt").write_text("base\n")
        git("add", "-A", cwd=repo); git("commit", "-q", "-m", "base", cwd=repo)
    wt = repo / "worktree"; wt.mkdir()
    cid = new_subagent_id(ep)
    result, executor, epdir = run_subagent(parent_repo_root=repo.resolve(),
                 parent_episode_dir=ep, child_id=cid,
                 task_text=task_text,
                 test_cmd=[sys.executable, "-m", "pytest", "-q"],
                 cfg=PlanConfig(max_steps=10), worktree=str(wt),
                 profile="attended", slots=["target"],
                 required_patch_slot="target",
                 backend=FakeBackend(make_responder(goal_props)),
                 product_review=False, gate=gate)
    jpath = ep / cid / "episode.jsonl"
    print("goal=", goal_props, "task=", task_text)
    print("  success=", result.success,
          "props=", dict(result.final_props))
    for ln in jpath.read_text().splitlines():
        if ln.strip():
            e = json.loads(ln)
            t = e.get("t")
            if t in ("END", "EVAL", "PLAN", "EXEC"):
                print("  t=%s ok=%s reason=%s step=%s" % (
                    t, e.get("success"), json.dumps(e.get("reason"))[:80],
                    e.get("step")))
    print("  target.txt exists in worktree:", (wt / "target.txt").exists())


import shutil
target_props = ["repo.clean", "tests.pass:unit", "patch.applied:target"]
go(target_props, "create the target file target.txt with content hello")
only_props = ["repo.clean", "tests.pass:unit"]
go(only_props, "create the target file target.txt with content hello")
only_prop = ["patch.applied:target"]
go(only_prop, "create the target file target.txt with content hello")
