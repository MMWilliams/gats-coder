import glob, json, os, subprocess, sys, tempfile
from pathlib import Path

def _git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(exist_ok=True)
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
    return repo

def run_case(warm=False, goal=["repo.clean","tests.pass:unit"], max_ep=3):
    tmp = Path(tempfile.mkdtemp())
    root = _git_repo(tmp)
    mem = str(root / ".ledger" / "memory.jsonl")
    import sys
    sys.path.insert(0, ".")
    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig
    from ledger.goal_loop import GoalLoop, is_goal

    def _respond(prompt):
        up = prompt.upper()
        if "GOAL" in up:
            return json.dumps({"goal": goal, "rationale": "write target.txt and commit it"})
        if "PROPOSE" in up or "PROPOSE ACTIONS" in up:
            return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
        if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
            return json.dumps({"ok": True})
        return "FILE: target.txt\n```\nHello World\n```\n"

    cfg = PlanConfig()
    goal_loop = GoalLoop(goal, task_id="goal", root=root, cfg=cfg,
                         max_episodes=max_ep, memory_path=mem)
    rk = {"gate": lambda *a,**k: True, "slots":["target"],
          "test_cmd":["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"],
          "backend": FakeBackend(_respond)}
    n = goal_loop.run(warm=warm, **rk)
    dg = goal_loop.read_digest()
    print("==== WARM=",warm," n=",n," goal=",goal)
    print("  what_is_true:", sorted(dg.what_is_true))
    print("  success:", dg.success)
    print("  is_goal(all goal):", is_goal(goal, set(dg.what_is_true)))
    print("  next:", dg.next)
    print("  what_changed:", dg.what_changed)
    # dump episodes/loop journal end
    ep = root/".ledger/episodes/loop"
    for jf in sorted(glob.glob(str(ep/"episode*.jsonl"))):
        print("  JOURNAL:", Path(jf).name+" tail:")
        lines = [l for l in open(jf,encoding="utf-8").read().splitlines() if l.strip()]
        for l in lines[-3:]:
            try:
                e=json.loads(l); 
                keys=list(e.keys())
            except: e=l
            # trim plan/table for readability
            if "final_props" in e if hasattr(e,"__getitem__") else False:
                print("    ", {k:(e[k] if len(json.dumps(e[k]))<200 else json.dumps(e[k])[:200]) for k in list(e.keys()) if k in("t","final_props","success","next")})
    # dump goal_loop internals
    print("  goal goal_contract:", goal_loop.goal_contract, " goal:", goal_loop.goal, " max_ep:", goal_loop.max_episodes)
    return dg

run_case(warm=False, max_ep=3)
print("----- warm True -----")
run_case(warm=True, goal=["repo.clean","tests.pass:unit","patch.applied:target"], max_ep=2)
