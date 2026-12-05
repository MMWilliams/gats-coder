"""Continuous local browser practice using the guarded reliability engine.

The worker grades only after each engine attempt. Model prompts never receive
grade feedback or the server's private expected answers.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path

from ledger.browser import LocalOllama
from .runner import MODEL, Memory, Supervisor, atomic_json, lab_browser, worker_lock
from .reliable_bench import capture_browser, engine_configuration


def run(args):
    from .reliable import run_agent
    directory = Path(args.data_dir).expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    supervisor = Supervisor(args.base_url)
    model = LocalOllama(args.model, timeout=90)
    memory = Memory(directory / "memory.sqlite3")
    status = {"status": "starting", "round": None, "step": 0, "last_action": "",
              "model": args.model, "completed": 0, "passed": 0, "last_error": None,
              "pid": os.getpid(), "mode": "guarded_worker"}
    status_path = directory / "training-status.json"
    stop_path = directory / "stop-training"
    with worker_lock(directory):
        output = directory / "runs" / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-guarded")
        output.mkdir(parents=True)
        status["output"] = str(output)
        atomic_json(status_path, status)
        atomic_json(output / "configuration.json", {"model": args.model, "rounds": args.rounds,
                    "max_steps": args.max_steps, "seconds_per_round": getattr(args, "seconds", 300),
                    "engine": engine_configuration(), "fresh_start": not getattr(args, "resume_current", False)})
        try:
            model.preflight()
            if not getattr(args, "resume_current", False) and not stop_path.exists():
                # A fresh start prevents counting a previous saved success as a
                # new result. No pre-run grading call or old task answer is used.
                current = supervisor.api("/api/state")
                supervisor.api("/api/round", {"kind": current["round"]["kind"]})
            while args.rounds == 0 or status["completed"] < args.rounds:
                if stop_path.exists():
                    break
                state = supervisor.api("/api/state")
                round_id = state["round"]["id"]
                case = output / f'round-{status["completed"] + 1:04d}'
                case.mkdir()
                status.update(status="running", round=round_id, step=0, last_action="", last_error=None)
                atomic_json(status_path, status)
                interrupted_reason = None

                def progress(event):
                    nonlocal interrupted_reason
                    event = dict(event)
                    status.update(step=event.get("step", status["step"]),
                                  last_action=event.get("action", status["last_action"]),
                                  last_error=event.get("last_error"))
                    if stop_path.exists():
                        interrupted_reason = "stop_requested"
                        status["status"] = "stopping"
                    elif supervisor.api("/api/state")["round"]["id"] != round_id:
                        interrupted_reason = "round_changed"
                        status.update(status="stopping", last_error="The current round changed during practice")
                    atomic_json(status_path, status)
                    print(json.dumps({k: status[k] for k in ("round", "step", "last_action", "last_error")}), flush=True)
                    return interrupted_reason is None

                with lab_browser(case, headless=args.headless) as browser:
                    navigation = browser.call("browser_navigate", {"url": supervisor.base + "/arena"})
                    if navigation["text"].startswith("TOOL ERROR"):
                        raise RuntimeError(navigation["text"][:600])
                    engine_error = None
                    try:
                        result = run_agent(browser, supervisor.base, model, memory, case,
                                           max_steps=args.max_steps, seconds=getattr(args, "seconds", 300),
                                           progress=progress)
                        if not isinstance(result, dict):
                            raise RuntimeError("The reliability engine returned no result object")
                    except Exception as exc:
                        engine_error = exc
                        result = {"stop_reason": "harness_or_service_error",
                                  "error": type(exc).__name__ + ": " + str(exc)}
                    finally:
                        capture_errors = capture_browser(browser, case)
                if interrupted_reason:
                    result["interrupted_reason"] = interrupted_reason
                if capture_errors:
                    result["capture_errors"] = capture_errors
                if supervisor.api("/api/state")["round"]["id"] == round_id:
                    # The engine is finished. This grade is saved, never placed
                    # in a later model request or used to retry the same case.
                    result["grade"] = supervisor.api("/api/grade")
                    atomic_json(case / "grade.json", result["grade"])
                else:
                    interrupted_reason = "round_changed"
                    result["interrupted_reason"] = interrupted_reason
                    status.update(status="stopping", last_error="The current round changed during practice")
                atomic_json(case / "result.json", result)
                status["last_stop_reason"] = result.get("stop_reason")
                if engine_error is not None:
                    raise RuntimeError("Reliability engine failed; evidence saved in " + str(case)) from engine_error
                if interrupted_reason or stop_path.exists():
                    break
                status["completed"] += 1
                status["passed"] += int(bool(result.get("grade", {}).get("passed")))
                atomic_json(status_path, status)
                if args.rounds and status["completed"] >= args.rounds:
                    break
                supervisor.api("/api/round", {})
            status["status"] = "stopped" if stop_path.exists() or status["status"] == "stopping" else "completed"
        except BaseException as exc:
            status.update(status="error", last_error=type(exc).__name__ + ": " + str(exc))
            raise
        finally:
            atomic_json(status_path, status)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8877")
    parser.add_argument("--data-dir", default=str(Path.home() / ".ledger/browser-lab"))
    parser.add_argument("--rounds", type=int, default=0, help="0 runs continuously until stopped")
    parser.add_argument("--max-steps", type=int, default=80)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--resume-current", action="store_true", help="Use existing current task instead of starting a fresh one")
    args = parser.parse_args()
    if args.rounds < 0 or args.max_steps < 1 or args.seconds < 1:
        parser.error("Use nonnegative rounds and positive steps/seconds")
    run(args)


if __name__ == "__main__":
    main()
