import json, subprocess, tempfile, os, sys, traceback
from pathlib import Path
sys.path.insert(0, "C:\\Users\\reese\\gats-coder")
logger = open("C:\\Users\\reese\\gats-coder\\_dbg_gl_out.txt", "w")
try:
    from ledger.goal_loop import GoalLoop, is_goal, loop_dir
    from ledger.llm import FakeBackend
    from ledger.planner import PlanConfig
    from ledger.journal import Journal

    TEST_CMD = ["python", "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider"]
    MEMORY = "memory.jsonl"


    def log(*a):
        logger.write(" ".join(map(str, a)) + "\n")


    def _git_repository(tmp_path):
        tmp_path.mkdir(parents=True, exist_ok=True  )
        tmp_path.joinpath(".gitignore").write_text("*.pyc\n__pycache__/\n")
        subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
        subprocess.run(["git", "config", "user.name", "test"], cwd=tmp_path, check=True)
        subprocess.run(["git", "config", "user.email", "test@test"], cwd=tmp_path, check=True)
        tmp_path.joinpath("target.txt").write_text("base\n")
        subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=tmp_path, check=True)
        return tmp_path


    def _respond(prompt):
        if "GOAL" in prompt.upper():
            return json.dumps({"goal": ["repo.clean", "tests.pass:unit", "patch.applied:target"], "rationale": "write target.txt"})
        if "PROPOSE" in prompt.upper():
            return json.dumps([{"action": "RunSuite"}, {"action": "Commit"}, {"action": "ApplyPatch:target"}])
        if "RunSuite" == prompt.strip().strip("[]{} ").lower():
            return json.dumps({"ok": True})
        return "FILE: target.txt\n```\nHello World\n```\n"


    tmp = Path(tempfile.mkdtemp(prefix="gl-"))
    root = _git_repository(tmp)
    cfg = PlanConfig()
    memory = str(root / ".ledger" / MEMORY)
    goal = GoalLoop(["repo.clean", "tests.pass:unit", "patch.applied:target"],
                    task_id="goal", root=root, cfg=cfg, max_episodes=2, memory_path=memory)
    run_kwargs = {"gate": lambda *a, **k: True, "slots": ["target"],
                  "test_cmd": TEST_CMD, "backend": FakeBackend(_respond)}
    n1 = goal.run(warm=True, **run_kwargs)
    log("n1 =", n1, "goal goal=", goal.goal)
    d1 = goal.read_digest()
    log("final digest:", d1.to_dict())
    log("is_goal all:", is_goal(goal.goal, set(d1.what_is_true)))
    ep1 = loop_dir(root, n=0)
    jp = ep1 / "episode.jsonl"
    log("=== full journal (loop/episode.jsonl) ===")
    for e in Journal.read(str(jp)):
        t = e.get("t")
        payload = {k: v for k, v in e.items() if k != "h" and k != "t"}
        if t == "END":
            payload.pop("plan", None)
        log("-", t, json.dumps(payload, default=str)[:600])
except Exception:
    traceback.print_exc()
logger.close()
