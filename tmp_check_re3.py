import json, subprocess, tempfile, os
from pathlib import Path
from ledger import executor as ex
from ledger import plan_recovery as pr
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.graph import TransitionGraph
from ledger.state import effect_key
from ledger.leader import new_subagent_id, run_subagent

GOAL = ["repo.clean", "tests.pass:unit", "patch.applied:target"]

def _respond(p):
    if "GOAL" in p.upper():
        return json.dumps({"goal": GOAL, "rationale": "write target.txt"})
    return "FILE: target.txt\n```\nHello World\n```\n"

def _git_repo(repo):
    (repo / ".gitignore").write_text("*.pyc\n")
    subprocess.run(["git","init","-q"],cwd=repo,check=True)
    subprocess.run(["git","config","user.name","test"],cwd=repo,check=True)
    subprocess.run(["git","config","user.email","test@test"],cwd=repo,check=True)
    (repo / "main.txt").write_text("base\n")
    subprocess.run(["git","add","-A"],cwd=repo,check=True)
    subprocess.run(["git","commit","-q","-m","base"],cwd=repo,check=True)

tmp = Path(tempfile.mkdtemp())
repo = tmp / "repo"; repo.mkdir(); _git_repo(repo)
ep = tmp / "episodes"; ep.mkdir(parents=True, exist_ok=True)
worktree = tmp / "worktree"; worktree.mkdir()

child_id = new_subagent_id(ep)
run_subagent(
    parent_repo_root=repo, parent_episode_dir=ep, child_id=child_id,
    task_text="create target.txt",
    cfg=PlanConfig(max_steps=10),
    worktree=str(worktree), profile="attended",
    slots=["target"], required_patch_slot="target",
    backend=FakeBackend(_respond), product_review=False,
    gate=lambda *a,**k: True)

gp = str(ep/child_id/"graph.sqlite")
g = TransitionGraph.load(gp)
print("="*60)
print("graph nodes:", len(g.nodes), "edges:", len(g.edges))
leaf_key = g.ensure_node(frozenset(["repo.clean","tests.pass:unit","patch.applied:target"]))
print("leaf (goal) key:", leaf_key)
print("leaf in graph.nodes:", leaf_key in g.nodes)
print("edges keyed by leaf:")
for (u,a),st in g.edges.items():
    if u==leaf_key:
        print("   ", a, "->", st.v_key, "p=",st.p,"n=",st.n,"layer=",st.layer)
print("edges with non-empty u:")
for (u,a),st in list(g.edges.items()):
    if u.strip():
        print("   ", repr(u[:20]), a, "->", st.v_key[:20] if st.v_key else "", "n=",st.n)
print("read_resume:", pr.read_resume(str(ep/child_id/"recovery.sqlite")))
