import json, subprocess, tempfile
from pathlib import Path
from ledger.llm import FakeBackend
from ledger.planner import PlanConfig
from ledger.executor import run_repo_episode
from ledger.journal import Journal, current_run


def _git_repo(p):
    p.mkdir(exist_ok=True)
    (p / ".gitignore").write_text("x")
    for c in (["init", "-q"], ["config", "user.name", "test"],
              ["config", "user.email", "t@t"], ["add", "-A"],
              ["commit", "-q", "-m", "base"]):
        subprocess.run(["git", *c], cwd=p, check=True)
    (p / "target.txt").write_text("base")
    return p


def _respond(prompt):
    up = prompt.upper()
    if "GOAL" in up:
        return json.dumps({"goal": ["a"], "rationale": "x"})
    if "PROPOSE" in up:
        return json.dumps([{"action": "Commit"}, {"action": "RunSuite"}])
    if "RunSuite" == prompt.strip().strip("[]{} \"").lower():
        return json.dumps({"ok": True})
    return "FILE: x\n```\nx\n```\n"


tmp = Path(tempfile.mkdtemp()); root = _git_repo(tmp); cfg = PlanConfig()
out = run_repo_episode(root, root / ".ledger/episodes/loop", ["a"], [],
                       cfg=cfg, gate=lambda *a, **k: True,
                       backend=FakeBackend(_respond), slots=["target"])
print("OUT", out)
jpath = out[2]
print("JPATH", jpath, Path(jpath).exists())
entries = current_run(Journal.read(str(jpath)))
print("TOTAL", len(entries))
for e in entries:
    if isinstance(e, dict):
        if e.get("t") == "END":
            print('END ->', json.dumps(e, indent=2)[:800])
        else:
            print(e.get("t"))
    else:
        print("NONDICT", e)
