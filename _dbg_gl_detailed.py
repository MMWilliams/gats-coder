import json, subprocess, tempfile
from pathlib import Path
from ledger.goal_loop import GoalLoop, is_goal, _end, _final_props
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig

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
                task_id="goal", root=root, cfg=cfg, max_episodes=2,
                memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
n1 = goal.run(warm=True, **run_kwargs)
print("n1 =", n1)
d = goal.read_digest()
print("\n=== digest ===")
print("  what_is_true:", sorted(d.what_is_true))
print("  is_goal(repo.clean, tests.pass:unit) =",
      is_goal(["repo.clean", "tests.pass:unit"], set(d.what_is_true)))

print("\n=== episode journals ===")
eps = root / ".ledger" / "episodes"
for ep_path in sorted(eps.glob("**/episode.jsonl")):
    print("###", ep_path.relative_to(eps))
    entries = [json.loads(l) for l in ep_path.read_text().splitlines()
               if l.strip()]
    for e in (e for e in entries if e.get("t") in
              ("PLAN", "EXEC", "OBSERVE", "END", "GATE")):
        t = e.get("t")
        if t in ("PLAN", "EXEC"):
            step = e.get("step", e.get("index", ""))
            act = e.get("action", e.get("chosen", ""))
            print(f"   {t} {step}: action={act}")
            if t == "EXEC":
                res = e.get("result", {})
                props = sorted(res.get("claimed_props", [])) if isinstance(res, dict) else []
                print(f"      result.props={props} ok={res.get('ok') if isinstance(res, dict) else ''}")
        elif t == "OBSERVE":
            print(f"    OBSERVE step={e.get('step')} obs_state={str(e.get('obs_state'))[:80]}")
        elif t == "END":
            print(f"    END success={e.get('success')} next={e.get('next')}")
            print(f"    final_props={sorted(e.get('final_props', []))}")
    # after END, check git status of the worktree
    wt = ep_path.parent / "worktree" if ep_path.name == "episode.jsonl" else ep_path.parent
    ep_dir = ep_path.parent
    wt_dir = ep_dir / "worktree"
    if wt_dir.exists():
        st = subprocess.run(["git", "status", "--porcelain"], cwd=wt_dir,
                            capture_output=True, text=True)
        br = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                            cwd=wt_dir, capture_output=True, text=True)
        print("   worktree branch:", br.stdout.strip(),
              "| dirty:", bool(st.stdout.strip()), st.stdout.strip()[:60])
