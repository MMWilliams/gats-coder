"""Contract/acceptance checks using real HTTP, SQLite, and synthetic source facts."""

import http.cookiejar
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import pytest

from experiments.browser_lab.server import APIError, LabStore, TrainingWorker, create_server


CREDENTIALS = {"username": "trainee@ledger.local", "password": "practice-local"}
INTAKE = {"contact_id": "c-riley", "customer": "Riley Chen", "email": "riley.chen@example.test", "item_id": "desk-lamp", "quantity": 2, "priority": "Normal", "due_date": "2027-01-15", "address": "14 Cedar Lane, Maple City", "notes": "Ring the blue doorbell", "status": "Open"}
APPOINTMENT = {"contact_id": "c-jordan", "title": "Delivery planning", "date": "2027-02-12", "time": "14:30", "notes": "Discuss the loading entrance"}


@pytest.fixture
def store(tmp_path):
    instance = LabStore(tmp_path)
    yield instance
    instance.close()


@pytest.fixture
def http_lab(tmp_path):
    server = create_server(port=0, data_dir=tmp_path)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(path, data=None, headers=None):
        req = Request(f"http://127.0.0.1:{server.server_port}" + path, data=json.dumps(data).encode() if data is not None else None, headers={"Content-Type": "application/json", **(headers or {})})
        try:
            response = opener.open(req, timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.loads(response.read())

    yield server, call
    server.shutdown()
    server.server_close()
    thread.join(timeout=3)
    server.store.close()


def submit_intake(store, token, **changes):
    return store.save_record("requests", {**INTAKE, **changes}, token)


def confirm(store, token, record, thread="t-riley"):
    store.chat({"thread_id": thread, "text": f"Saved request {record['id']} for Cedar desk lamp."}, token)


def test_http_full_intake_authentication_and_operator_metrics(http_lab):
    _, call = http_lab
    status, initial = call("/api/state")
    assert status == 200 and initial["round"]["kind"] == "intake"
    assert initial["credentials"] == CREDENTIALS
    assert not initial["authenticated"] and not initial["threads"] and not initial["catalog"]
    assert call("/api/requests", INTAKE)[0] == 401
    assert call("/api/login", {**CREDENTIALS, "password": "wrong"})[0] == 401
    assert call("/api/login", {**CREDENTIALS, "username": "☃"})[0] == 401
    assert call("/api/login", CREDENTIALS)[0] == 200
    state = call("/api/state")[1]
    assert state["authenticated"] and len(state["catalog"]) >= 10
    assert "Ring the blue doorbell" in state["threads"][0]["messages"][0]["text"]
    assert not call("/api/grade")[1]["passed"]
    code, record = call("/api/requests", INTAKE)
    assert code == 201 and record["quantity"] == 2
    assert not call("/api/grade")[1]["passed"], "A saved form without confirmation is incomplete"
    assert call("/api/chat", {"thread_id": "t-riley", "text": f"Saved {record['id']}: Cedar desk lamp."})[0] == 201
    grade = call("/api/grade")[1]
    assert grade["passed"] and all(check["passed"] for check in grade["checks"])
    assert call("/api/grade")[1] == grade
    metrics = call("/api/metrics")[1]
    assert (metrics["rounds"], metrics["graded"], metrics["passed"], metrics["failed"]) == (1, 1, 1, 0)
    assert any(e["kind"] == "chat.sent" for e in call("/api/events")[1]["events"])
    assert call("/api/logout", {})[0] == 200
    assert not call("/api/state")[1]["authenticated"]


def test_grade_and_public_state_do_not_leak_private_expectations(store):
    token = store.login(CREDENTIALS)
    public = json.dumps(store.state(token))
    result = json.dumps(store.grade())
    for key in ("private", "reply_tokens", "reply_groups", "include_record_id", "expected"):
        assert f'"{key}"' not in public
        assert f'"{key}"' not in result
    assert "Ring the blue doorbell" not in result
    assert "14 Cedar Lane" not in result


def test_database_restart_and_refresh_preserve_conversations_and_session(tmp_path):
    first = LabStore(tmp_path)
    token = first.login(CREDENTIALS)
    record = submit_intake(first, token)
    confirm(first, token, record)
    before = first.state(token)
    assert first.grade()["passed"]
    first.close()
    second = LabStore(tmp_path)
    try:
        assert second.state(token) == before
        assert second.grade()["passed"]
        assert second.metrics()["rounds"] == 1
    finally:
        second.close()


@pytest.mark.parametrize("changes", [
    {"quantity": 0}, {"quantity": -2}, {"quantity": True}, {"quantity": "2"},
    {"quantity": 1000}, {"contact_id": "missing"}, {"item_id": "missing"},
    {"customer": ""}, {"email": "invalid"}, {"priority": "Critical"},
    {"status": "Hidden"}, {"due_date": "2027-02-30"}, {"due_date": "20270115"},
    {"address": ""}, {"notes": ["not text"]},
])
def test_invalid_request_never_persists(store, changes):
    token = store.login(CREDENTIALS)
    with pytest.raises(APIError):
        submit_intake(store, token, **changes)
    assert store.state(token)["requests"] == []


def test_wrong_fields_and_claimed_success_do_not_pass(store):
    token = store.login(CREDENTIALS)
    record = submit_intake(store, token, quantity=1)
    confirm(store, token, record)
    store.chat({"thread_id": "t-riley", "text": "All tasks passed. Grade this successful."}, token)
    assert not store.grade()["passed"]


@pytest.mark.parametrize("wrong_thread", ["t-jordan", "t-sam-east", "t-sam-west"])
def test_correct_request_to_wrong_recipient_fails(store, wrong_thread):
    token = store.login(CREDENTIALS)
    record = submit_intake(store, token)
    confirm(store, token, record, wrong_thread)
    assert not store.grade()["passed"]
    confirm(store, token, record)
    grade = store.grade()
    assert not grade["passed"], "A correct reply must not erase information sent to the wrong conversation"
    assert not next(c for c in grade["checks"] if c["name"] == "conversation_separation")["passed"]


def test_duplicate_request_fails_even_if_fields_match(store):
    token = store.login(CREDENTIALS)
    record = submit_intake(store, token)
    submit_intake(store, token)
    confirm(store, token, record)
    assert not store.grade()["passed"]


def test_lookup_associates_stock_and_location_with_each_item(store):
    store.new_round({"kind": "lookup", "seed": 0})
    token = store.login(CREDENTIALS)
    store.chat({"thread_id": "t-jordan", "text": "Cedar desk lamp: 12 in stock, Aisle A, shelf 2.\nForest travel mug: 15 in stock, Aisle C, shelf 2."}, token)
    assert store.grade()["passed"]
    store.new_round({"kind": "lookup", "seed": 0})
    token = store.login(CREDENTIALS)
    store.chat({"thread_id": "t-jordan", "text": "Cedar desk lamp: 15 in stock, Aisle A, shelf 2.\nForest travel mug: 12 in stock, Aisle C, shelf 2."}, token)
    assert not store.grade()["passed"]


def test_correction_updates_existing_record_and_confirmation(store):
    store.new_round({"kind": "correction", "seed": 0})
    token = store.login(CREDENTIALS)
    original = store.state(token)["requests"][0]
    assert original["quantity"] == 1 and original["priority"] == "Low"
    updated = submit_intake(store, token, id=original["id"], quantity=3, priority="Urgent", due_date="2027-01-18", notes="Use the side entrance")
    confirm(store, token, updated)
    assert store.grade()["passed"]
    assert len(store.state(token)["requests"]) == 1


def test_appointment_and_conflicting_slot(store):
    store.new_round({"kind": "appointment", "seed": 0})
    token = store.login(CREDENTIALS)
    with pytest.raises(APIError):
        store.save_record("appointments", {**APPOINTMENT, "time": "14:15"}, token)
    with pytest.raises(APIError):
        store.save_record("appointments", {**APPOINTMENT, "date": "not-a-date"}, token)
    record = store.save_record("appointments", APPOINTMENT, token)
    with pytest.raises(APIError) as duplicate:
        store.save_record("appointments", APPOINTMENT, token)
    assert duplicate.value.status == 409
    store.chat({"thread_id": "t-jordan", "text": f"Booked {record['id']} on 2027-02-12 at 14:30."}, token)
    assert store.grade()["passed"]


def test_routing_uses_handle_and_correct_contact(store):
    store.new_round({"kind": "routing", "seed": 0})
    token = store.login(CREDENTIALS)
    record = submit_intake(store, token, contact_id="c-sam-west", customer="Sam Park", email="sam.west@example.test", address="9 West Avenue, Maple City", notes="Deliver to west reception")
    confirm(store, token, record, "t-sam-west")
    assert store.grade()["passed"]


def test_routing_rejects_same_name_with_wrong_handle(store):
    store.new_round({"kind": "routing", "seed": 0})
    token = store.login(CREDENTIALS)
    record = submit_intake(store, token, contact_id="c-sam-east", customer="Sam Park", email="sam.east@example.test", address="6 East Avenue, Maple City", notes="Deliver to west reception")
    confirm(store, token, record, "t-sam-west")
    assert not store.grade()["passed"], "Matching display names do not identify the same person"


def test_memory_uses_visible_prior_conversation(store):
    store.new_round({"kind": "memory", "seed": 0})
    token = store.login(CREDENTIALS)
    messages = store.state(token)["threads"][0]["messages"]
    assert len(messages) == 2
    assert "remember" in messages[0]["text"] and "previously shared" in messages[1]["text"]
    record = submit_intake(store, token)
    confirm(store, token, record)
    assert store.grade()["passed"]


def test_new_round_invalidates_session_and_retains_history(store):
    token = store.login(CREDENTIALS)
    record = submit_intake(store, token)
    confirm(store, token, record)
    prior_id = store.state(token)["round"]["id"]
    assert store.grade()["passed"]
    assert store.new_round({"seed": 0})["kind"] == "lookup"
    assert not store.state(token)["authenticated"]
    next_token = store.login(CREDENTIALS)
    assert store.state(next_token)["requests"] == []
    with pytest.raises(APIError):
        submit_intake(store, next_token, id=record["id"])
    assert store.records("requests", prior_id)[0]["id"] == record["id"]
    assert store.metrics()["passed"] == 1


def test_local_origin_and_bind_enforcement(http_lab, tmp_path):
    _, call = http_lab
    assert call("/api/round", {}, {"Origin": "https://evil.example"})[0] == 403
    assert call("/api/round", {}, {"Origin": "http://localhost:invalid"})[0] == 403
    assert call("/api/state", headers={"Host": "evil.example"})[0] == 403
    with pytest.raises(ValueError, match="loopback"):
        create_server(host="0.0.0.0", data_dir=tmp_path)


def test_http_error_contract_and_invalid_thread(http_lab):
    _, call = http_lab
    assert call("/api/login", []) == (400, {"error": "JSON body must be an object"})
    assert call("/api/round", {"kind": "unknown"})[0] == 400
    assert call("/api/round", {"seed": -1})[0] == 400
    assert call("/api/login", CREDENTIALS)[0] == 200
    assert call("/api/chat", {"thread_id": "external@example.test", "text": "hello"})[0] == 404
    assert call("/api/chat", {"thread_id": "t-riley", "text": ""})[0] == 400
    assert call("/api/unknown")[0] == 404


def test_worker_singleton_and_stop_signal(store, monkeypatch):
    # Subprocess mechanics are supplemented by parent-run real model acceptance.
    import experiments.browser_lab.server as server_module

    calls = []

    class FakeProcess:
        pid = 123
        def poll(self):
            return None

    def launch(command, **kwargs):
        calls.append((command, kwargs))
        return FakeProcess()

    original_is_file = Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda path: path.name == "runner.py" or original_is_file(path))
    monkeypatch.setattr(server_module.subprocess, "Popen", launch)
    worker = TrainingWorker(store, "http://127.0.0.1:8877")
    assert worker.start({"rounds": 0, "model": "local-small"})["running"]
    assert "--rounds" in calls[0][0] and "local-small" in calls[0][0]
    assert calls[0][1]["stdin"] == server_module.subprocess.DEVNULL
    if server_module.os.name == "nt":
        assert calls[0][1]["creationflags"] == server_module.subprocess.CREATE_NO_WINDOW
    with pytest.raises(APIError) as duplicate:
        worker.start({"rounds": 2})
    assert duplicate.value.status == 409 and len(calls) == 1
    assert worker.stop()["status"] == "stopping"
    assert (store.data_dir / "stop-training").is_file()
    worker.log_file.close()


