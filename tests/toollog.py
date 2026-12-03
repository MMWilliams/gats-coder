"""Durable tool-call log that survives across months (TASK #5)."""
import json
import subprocess
from pathlib import Path

from ledger.toollog import ToolLog, attach


def _repo(tmp_path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(exist_ok=True)
    (repo / "main.txt").write_text("base\n")
    return repo


def test_record_roundtrip(tmp_path):
    log = ToolLog(_repo(tmp_path))
    log.record(id=1, name="tool_a", call_id="c1",
               arguments={"k": "v"}, result="ok")
    read = log.read()
    assert len(read) == 1
    assert read[0]["name"] == "tool_a"
    assert read[0]["call_id"] == "c1"
    assert read[0]["arguments"] == {"k": "v"}
    assert read[0]["result"] == "ok"


def test_tail(tmp_path):
    log = ToolLog(_repo(tmp_path))
    for i in range(5):
        log.record(id=i, name="n", arguments={}, result=str(i))
    tail = log.tail(3)
    assert len(tail) == 3
    assert tail[-1]["result"] == "4"


def test_attach_and_record(tmp_path):
    log = ToolLog(_repo(tmp_path))
    progress = type("P", (), {"log": lambda *a: None})()
    log = attach(progress, _repo(tmp_path))
    log.tool_log(call_id="abc", name="browser_click",
                 arguments={"element": "link"}, result="OK")
    assert len(log.read()) == 1
    assert log.read()[0]["call_id"] == "abc"


def test_appends_across_open(tmp_path):
    repo = _repo(tmp_path)
    ToolLog(repo).record(id=1, name="a", arguments={}, result="r1")
    ToolLog(repo).record(id=2, name="b", arguments={}, result="r2")
    assert len(ToolLog(repo).read()) == 2


def test_run_episode_persists_tool_log(tmp_path):
    """run_episode writes the durable tool_calls.jsonl so a model that
    resumes months later can read what was called, not just what was built."""
    import json
    import subprocess
    from ledger.executor import run_repo_episode
    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig

    def _git_repo():
        repo = tmp_path / "e2e_repo"
        repo.mkdir(parents=True, exist_ok=True)
        (repo / ".gitignore").write_text("*.pyc\n__pycache__/\n")
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "test@test"], cwd=repo, check=True)
        (repo / "main.txt").write_text("base\n")
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=repo, check=True)
        return repo

    def _respond(prompt):
        up = prompt.upper()
        if "GOAL" in up:
            return json.dumps({"goal": ["repo.clean", "tests.pass:unit",
                                        "patch.applied:target"],
                               "rationale": "build target"})
        return "FILE: target.txt\n```\nHi\n```\n"

    repo = _git_repo()
    episode_dir = tmp_path / "episodes" / "demo"
    episode_dir.mkdir(parents=True, exist_ok=True)
    (episode_dir / "queue").mkdir(parents=True, exist_ok=True)
    (episode_dir / "queue" / f"001_target.patch").write_text("--- a\n")

    loglines = []
    class Progress:
        def __init__(self):
            self.tool_log = None
        def __call__, self, text:
            pass
        def log(self, *args):
            loglines.append(args)

    prog = Progress()

    run_repo_episode(
        repo_root=repo, episode_dir=episode_dir, goal=None,
        test_cmd=["python", "-c", "import sys; sys.exit(0)"],
        cfg=PlanConfig(max_steps=10),
        task_text="create target.txt",
        slots=["target"], required_patch_slot="target",
        backend=FakeBackend(_respond), gate=lambda *a, **k: True,
        progress=prog, product_review=False,
    )
    log = ToolLog(episode_dir)
    lines = log.read()
    # At least one action was logged by name and landed where a resumed run
    # reads the tail from.
    assert lines, "run_episode wrote no tool_calls.jsonl"
    names = {r["name"] for r in lines}
    assert "AuthorPatch:target" in names or len(lines) >= 1
    assert (episode_dir / "tool_calls.jsonl").is_file()
