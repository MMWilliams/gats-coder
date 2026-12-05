"""Contract-derived boundaries for the browser lab's local practice worker.

Real MCP/Chromium coverage lives in experiments.browser_lab.check_ui. These
checks cover persistence and rejected decisions without invoking any model.

Connection-lifecycle matrix (2026-11-03, reproduced ResourceWarning): every
Memory operation must close its own real SQLite connection on success/error;
failed writes must roll back. Test connection use after return must raise
ProgrammingError, and a separate read must find no failed-write row. Keep
transaction/recall assertions and warnings-as-errors; no GC workaround.
"""
from contextlib import closing
from copy import deepcopy
import sqlite3

import pytest

from experiments.browser_lab.runner import Memory, Supervisor, validate_decision, worker_lock


@pytest.fixture
def observation():
    return {
        "url": "http://127.0.0.1:8877/arena?seed=8", "version": 2,
        "controls": [
            {"ref": "v2c0", "tag": "input", "type": "text", "disabled": False},
            {"ref": "v2c1", "tag": "button", "type": "submit", "disabled": False},
            {"ref": "v2c2", "tag": "input", "type": "text", "disabled": True},
            {"ref": "v2c3", "tag": "select", "disabled": False, "options": [
                {"value": "c-sam-east", "label": "Sam Park (sam.east)", "disabled": False},
                {"value": "c-sam-west", "label": "Sam Park (sam.west)", "disabled": False},
                {"value": "retired", "label": "Old contact", "disabled": True}]},
            {"ref": "v2c4", "tag": "textarea", "disabled": False},
            {"ref": "v2c5", "tag": "a", "disabled": False, "href": "https://example.com/arena"},
        ],
        "conversation": {"handle": "sam.west", "name": "Sam Park", "text": "My handle is sam.west. Deliver to west reception."},
    }


def decision(action, target="", value="", source=""):
    return dict(action=action, target=target, value=value, source=source, notes="")


@pytest.mark.parametrize("action,target,value", [
    ("type", "v2c0", "Riley Chen"), ("type", "v2c4", "Delivery notes"),
    ("click", "v2c1", ""), ("select", "v2c3", "c-sam-west"),
    ("select", "v2c3", "Sam Park (sam.east)"),
])
def test_only_current_enabled_controls_and_observed_options_work(observation, action, target, value):
    choice = decision(action, target, value)
    assert validate_decision(choice, observation) is choice


@pytest.mark.parametrize("choice", [
    decision("click", "v1c1"),                 # stale presentation
    decision("click", "#guessed-selector"),  # selectors are not model actions
    decision("type", "v2c2", "disabled"),
    decision("type", "v2c1", "button"),
    decision("type", "v2c3", "select"),
    decision("select", "v2c0", "input"),
    decision("select", "v2c3", "Sam Park"),  # ambiguous name, absent exact option
    decision("select", "v2c3", "retired"),
    decision("click", "v2c5"),
    decision("evaluate", "", "fetch('/api/grade')"),
])
def test_rejects_stale_disabled_mistyped_unobserved_and_external_actions(observation, choice):
    with pytest.raises(ValueError):
        validate_decision(choice, observation)


def test_duplicate_option_labels_require_unambiguous_value(observation):
    observation["controls"][3]["options"][0]["label"] = "Sam Park"
    observation["controls"][3]["options"][1]["label"] = "Sam Park"
    with pytest.raises(ValueError, match="exactly one"):
        validate_decision(decision("select", "v2c3", "Sam Park"), observation)
    assert validate_decision(decision("select", "v2c3", "c-sam-west"), observation)


@pytest.mark.parametrize("href", ["http://127.0.0.1:8877/", "http://127.0.0.1:9999/arena", "file:///tmp/private", "javascript:alert(1)"])
def test_link_cannot_leave_the_exact_arena_path(observation, href):
    observation["controls"][5]["href"] = href
    with pytest.raises(ValueError, match="local arena"):
        validate_decision(decision("click", "v2c5"), observation)


@pytest.mark.parametrize("choice", [
    decision("remember", "sam.east", "West reception", "Deliver to west reception."),
    decision("remember", "sam.west", "West reception", "Deliver to east reception."),
    decision("remember", "sam.west", "West reception", ""),
    decision("remember", "sam.west", "", "Deliver to west reception."),
])
def test_remember_requires_active_handle_and_exact_visible_source(observation, choice):
    with pytest.raises(ValueError):
        validate_decision(choice, observation)


def test_remember_source_is_contact_scoped_and_requires_visible_chat(observation):
    choice = decision("remember", "sam.west", "West reception", "Deliver to west reception.")
    assert validate_decision(choice, observation) is choice
    observation["conversation"] = None
    with pytest.raises(ValueError):
        validate_decision(choice, observation)


@pytest.mark.parametrize("choice", [None, [], "click", {"action": "type", "target": 2}, {"action": "observe", "notes": "x" * 12001}])
def test_invalid_model_json_fails_closed(observation, choice):
    with pytest.raises(ValueError):
        validate_decision(choice, observation)