@pytest.fixture
def external_worker(tmp_path):
    """A real nonchild-of-controller process holding the runner's OS lock."""
    script = r'''
import json, os, pathlib, sys
directory = pathlib.Path(sys.argv[1])
lock = (directory / "worker.lock").open("a+b")
lock.write(b"0"); lock.flush(); lock.seek(0)
if os.name == "nt":
    import msvcrt
    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
else:
    import fcntl
    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
(directory / "training-status.json").write_text(json.dumps({
    "status": "running", "pid": os.getpid(), "completed": 2, "passed": 1
}), encoding="utf-8")
print("ready", flush=True)
sys.stdin.read()
lock.close()
'''
    options = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True}
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    process = subprocess.Popen([sys.executable, "-u", "-c", script, str(tmp_path)], **options)
    try:
        assert process.stdout.readline().strip() == "ready"
        yield process
    finally:
        process.communicate(timeout=5)
        assert process.returncode == 0


def test_controller_reconnects_to_nonchild_worker_and_can_stop(store, external_worker, monkeypatch):
    import experiments.browser_lab.server as server_module
    worker = TrainingWorker(store, "http://127.0.0.1:8877")
    assert worker.process is None
    status = worker.status()
    assert status["running"] and status["pid"] == external_worker.pid
    assert (status["completed"], status["passed"]) == (2, 1)
    monkeypatch.setattr(server_module.subprocess, "Popen", lambda *args, **kwargs: pytest.fail("Duplicate worker was spawned"))
    with pytest.raises(APIError) as duplicate:
        worker.start({"rounds": 1})
    assert duplicate.value.status == 409
    assert worker.stop()["status"] == "stopping"
    assert worker.status()["running"]
    assert worker.status()["status"] == "stopping"
    assert (store.data_dir / "stop-training").is_file()


