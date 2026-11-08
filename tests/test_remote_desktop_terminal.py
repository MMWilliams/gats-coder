"""Desktop explicit terminal matrix; real JSON adapter/budget/store, scripted IO.

Live failure: legacy answer decisions claimed input that was never dispatched.
The prepared schema must offer only tools and a registered task_finish broker.
Every terminal status remains an unverified report and leaves the task paused.
Invalid/foreign/mixed terminals and cancellation cannot dispatch desktop input.
Run: python -B -m pytest tests/test_remote_desktop_terminal.py -q --tb=short -W error
"""
from copy import deepcopy
import json
import os
import uuid

import pytest

from ledger import browser, browser_terminal
from ledger.browser import LocalOllama
from ledger.remote_agent import Worker
from ledger.remote_protocol import encode, unseal


@pytest.fixture
def setup_worker(tmp_path, monkeypatch):
    workers = []
    def create(decision=None, raw_response=None):
        wires = []
        models = []
        class Transport(LocalOllama):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs);models.append(self)
            def request(self, path, payload=None):
                if path == '/api/show':
                    return {'capabilities': ['tools', 'vision'], 'details': {'format': 'gguf'}}
                assert path == '/api/chat'
                wires.append(deepcopy(payload))
                return {'message': {'role': 'assistant', 'content': json.dumps(decision)},
                        'prompt_eval_count': 1000, 'eval_count': 30}
            def chat(self, *args, **kwargs):
                return deepcopy(raw_response) if raw_response is not None else super().chat(*args, **kwargs)
        class Desktop:
            def validate(self, *args):raise AssertionError('Terminal report must not validate an input')
            def act(self, *args):raise AssertionError('Terminal report must not dispatch input')
        config = {'key': encode(os.urandom(32)), 'root': str(tmp_path), 'data_dir': str(tmp_path),
                  'url': 'https://fixture.example', 'agent_token': 'fixture', 'model': 'fixture'}
        worker = Worker(config, desktop=Desktop());workers.append(worker)
        worker.observe = lambda _: {'observation_id': 'fixture', 'width': 10, 'height': 10,
                                   'title': 'Fixture', 'data': 'data:image/jpeg;base64,AAAA'}
        def forbidden(*args):raise AssertionError('Terminal report must not request input approval')
        worker.approve = forbidden
        identity = str(uuid.uuid4())
        command = {'type': 'task', 'mode': 'desktop', 'text': 'Inspect the controlled fixture.'}
        worker.store.accept(identity, command);worker.commands[identity] = command
        monkeypatch.setattr(browser, 'LocalOllama', Transport)
        return worker, identity, command, wires, models
    yield create
    for worker in workers:worker.store.close()


def events(worker):
    return [unseal(worker.key, p['event_id'], p['payload']) for p in worker.store.pending()]


@pytest.mark.parametrize('status', ['completed', 'blocked', 'incomplete'])
def test_actual_desktop_schema_is_tool_only_and_all_registered_terminal_claims_stay_paused(setup_worker, status):
    args = {'status': status, 'summary': 'Model report only; inspect the actual fixture.'}
    worker, identity, command, wires, models = setup_worker({'tool': 'task_finish', 'arguments': args})
    worker.execute(identity, command, False)
    assert models[0].completion_protocol == 'task_finish-v1'
    branches = wires[0]['format']['oneOf']
    assert all(set(branch['properties']) == {'tool', 'arguments'} for branch in branches)
    names = [branch['properties']['tool']['enum'][0] for branch in branches]
    assert names.count('task_finish') == 1
    assert set(names) == {'desktop_observe', 'desktop_click', 'desktop_type', 'desktop_key', 'task_history', 'task_finish'}
    assert wires[0]['options']['num_ctx'] == 32768 and wires[0]['options']['num_predict'] == 2048
    saved, state = worker.store.get(identity)
    assert state == 'paused' and saved['text'] == command['text']
    assert not saved.get('_receipts') and '_pending_input' not in saved
    assert saved['_desktop_reports'] == [{'protocol': 'task_finish-v1', 'tool': 'task_finish', 'decision': args}]
    messages = [event for event in events(worker) if event['type'] == 'message' and event['role'] == 'assistant']
    assert len(messages) == 1 and messages[0]['text'] == args['summary']
    assert messages[0]['model_claim'] is True and messages[0]['terminal_receipt'] == saved['_desktop_reports'][0]
    assert not any(event.get('state') == 'completed' for event in events(worker))


@pytest.mark.parametrize('decision', [
    {'answer': 'I already performed the input.'},
    {'tool': 'task_finish', 'arguments': {'status': 'done', 'summary': 'Invalid status.'}},
    {'tool': 'task_finish', 'arguments': {'status': 'completed', 'summary': '   '}},
])
def test_actual_adapter_rejects_legacy_answer_or_invalid_terminal_without_report(setup_worker, decision):
    worker, identity, command, _, _ = setup_worker(decision)
    worker.execute(identity, command, False)
    saved, state = worker.store.get(identity)
    assert state == 'paused' and not saved.get('_desktop_reports') and not saved.get('_receipts')
    assert any(event['type'] == 'error' for event in events(worker))
    assert not any(event['type'] == 'message' and event.get('role') == 'assistant' for event in events(worker))


def test_foreign_terminal_result_is_not_recorded_as_registered_report(setup_worker, monkeypatch):
    args = {'status': 'completed', 'summary': 'Fixture claim.'}
    worker, identity, command, _, _ = setup_worker({'tool': 'task_finish', 'arguments': args})
    class DetachedBroker(browser_terminal.TaskFinishBroker):
        def call(self, arguments):return deepcopy(super().call(arguments))
    monkeypatch.setattr(browser_terminal, 'TaskFinishBroker', DetachedBroker)
    worker.execute(identity, command, False)
    saved, state = worker.store.get(identity)
    assert state == 'paused' and not saved.get('_desktop_reports')
    assert any(event['type'] == 'error' and 'registered' in event['text'].lower() for event in events(worker))


def test_cancellation_during_terminal_registration_prevents_report(setup_worker, monkeypatch):
    args = {'status': 'completed', 'summary': 'Fixture claim.'}
    worker, identity, command, _, _ = setup_worker({'tool': 'task_finish', 'arguments': args})
    class CancelBroker(browser_terminal.TaskFinishBroker):
        def call(self, arguments):
            result = super().call(arguments);worker.cancel.set();return result
    monkeypatch.setattr(browser_terminal, 'TaskFinishBroker', CancelBroker)
    worker.execute(identity, command, False)
    saved, state = worker.store.get(identity)
    assert state == 'cancelled' and not saved.get('_desktop_reports')
    assert not any(event['type'] == 'message' and event.get('role') == 'assistant' for event in events(worker))


@pytest.mark.parametrize('raw_response', [
    {'content': 'Legacy free-text completion is not a terminal decision.'},
    {'tool_calls': [
        {'function': {'name': 'desktop_click', 'arguments': {'observation_id': 'fixture', 'x': 1, 'y': 2}}},
        {'function': {'name': 'task_finish', 'arguments': {'status': 'completed', 'summary': 'Mixed batch.'}}},
    ]},
])
def test_nonconforming_transport_cannot_report_completion_or_dispatch_mixed_batch(setup_worker, raw_response):
    worker, identity, command, _, _ = setup_worker(raw_response=raw_response)
    worker.execute(identity, command, False)
    saved, state = worker.store.get(identity)
    assert state == 'paused' and not saved.get('_desktop_reports') and not saved.get('_receipts')
    assert any(event['type'] == 'error' for event in events(worker))