def test_memory_survives_reopen_and_keeps_same_name_contacts_separate(tmp_path):
    path = tmp_path / "memory.sqlite3"
    first = Memory(path)
    first.remember("sam.west", "Use west reception", "Sam Park (sam.west)", "Deliver to west reception.", "round-1")
    first.remember("sam.east", "No delivery today", "Sam Park (sam.east)", "I have no request today.", "round-1")
    again = Memory(path)
    assert again.recall("unknown") == []
    assert [r["fact"] for r in again.recall("sam.west")] == ["Use west reception"]
    west = again.recall("sam.west")[0]
    assert (west["source_thread"], west["source_text"], west["round_id"]) == (
        "Sam Park (sam.west)", "Deliver to west reception.", "round-1")
    again.remember("sam.west", "Use west reception", "Sam Park (sam.west)", "Still deliver to west reception.", "round-2")
    assert len(again.recall("sam.west")) == 1
    assert again.recall("sam.west")[0]["round_id"] == "round-2"
    assert [r["fact"] for r in again.recall("sam.east")] == ["No delivery today"]


def test_memory_and_conversation_preserve_quotes_without_sql_effects(tmp_path):
    path = tmp_path / "memory.sqlite3"
    memory = Memory(path)
    handle = "x'); DROP TABLE facts; --"
    quote = "O'Brien's side entrance"
    memory.remember(handle, quote, handle, quote, "round-1")
    conversation = {"handle": handle, "text": quote}
    memory.record_conversation(conversation, "round-1")
    memory.record_conversation(deepcopy(conversation), "round-1")
    memory.record_conversation(None, "round-1")
    assert memory.recall(handle)[0]["fact"] == quote
    with closing(sqlite3.connect(path)) as db, db:
        assert db.execute("SELECT contact,round_id,text FROM conversations").fetchall() == [(handle, "round-1", quote)]


@pytest.mark.parametrize('operation', ['initialize', 'remember', 'recall', 'record_conversation', 'history'])
def test_memory_closes_each_successful_operation_connection(tmp_path, monkeypatch, operation):
    original_connect = Memory.connect
    opened = []

    def connect(memory):
        db = original_connect(memory)
        opened.append(db)
        return db

    memory = None if operation == 'initialize' else Memory(tmp_path/'memory.sqlite3')
    monkeypatch.setattr(Memory, 'connect', connect)
    try:
        if operation == 'initialize':
            Memory(tmp_path/'memory.sqlite3')
        elif operation == 'remember':
            memory.remember('sam.west', 'West door', 'Sam', 'Use West door', 'round-1')
        elif operation == 'record_conversation':
            memory.record_conversation({'handle': 'sam.west', 'text': 'Use West door'}, 'round-1')
        else:
            getattr(memory, operation)('sam.west')
        assert len(opened) == 1
        with pytest.raises(sqlite3.ProgrammingError, match='closed'):
            opened[0].execute('SELECT 1')
    finally:
        for db in opened:
            db.close()


@pytest.mark.parametrize('operation', ['remember', 'recall'])
def test_memory_closes_failed_operation_and_rolls_back_insert(tmp_path, monkeypatch, operation):
    path = tmp_path/'memory.sqlite3'
    memory = Memory(path)
    opened = []

    class FailAfterExecute(sqlite3.Connection):
        def execute(self, sql, parameters=()):
            result = super().execute(sql, parameters)
            if sql.startswith('INSERT INTO facts' if operation == 'remember' else 'SELECT fact'):
                raise sqlite3.OperationalError('Injected operation failure')
            return result

    def connect(_):
        db = sqlite3.connect(path, factory=FailAfterExecute)
        opened.append(db)
        return db

    monkeypatch.setattr(Memory, 'connect', connect)
    try:
        with pytest.raises(sqlite3.OperationalError, match='Injected operation failure'):
            if operation == 'remember':
                memory.remember('sam.west', 'West door', 'Sam', 'Use West door', 'round-1')
            else:
                memory.recall('sam.west')
        assert len(opened) == 1
        with pytest.raises(sqlite3.ProgrammingError, match='closed'):
            opened[0].execute('SELECT 1')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT COUNT(*) FROM facts').fetchone()[0] == 0
    finally:
        for db in opened:
            db.close()


@pytest.mark.parametrize("index", range(5))
def test_empty_memory_provenance_is_rejected(tmp_path, index):
    values = ["riley.delivery", "Blue doorbell", "Riley", "Ring the blue doorbell", "round-1"]
    values[index] = " "
    with pytest.raises(ValueError):
        Memory(tmp_path / "memory.sqlite3").remember(*values)


@pytest.mark.parametrize("path", ["/api/login", "/api/requests", "/api/chat", "/api/appointments", "/api/training/start"])
def test_supervisor_does_not_have_task_write_endpoints(path):
    with pytest.raises(ValueError, match="not allowed"):
        Supervisor("http://127.0.0.1:8877").api(path, {})


def test_worker_lock_excludes_second_writer_and_releases(tmp_path):
    with worker_lock(tmp_path):
        with pytest.raises(RuntimeError, match="already running"):
            with worker_lock(tmp_path):
                pytest.fail("Second worker entered")
    with worker_lock(tmp_path):
        pass
