import subprocess, tempfile, os, json, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from ledger.goal_loop import GoalLoop, is_goal
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.journal import Journal
from ledger import executor as ex

TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
MEMORY = "memory.jsonl"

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
        return json.dumps({"goal": ["repo.clean","tests.pass:unit","patch.applied:target"],
                           "rationale": "x"})
    if "PROPOSE ACTIONS" in up or "PROPOSE" in up:
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: target.txt\n```\nHello World\n```\n"

cfg = PlanConfig(budget=10, max_steps=20)
tmp = Path(tempfile.mkdtemp(prefix="gl-"))
root = _git_repo(tmp)

kw = {"gate": lambda *a, **k: True, "slots": ["target"],
      "test_cmd": TEST_CMD, "backend": FakeBackend(_respond, id="fake")}

g = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],
    task_id="goal", root=root, cfg=cfg, max_episodes=1,
    memory_path=str(root / ".ledger" / MEMORY))

print("=== warm start graph files BEFORE run ===")
wd = root / ".ledger" / "episodes"
for x in sorted(d for d in w.iterdir() if d.is_dir()):
    print("  dir:", x.name, "has graph:", (x/"graph.sqlite").exists())

print("=== warm start copies into loop dir (n=0) ===")
from ledger.goal_loop import _warm_start, loop_dir
rd = loop_dir(root, n=0)
seed = _warm_start(root, rd)
print("seed graph path:", seed, "exists:", Path(seed).exists() if seed else "None")

print("=== RUN w/ task_text ===")
g2 = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],
    task_id="goal", root=root, cfg=cfg, max_episodes=1,
    memory_path=str(root / ".ledger" / MEMORY))
n = g2.run(warm=True, task_text="write target.txt and commit it", **kw)
print("n =", n)
print("digest after:", g2.read_digest())
print("is_goal(final):", is_goal(g2.goal, set(g2.read_digest().what_is_true)))

print("\n=== iterate episodes, dump END ===")
for ep in sorted(wd.rglob("episode.jsonl")):
    print("="*40, "episode:", ep.relative_to(root))
    j = Journal.read(str(ep))
    prev = None
    for e in j:
        t = e.get("t")
        if t in ("PLAN","OBSERVE","END","ESCALLATION"):
            print("STEP", t, {k:v for k,v in e.items()
                  if k not in ("table","plan","sensor_set_hash")})
            prev = t
print("digest final:", g2.read_digest())

print("\n=== RUN without task_text (test path) ===")
root2 = _git_repo(Path(tempfile.mkdtemp(prefix="gl2-")))
g3 =GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],
    task_id="goal", root=root2, cfg=cfg, max_episodes=1,
    memory_path=str(root2 / ".ledger" / MEMORY))
n3 = g3.run(warm=True, **kw)
print("n3 =", n3)
print("digest:", g3.read_digest())
