import io
import logging
import os
import urllib.error
from types import SimpleNamespace

import pytest

import ledger.remote_agent as remote_agent
from ledger.remote_agent import Worker
from ledger.remote_protocol import encode


def rejected(code):
    return lambda: urllib.error.HTTPError('https://relay.example/api', code, 'rejected', {}, io.BytesIO())


class Relay:
    def __init__(self):
        self.calls, self.failures = [], {}

    def call(self, path, data=None):
        key = (data or {}).get('event_id') or path
        self.calls.append(key)
        if key in self.failures:
            raise self.failures[key]()
        return {}

    def events(self):
        return [key for key in self.calls if not key.startswith('/')]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(remote_agent, 'time', SimpleNamespace(monotonic=lambda: clock[0]))
    config = {'key': encode(os.urandom(32)), 'root': str(tmp_path), 'data_dir': str(tmp_path),
              'url': 'https://remote.example', 'agent_token': 'a' * 64, 'model': 'local'}
    worker = Worker(config)
    worker.relay, worker.local_work, worker.last_heartbeat = Relay(), lambda: None, 0
    yield worker, clock
    worker.store.close()


def queue(worker, *events):
    for task, event in events:
        worker.store.event(task, event, {'type': 'message', 'text': 'SENTINEL'})


def waiting(worker):
    return [packet['event_id'] for packet in worker.store.pending()]


def test_rejected_task_holds_only_itself_and_the_tick_finishes(setup):
    worker, _ = setup
    queue(worker, ('A', 'A1'), ('A', 'A2'), ('B', 'B1'))
    worker.relay.failures['A1'] = rejected(404)
    assert worker.tick() is False
    assert worker.relay.events() == ['A1', 'B1']
    assert waiting(worker) == ['A1', 'A2']
    assert '/api/agent/heartbeat' in worker.relay.calls and worker.relay.calls[-1] == '/api/agent/next'


def test_held_task_retries_after_the_hold_in_order(setup):
    worker, clock = setup
    queue(worker, ('A', 'A1'), ('A', 'A2'))
    worker.relay.failures['A1'] = rejected(404)
    worker.tick()
    clock[0] += 59
    worker.tick()
    assert worker.relay.events() == ['A1']
    del worker.relay.failures['A1']
    clock[0] += 2
    worker.tick()
    assert worker.relay.events() == ['A1', 'A1', 'A2'] and waiting(worker) == []


@pytest.mark.parametrize('failure', [lambda: urllib.error.URLError('down'), TimeoutError,
                                     *[rejected(code) for code in (401, 403, 408, 429, 502, 503, 504)]])
def test_relay_wide_failures_abort_the_tick_and_hold_nothing(setup, failure):
    worker, _ = setup
    queue(worker, ('A', 'A1'), ('B', 'B1'))
    worker.relay.failures['A1'] = failure
    with pytest.raises((urllib.error.URLError, TimeoutError)):
        worker.tick()
    assert worker.relay.calls == ['A1'] and worker.event_holds == {} and waiting(worker) == ['A1', 'B1']
    del worker.relay.failures['A1']
    worker.tick()
    assert worker.relay.events() == ['A1', 'A1', 'B1'] and waiting(worker) == []


@pytest.mark.parametrize('code', [400, 404, 409, 413, 500])
def test_packet_specific_statuses_hold_instead_of_raising(setup, code):
    worker, _ = setup
    queue(worker, ('A', 'A1'))
    worker.relay.failures['A1'] = rejected(code)
    worker.tick()
    assert set(worker.event_holds) == {'A'} and waiting(worker) == ['A1']


def test_failed_registration_is_isolated_then_retried(setup, monkeypatch):
    worker, clock = setup
    monkeypatch.setattr(worker.store, 'get', lambda task: [{'origin': 'agent'}] if task == 'A' else None)
    queue(worker, ('A', 'A1'), ('B', 'B1'))
    worker.relay.failures['/api/agent/tasks'] = rejected(404)
    worker.tick()
    assert worker.relay.events() == ['B1'] and 'A' not in worker.registered and waiting(worker) == ['A1']
    del worker.relay.failures['/api/agent/tasks']
    clock[0] += 61
    worker.tick()
    assert worker.relay.events() == ['B1', 'A1'] and 'A' in worker.registered and waiting(worker) == []
    worker.registered.clear()
    queue(worker, ('A', 'A2'))
    worker.relay.failures['/api/agent/tasks'] = rejected(503)
    with pytest.raises(urllib.error.HTTPError):
        worker.tick()


def test_held_task_cannot_fill_the_batch_window(setup):
    worker, clock = setup
    queue(worker, *[('A', f'A{n}') for n in range(25)], ('B', 'B1'))
    worker.relay.failures['A0'] = rejected(404)
    worker.tick()
    clock[0] += 1
    worker.tick()
    assert worker.relay.events() == ['A0', 'B1'] and 'B1' not in waiting(worker)


def test_rejection_log_carries_only_the_status(setup, caplog):
    worker, _ = setup
    queue(worker, ('TASKID', 'A1'))
    worker.relay.failures['A1'] = rejected(404)
    with caplog.at_level(logging.WARNING):
        worker.tick()
    assert 'HTTP 404' in caplog.text
    assert not any(secret in caplog.text for secret in ('SENTINEL', 'TASKID', 'A1'))
