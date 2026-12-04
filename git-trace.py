import json, subprocess, sys, tempfile
from pathlib import Path
import ledger
sys.path.insert(0, "ledger")
from ledger.goal_loop import GoalLoop, is_goal, goal_digest_at
from ledger.llm import FakeBackend
from ledger import llm
from ledger.planner import PlanConfig
from ledger.memory import MemoryLog
from ledger import executor as ex

TEST_CMD = ["python","-m","pytest","-q","--no-header","-p","no:cacheprovider"]

def _git_repo(tmp_path):
    repo = tmp_path/"repo"; repo.mkdir(parents=True, exist_ok=True)
    (repo/".gitignore").write_text("*.pyc\n__pycache__/\n")
    subprocess.run(["git","init","-q"],cwd=repo,check=True)
    subprocess.run(["git","config","user.name","test"],cwd=repo,check=True)
    subprocess.run(["git","config","user.email","test@test"],cwd=repo,check=True)
    (repo/"target.txt").write_text("base\n")
    subprocess.run(["git","add","-A"],cwd=repo,check=True)
    subprocess.run(["git","commit","-q","-m","base"],cwd=repo,check=True)
    return repo

def _respond(prompt):
    if "GOAL" in prompt.upper():
        return json.dumps({"goal":["repo.clean","tests.pass:unit","patch.applied:target"],"rationale":"x"})
    if "PROPOSE ACTIONS" in prompt.upper() or "PROPOSE" in prompt.upper():
        return json.dumps([{"action":"RunSuite"},{"action":"Commit"},{"action":"ApplyPatch:target"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok":True})
    return "FILE: target.txt\n``\nHello World\n``\n"

# Trace RunSuite skill
_orig_run = ex.RunSuiteSkill.run
def traced_run(self, ctx):
    print(f"  [RunSuite] worktree={ctx.worktree} exists={Path(ctx.worktree).exists()} files={[p.name for p in (Path(ctx.worktree)).iterdir()][:8]}, cmd={self.cmd}")
    r = _orig_run(self, ctx)
    print(f"  [RunSuite RESULT] ok={r.ok} props={sorted(r.claimed_props)} returncode={r.commands[0]['exit'] if r.commands else None}")
    return r
ex.RunSuiteSkill.run = traced_run

# Trace ApplyPatch
_orig_ap = ex.ApplyPatchSkill.run
def traced_ap(self, ctx):
    print(f"  [ApplyPatch] slot={self.slot} queue={[p.name for p in Path(ctx.queue_dir).glob('*.patch')]}")
    r = _orig_ap(self, ctx)
    print(f"  [ApplyPatch RESULT] ok={r.ok} props={sorted(r.claimed_props)}")
    return r
ex.ApplyPatchSkill.run = traced_ap

# Trace Commit
_orig_cm = ex.CommitSkill.run
def traced_cm(self, ctx):
    print(f"  [Commit] ctx={type(ctx).__name__}")
    r = _orig_cm(self, ctx)
    print(f"  [Commit RESULT] ok={r.ok} props={sorted(r.claimed_props)}")
    return r
ex.CommitSkill.run = traced_cm

tmp = Path(tempfile.mkdtemp())
# warm T1
root = _git_repo(tmp/"r")
memo = GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],
                task_id="goal", root=root, cfg=PlanConfig(), max_episodes=3,
                memory_path=str(root/".ledger"/"memory.jsonl"))
rkw = {"gate":lambda *a,**k:True, "slots":["target"], "test_cmd":TEST_CMD,
       "backend":FakeBackend(_respond)}
print("==== warm run1 ====")
n1 = memo.run(warm=True, **rkw); print("n1 =",n1)
print("episode dirs:")
for lp in sorted((root/".ledger"/"episodes").glob("loop*")):
    print("  dir", lp.name)
# warm T2
print("==== warm run2 ====")
n2 = memo.run(warm=True, **rkw); print("n2 =",n2)
d = memo.read_digest()
print("what_is_true:", sorted(d.what_is_true))
