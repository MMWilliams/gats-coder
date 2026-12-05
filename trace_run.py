import glob, json, subprocess, tempfile
from pathlib import Path


def _git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(exist_ok=True)
    (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
    (repo / "target.txt").write_text("base\n")
    for c in (["add", "-A"], ["commit", "-q", "-m", "base"]):
        subprocess.run(["git", *c], cwd=repo, check=True)
    return repo


def _respond(prompt, goal):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": goal, "rationale": "x"})
    if "PROPOSE" in up:
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"


def run_case(warm, goal, max_ep):
    tmp = Path(tempfile.mkdtemp())
    root = _git_repo(tmp)

    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig
    from ledger.goal_loop import GoalLoop, is_goal

    cfg = PlanConfig()
    gl = GoalLoop(goal, task_id="goal", root=root, cfg=cfg,
                  max_episodes=max_ep, memory_path=str(root / ".ledger" / "memory.jsonl"))
    rk = {"gate": lambda *a, **k: True, "slots": ["target"],
          "test_cmd": ["python", "-m", "pytest", "-q", "--no-header",
                       "-p", "no:cacheprovider"],
          "backend": FakeBackend(lambda p: _respond(p, goal))}
    n = gl.run(warm=warm, **rk)
    dg = gl.read_digest()
    out = {
        "warm": warm, "goal": goal, "n": n,
        "goal_obj_goal_contract": gl.goal_contract,
        "goal_obj": gl.goal,
        "is_goal_all": is_goal(goal, set(dg.what_is_true)),
        "is_goal_2": is_goal(["repo.clean", "tests.pass:unit"], set(dg.what_is_true)),
        "what_is_true": sorted(dg.what_is_true),
        "success": dg.success, "next": dg.next,
    }
    # dump journal ENDs for each episode dir
    for jf in glob.glob(str(root / ".ledger/episodes/episode*.jsonl")) + \
        glob.glob(str(root / ".ledger/episodes/*/episode*.jsonl")):
        jf = Path(jf)
        if not jf.exists():
            continue
        entries = []
        for l in open(jf, encoding="utf-8").read().splitlines():
            if l.strip():
                entries.append(json.loads(l))
        ends = [e for e in entries if e.get("t") == "END"]
        rel = jf.relative_to(root).as_posix()
        out["journal_" + rel] = []
        for e in entries:
            if e.get("t") in ("HEADER", "PLAN", "END", "EXEC"):
                d = {k: (e[k] if isinstance(e[k], (list, dict, bool, str))
                         else str(e[k])) for k in e}
                out["journal_" + rel].append(d)
    print(json.dumps(out, indent=2, default=str))
    return gl, tmp


for warm, goal, ep in [(False, ["repo.clean", "tests.pass:unit"], 3),
                       (True, ["repo.clean", "tests.pass:unit",
                               "patch.applied:target"], 2)]:
    print("### run warm =", warm, "goal =", goal)
    run_case(warm, goal, ep)
