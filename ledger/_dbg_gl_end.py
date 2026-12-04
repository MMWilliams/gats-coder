import json, subprocess, tempfile, os, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop, is_goal, loop_dir, _end, _final_props, _success as gl_success
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal, current_run

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]


def _git_repo(tmp_path):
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
        return json.dumps({"goal": ["repo.clean", "repo.clean", "tests.pass:unit", "patch.applied:target"], "rationale": "x"})
    if "POSE" in up:
        return json.dumps([{"action": "RunSuite", "gap": {"tests.pass:unit": "no tests"}, "met": {"repo.clean": "clean"}},
                            {"action": "Commit"}, {"action": "ApplyPatch:target"}])
    def norm(p):
        return p.strip().strip("[]{} ").lower()
    if norm(p) == "runsuite":
        return json.dumps({"ok": True})
    if norm(p) == "applypatch:target":
        return "FILE: target.txt\n```\nHello World\n```\n"
    return "FILE: target.txt\n```\nHello World\n```\n"


def _respond_noopsuite(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "repo.clean", "tests.pass:unit", "patch.applied:target"], "rationale": "x"})
    if "POSE" in up:
        return json.dumps([{"action": "RunSuite", "gap": {"tests.pass:unit": "no tests"}, "met": {"repo.clean": "clean"}},
                            {"action": "Commit"}, {"action": "ApplyPatch:target"}])
    def norm(p):
        return p.strip().strip("[]{} ").lower()
    if p.strip().strip("[]{} ").lower() == "runsuite":
        return '{"ok": true}'
    if norm(p) == "applypatch:target":
        return 'FILE: target.txt\n```\nHello World\n```\n'
    return 'FILE: target.txt\n```\nHello World\n```\n'


def _respond_runsuite_only(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["repo.clean", "repo.clean", "patch.applied:target"], "rationale": "x"})
    if "POSE" in up:
        return json.dumps([{"action": "RunSuite", "gap": {}, "met": {"repo.clean": "clean", "tests.pass:unit": "ok"}}])
    return "FILE: target.txt\n```\nHello World\n```\n"


tmp = Path(tempfile.mkdtemp(prefix="gl-"))
root = _git_repo(tmp)
cfg = PlanConfig(max_steps=20)
memory = str(root / ".ledger" / "memory.jsonl")

# Try runscope only backend
goal = GoalLoop(["repo.clean", "repo.clean", "patch.applied:target"],
                task_id="goal", root=root, cfg=cfg, max_episodes=1, memory_path=memory)
run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"], "task_text": "x",
              "test_cmd": TEST_CMD, "backend": FakeBackend(_respond_runsuite_only)}
try:
    n1 = goal.run(warm=True, **run_kwargs)
    print("RUNSUITE-ONLY n1 =", n1)
    d = goal.read_digest()
    print("what_is_true =", sorted(d.what_is_true))
    print("is_goal repo.clean,patch:", is_goal(["repo.clean", "patch.applied:target"], set(d.what_is_true)))
except Exception as ex:
    import traceback; traceback.print_exc()

ep1 = loop_dir(root, n=0)
jp = ep1 / "episode.jsonl"
print("\n=== journal ===")
if jp.exists():
    end = _end(str(jp))
    print("END:", json.dumps(end, default=str))
    print("final_props:", _final_props(str(jp)))
    print("success(fn):", gl_success(str(jp)))
    for e in Journal.read(str(jp)):
        te = e.get("t")
        if te in ("PROPOSE", "END", "ESCALATION", "GATE", "PLAN"):
            print(" -", te, json.dumps({k: v for k, v in e.items() if k in ("gap","met","success","next","final_props","reason","actions")}, default=str)[:400])
else:
    print("journal missing")
    for f in (ep1).glob("*"):
        print("  file:", f.name)
