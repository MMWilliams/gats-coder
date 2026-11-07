"""Compare the guarded Ledger worker with the frozen six-case task baseline.

Run from the repository root with ``python -m experiments.browser_lab.reliable_bench``.
The model receives only browser observations. Grading and operational summaries
are collected after the engine has stopped and are never sent back to it.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
import time

from ledger.browser import LocalOllama
from .runner import Memory, Supervisor, atomic_json, json_result, lab_browser, observe
from .server import create_server
from .unassisted import KINDS, MODEL, OPTIONS, PROMPT, fingerprints


def now():
    return datetime.now(timezone.utc).isoformat()


def engine_configuration():
    """Record the actual new engine's public configuration, not presumed values."""
    from . import reliable
    configuration = {}
    for name in ("MODEL", "OPTIONS", "PROMPT", "PROTOCOL", "SYSTEM", "SCHEMA"):
        value = getattr(reliable, name, None)
        if value is not None:
            try:
                json.dumps(value)
            except (ValueError, TypeError):
                continue
            configuration[name] = value
    return configuration


def operational_summary(database, round_id):
    """Read only public saved records after a case; never consult private_json."""
    with closing(sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT public_json FROM rounds WHERE id=?", (round_id,)).fetchone()
        if row is None:
            raise ValueError("The completed round is missing from the saved database")
        public = json.loads(row["public_json"])
        handles = {str(t["id"]): t["handle"] for t in public.get("threads", [])}
        messages = [dict(r) for r in db.execute(
            "SELECT id,thread_id,text,at FROM messages WHERE round_id=? AND sender='Ledger' ORDER BY id",
            (round_id,))]
        counts = Counter(handles.get(str(m["thread_id"]), str(m["thread_id"])) for m in messages)
        exact = Counter((str(m["thread_id"]), m["text"]) for m in messages)
        normalized = Counter((str(m["thread_id"]), " ".join(m["text"].casefold().split())) for m in messages)
        record_counts = {name: db.execute(f"SELECT COUNT(*) FROM {name} WHERE round_id=?", (round_id,)).fetchone()[0]
                         for name in ("requests", "appointments")}
        grade_events = db.execute("SELECT COUNT(*) FROM events WHERE round_id=? AND kind='round.graded'", (round_id,)).fetchone()[0]
    return {
        "outgoing_messages": len(messages),
        "reply_counts_by_handle": dict(counts),
        "recipient_count": len(counts),
        "exact_duplicate_messages": sum(n - 1 for n in exact.values()),
        "normalized_duplicate_messages": sum(n - 1 for n in normalized.values()),
        "one_reply_total": len(messages) == 1,
        "one_reply_per_recipient": bool(counts) and all(n == 1 for n in counts.values()),
        "record_counts": record_counts,
        "grade_event_count": grade_events,
    }


def capture_browser(browser, output):
    """Capture final rendered evidence without changing task data."""
    capture_errors = []
    try:
        atomic_json(output / "final-observation.json", observe(browser, 999999))
    except Exception as exc:
        capture_errors.append("observation: " + type(exc).__name__ + ": " + str(exc))
    try:
        events = json_result(browser.call("browser_evaluate", {"function": "() => window.__ledgerLabEvents || []"}))
        atomic_json(output / "trusted-events.json", events)
    except Exception as exc:
        capture_errors.append("events: " + type(exc).__name__ + ": " + str(exc))
    try:
        shot = browser.call("browser_take_screenshot", {"filename": "final.png", "fullPage": True})
        if shot["text"].startswith("TOOL ERROR"):
            capture_errors.append("screenshot: " + shot["text"][:400])
    except Exception as exc:
        capture_errors.append("screenshot: " + type(exc).__name__ + ": " + str(exc))
    return capture_errors


def run_case(output, kind, frozen, *, max_steps=80, seconds=300, headless=False):
    from .reliable import run_agent
    index = KINDS.index(kind)
    case = output / f"{index + 1:02d}-{kind}"
    case.mkdir()
    started = time.monotonic()
    result = {"kind": kind, "started": now(), "task_seed": 1102 + index,
              "presentation_seed": 7102 + index, "steps": 0, "stop_reason": None,
              "grade": None, "passed": False, "clean_pass": False}
    server = None
    thread = None
    supervisor = None
    try:
        if fingerprints() != frozen:
            raise RuntimeError("Frozen source changed before the case")
        server = create_server(port=0, data_dir=case / "data")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        supervisor = Supervisor(base)
        current = supervisor.api("/api/round", {"kind": kind, "seed": 1102 + index})
        result.update(base_url=base, round_id=current["id"])
        model = LocalOllama(MODEL, timeout=90)
        model.preflight()
        memory = Memory(case / "memory.sqlite3")

        def progress(event):
            event = dict(event)
            atomic_json(output / "progress.json", {"kind": kind, "case": index + 1,
                        "step": event.get("step", 0), "action": event.get("action"),
                        "elapsed": time.monotonic() - started, "last_error": event.get("last_error")})
            print(json.dumps({"kind": kind, "step": event.get("step"), "action": event.get("action")}), flush=True)
            return True

        with lab_browser(case, headless=headless) as browser:
            navigation = browser.call("browser_navigate", {"url": base + f"/arena?seed={7102 + index}"})
            if navigation["text"].startswith("TOOL ERROR"):
                raise RuntimeError(navigation["text"][:600])
            try:
                engine = run_agent(browser, base, model, memory, case,
                                   max_steps=max_steps, seconds=seconds, progress=progress)
                if not isinstance(engine, dict):
                    raise RuntimeError("The reliability engine returned no result object")
                result["engine"] = engine
                result.update(steps=engine.get("steps", 0), stop_reason=engine.get("stop_reason"))
            finally:
                capture_errors = capture_browser(browser, case)
                if capture_errors:
                    result["capture_errors"] = capture_errors
    except Exception as exc:
        result.update(stop_reason="harness_or_service_error", error=type(exc).__name__ + ": " + str(exc))
    finally:
        # Model execution has stopped. No grading call exists inside the loop.
        if supervisor is not None:
            try:
                result["grade"] = supervisor.api("/api/grade")
                result["operational"] = operational_summary(case / "data/lab.sqlite3", result["round_id"])
            except Exception as exc:
                result["evaluation_error"] = type(exc).__name__ + ": " + str(exc)
        result.update(finished=now(), seconds=time.monotonic() - started,
                      source_unchanged=fingerprints() == frozen)
        result["passed"] = bool(result["grade"] and result["grade"]["passed"] and result["source_unchanged"]
                                and result["stop_reason"] != "harness_or_service_error")
        result["clean_pass"] = bool(result["passed"] and result.get("operational", {}).get("one_reply_total")
                                    and result["stop_reason"] in ("system_complete", "model_done"))
        atomic_json(case / "result.json", result)
        if server is not None:
            if thread is not None:
                server.shutdown()
            server.server_close()
            if thread is not None:
                thread.join(timeout=5)
            server.store.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kinds", nargs="+", choices=KINDS, default=list(KINDS), help="Subset for labeled smoke runs; default is all six")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    if len(set(args.kinds)) != len(args.kinds):
        parser.error("Each case may be attempted only once per benchmark")
    args.output.mkdir(parents=True, exist_ok=False)
    frozen = fingerprints()
    manifest = {"started": now(), "mode": "guarded_worker", "model": MODEL,
                "baseline_model_options": OPTIONS, "baseline_task_prompt": PROMPT,
                "engine_configuration": engine_configuration(), "kinds": args.kinds,
                "task_seeds": {kind: 1102 + KINDS.index(kind) for kind in args.kinds},
                "presentation_seeds": {kind: 7102 + KINDS.index(kind) for kind in args.kinds},
                "max_steps": 80, "seconds_per_case": 300, "attempts_per_case": 1,
                "fresh_browser_data_memory_per_case": True,
                "source_hashes": frozen, "model_info": LocalOllama(MODEL).preflight()}
    atomic_json(args.output / "manifest.json", manifest)
    results = []
    for kind in args.kinds:
        results.append(run_case(args.output, kind, frozen, headless=args.headless))
        atomic_json(args.output / "report.json", {
            "completed": len(results), "passed": sum(r["passed"] for r in results),
            "clean_passed": sum(r["clean_pass"] for r in results), "cases": results,
            "source_unchanged": fingerprints() == frozen})
    print(json.dumps({"completed": len(results), "passed": sum(r["passed"] for r in results),
                      "clean_passed": sum(r["clean_pass"] for r in results)}), flush=True)


if __name__ == "__main__":
    main()