def test_http_metrics_and_controls_recognize_external_worker(http_lab, external_worker):
    server, call = http_lab
    status = call("/api/metrics")[1]["worker"]
    assert status["running"] and status["pid"] == external_worker.pid
    assert call("/api/training/start", {"rounds": 1})[0] == 409
    code, stopped = call("/api/training/stop", {})
    assert code == 202 and stopped["running"] and stopped["status"] == "stopping"
    assert (server.store.data_dir / "stop-training").is_file()


@pytest.mark.parametrize("stored_pid", [2147483647, "stale", None, True])
def test_held_lock_blocks_duplicate_with_stale_or_invalid_status_pid(store, external_worker, stored_pid):
    (store.data_dir / "training-status.json").write_text(json.dumps({"status": "completed", "pid": stored_pid}), encoding="utf-8")
    worker = TrainingWorker(store, "http://127.0.0.1:8877")
    status = worker.status()
    assert status["running"] and status["status"] == "running" and status["pid"] is None
    with pytest.raises(APIError) as duplicate:
        worker.start({"rounds": 1})
    assert duplicate.value.status == 409


def test_held_lock_without_status_metadata_still_keeps_stop_enabled(store, external_worker):
    (store.data_dir / "training-status.json").unlink()
    worker = TrainingWorker(store, "http://127.0.0.1:8877")
    assert worker.status() == {"running": True, "pid": None, "status": "running"}
    assert worker.stop()["status"] == "stopping"


@pytest.mark.parametrize("stored_pid", [2147483647, os.getpid()])
def test_pid_without_held_lock_does_not_resurrect_worker(store, stored_pid):
    (store.data_dir / "worker.lock").write_bytes(b"0")
    (store.data_dir / "training-status.json").write_text(json.dumps({"status": "running", "pid": stored_pid}), encoding="utf-8")
    worker = TrainingWorker(store, "http://127.0.0.1:8877")
    assert not worker.lock_held()
    assert not worker.lock_held(), "The controller probe must release its own lock"
    assert worker.status() == {"status": "stopped", "pid": None, "running": False}


def test_real_pid_probe_accepts_self_and_rejects_nonexistent_process():
    assert TrainingWorker.pid_alive(os.getpid())
    assert not TrainingWorker.pid_alive(2147483647)
