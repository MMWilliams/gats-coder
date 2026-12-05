import sys, tempfile, subprocess, json
from pathlib import Path
sys.path.insert(0, ".")
from ledger.leader import (run_subagent, child_works, read_child,
                           child_episode_dir, new_subagent_id)
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig


def git(*a, cwd):
    subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True)


def make_responder(goal_props):
    def respond(prompt):
        if "GOAL" in prompt.upper():
            print("================ PROMPT for GOAL ================")
            print(prompt[-1200:])
            print("================ END GOAL PROMPT ================")
            return json.dumps({"goal": goal_props, "rationale": "ok"})
        return f"FILE: target.txt\n```\nok```\n"
    return respond


def make_responder_file(goal_props):
    def respond(prompt):
        if "GOAL" in prompt.upper():
            return json.dumps({"goal": goal_props, "rationale": "ok"})

        def write_file(p):
            parts = p.split("```")
            fname = parts[0].replace("FILE:", "").strip()
            body = parts[1].strip() if len(parts) > 1 else ""
            print("  [respond] wrote", fname, ":", repr(body))
            return f"wrote {fname}"

        return f"FILE: target.txt\n```\nok```\n{write_file('FILE: target.txt\n```\nok```')}"
    return respond


def gate(*a, **k):
    return True


def run(goal_props):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        repo = tmp / "repo"; repo.mkdir()
        (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
        git("init", "-q", cwd=repo); git("config", "user.name", "t", cwd=repo)
        git("config", "user.email", "t@t", cwd=repo)
        (repo / "main.txt").write_text("base\n")
        git("add", "-A", cwd=repo); git("commit", "-q", "-m", "base", cwd=repo)
        wt = tmp / "worktree"; wt.mkdir()
        ep = tmp / "episodes" / "leader_test"
        cid = new_subagent_id(ep)
        print("goal_props=", goal_props)
        result, executor, epdir = run_subagent(parent_repo_root=repo.resolve(),
                     parent_episode_dir=ep, child_id=cid,
                     task_text=f"create the target file target.txt with content ok",
                     test_cmd=[sys.executable, "-m", "pytest", "-q"],
                     cfg=PlanConfig(max_steps=20), worktree=str(wt),
                     profile="attended", slots=["target"],
                     required_patch_slot="target",
                     backend=FakeBackend(make_responder(goal_props)),
                     product_review=False, gate=gate)
        print("result success:", result.success)
        print("final_props:", result.final_props)
        jpath = ep / cid / "episode.jsonl"
        print("=== JOURNAL:", jpath)
        for ln in jpath.read_text().splitlines():
            if ln.strip():
                e = json.loads(ln)
                print("  t=%s" % e.get("t"), "ok=%s" % e.get("success"),
                      "reason=%s" % json.dumps(e.get("reason"))[:150],
                      "props=%s" % json.dumps(e.get("props"))[:150],
                      "step=%s" % e.get("step"))
        print("=== worktree target.txt:", (wt / "target.txt").exists())
        print("=== work target.txt:", (ep / cid / "worktree" / "target.txt").exists())


run(["repo.clean", "tests.pass:unit"])
run(["repo.clean", "tests.pass:unit", "patch.applied:target"])
run(["patch.applied:target"])
