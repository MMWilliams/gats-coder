import json, subprocess, tempfile
from pathlib import Path
from ledger.goal_loop import GoalLoop, _end, _final_props
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                    "patch.applied:target"],
                           "rationale": "x"})
    if "POSE" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action": "RunSuite"},
                           {"action": "Commit"},
                           {"action": "ApplyPatch:target"}])
    if prompt.strip().strip("[]{} \"").lower() == "runsuite":
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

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

tmp = Path(tempfile.mkdtemp()); root = _git_repo(tmp)
memory = str(root / ".ledger" / "memory.jsonl")
cfg = PlanConfig()
goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=3,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
n1 = goal.run(warm=False, **run_kwargs)
print("n1 =", n1)

eps = root / ".ledger" / "episodes"
for ep_path in sorted(eps.rglob("episode.jsonl")):
    print("\n#####", ep_path.relative_to(eps), "#####")
    entries = current_run(Journal.read(str(ep_path)))
    for e in entries:
        t = e.get("t")
        if t in ("HEADER", "PLAN", "EXEC", "OBSERVE", "END", "ESCALATION"):
            if t == "END":
                print(f"  END success={e.get('success')} next={e.get('next')!r} final_props={sorted(e.get('final_props', []))}")
            elif t == "EXEC":
                action = e.get("action") or (e.get("tool")+"/"+e.get("tool_call_id")) or ""
                res = e.get("result") if isinstance(e.get("result"), dict) else {}
                print(f"  {t} action={action} ok={res.get('ok')} props={sorted(res.get('claimed_props', []))} exit={res.get('exit')}")
            else:
                print(f"  {t} {json.dumps({k:v for k,v in e.items() if k in ('action','chosen','obs_state','obs_props','reason','budget_exhausted','denials','author_attempts','author_attempt_limit')})[:200]}")
    epd = ep_path.parent
    wt = epd / "worktree"
    if wt.exists():
        st = subprocess.run(["git","status","--porcelain"], cwd=wt, capture_output=True, text=True)
        print("  WORKTREE:", wt.name, "branch_dirty=", bool(st.stdout.strip()), repr(st.stdout.strip())[:40])
    print("  journal entries:", len(entries))
