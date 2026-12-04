import json, subprocess, tempfile, sys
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
jpath = out[2]
entries = current_run(Journal.read(str(jpath)))
lines = []
lines.append('TOTAL ' + str(len(entries)))
seen = []
for e in entries:
    if isinstance(e, dict):
        if e.get("t") in ("BEGIN", "PLAN", "EXEC", "OBSERVE", "END"):
            seen.append(e.get("t"))
            lines.append(e.get("t"))
            if e.get("t") == "END":
                lines.append("FINAL_PROPS=" + str(e.get("final_props")))
                lines.append("SUCCESS=" + str(e.get("success")))
                lines.append("NEXT=" + str(e.get("next")))
                lines.append("BUDGET=" + str({k: e[k] for k in e if k.startswith("budget")}))
        seen.append(("END" == e.get("t"), list(e.keys())))

with open("trace2_out.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
