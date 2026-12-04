import json, subprocess, sys, tempfile
from pathlib import Path
import ledger
sys.path.insert(0, "ledger")
from ledger.goal_loop import GoalLoop, is_goal, goal_digest_at
from ledger.llm import FakeBackend
from ledger import executor as ex, journal as jl
from ledger.planner import PlanConfig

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

# capture skill calls
calls=[]
def patch(cls, name):
    orig=cls.run
    def m(ctx):
        calls.append((name, ctx.worktree, list(ex.sandbox) if False else []))
        o=orig(ctx)
        print(f" [{name}] -> ok={o.ok} props={sorted(o.claimed_props)} cmd={o.commands[0]['cmd'][:60] if o.commands else None}")
        return o
    cls.run=m

root=_git_repo(Path(tempfile.mkdtemp()))
memo=GoalLoop(["repo.clean","tests.pass:unit","patch.applied:target"],task_id="goal",root=root,cfg=PlanConfig(),max_episodes=3,memory_path=str(root/".ledger"/"memory.jsonl"))
rkw={"gate":lambda *a,**k:True,"slots":["target"],"test_cmd":TEST_CMD,"backend":FakeBackend(_respond)}

# patch skills used
patch(ex.RunSuiteSkill,'RunSuite')
if hasattr(ex,'CommitSkill'):
    patch(ex.CommitSkill,'Commit')
patch(ex.ApplyPatchSkill,'ApplyPatch')

print("=== warm=False, max_episodes=3 ===")
n=memo.run(warm=False, **rkw)
print("n =",n)
print("calls:")
for c in calls: print("  ",c)
d=memo.read_digest()
print("what_is_true:",sorted(d.what_is_true))
print("is_goal:",is_goal(["repo.clean","tests.pass:unit"],set(d.what_is_true)))
print("memory entries:")
ml=[json.loads(l) for l in open(root/'.ledger'/'memory.jsonl') if l.strip() and l.strip()!='{}']
for e in ml:
    print("  ", e.get('t'), e.get('goal'), 'after=',e.get('true_after'))
