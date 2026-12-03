import json, subprocess, tempfile, os
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.leader import new_subagent_id, run_subagent, child_episode_dir
from ledger.journal import Journal
import ledger.skills_llm as sllm

ORIG_RUN = sllm.AuthorPatchSkill.run
def traced_run(self, ctx):
    print(">> AuthorPatch run BEGIN")
    res = ORIG_RUN(self, ctx)
    q = list(ctx.queue_dir.glob("*.patch"))
    print(">> AuthorPatch run END queued:", [p.name for p in q])
    return res
sllm.AuthorPatchSkill.run = traced_run

SLOTS = ["target"]
FULL_GOAL = ["repo.clean", "tests.pass:unit", "patch.applied:target"]

def _respond(prompt, *, build):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": FULL_GOAL, "rationale": "x"})
    if build == "nothing": return "no changes to target.txt"
    if build == "infeasible": return "INFEASIBLE"
    return 'FILE: target.txt\n```\nHello World\n```\n'

tmp = Path(tempfile.mkdtemp())
repo = tmp / "repo"; repo.mkdir()
subprocess run(["git","init","-q"],cwd=repo,check=True)
EOF
echo done