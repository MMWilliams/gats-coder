"""Typed preapproval stale recovery: real protocol/budget/store, scripted desktop.

Before approval a changed pixel observation is known not to have sent input.
Reobserve/redecide at most three consecutive failures, retaining exact receipts.
After approval the same exception is uncertain; never retry that dispatch.
Focus, expiry, generic failures and cancellation retain their existing stops.
Run: python -B -m pytest tests/test_remote_desktop_stale.py -q --tb=short -W error
"""
import base64
from copy import deepcopy
import json
import os
import uuid

import pytest

from ledger import browser
from ledger.browser import LocalOllama
from ledger.remote_agent import Worker
from ledger.remote_desktop import StaleDesktopObservation
from ledger.remote_protocol import encode, unseal


def proposal(index):
    return {'tool': 'desktop_key', 'arguments': {'observation_id': str(index), 'key': 'ENTER'}}


FINISH = {'tool': 'task_finish', 'arguments': {'status': 'incomplete', 'summary': 'Review observed fixture.'}}


@pytest.fixture
def setup_worker(tmp_path, monkeypatch):
    workers = []
    def create(decisions, validations, *, act_error=None, prior_receipts=None):
        wires, assessments, approvals, checked, inputs, observations = [], [], [], [], [], []
        decisions = iter(decisions);validations = iter(validations)
        class Transport(LocalOllama):
            def request(self, path, payload=None):
                if path == '/api/show':return {'capabilities': ['tools', 'vision'], 'details': {'format': 'gguf'}}
                assert path == '/api/chat'
                wires.append(deepcopy(payload))
                return {'message': {'role': 'assistant', 'content': json.dumps(next(decisions))},
                        'prompt_eval_count': 10000, 'eval_count': 128}
            def context_assessment(self, *args, **kwargs):
                value = super().context_assessment(*args, **kwargs)
                assessments.append(deepcopy(value));return value
        class Desktop:
            def validate(self, observation_id, name, arguments):
                checked.append((observation_id, name, deepcopy(arguments)))
                outcome = next(validations)
                if outcome is not None:raise outcome
            def act(self, name, arguments):
                inputs.append((name, deepcopy(arguments)))
                if act_error is not None:raise act_error
                return {'action': name, 'input_sent': True, 'verified_outcome': False}
        config = {'key': encode(os.urandom(32)), 'root': str(tmp_path), 'data_dir': str(tmp_path),
                  'url': 'https://fixture.example', 'agent_token': 'fixture', 'model': 'fixture'}
        worker = Worker(config, desktop=Desktop());workers.append(worker)
        identity = str(uuid.uuid4())
        command = {'type': 'task', 'mode': 'desktop', 'text': 'Press Enter on the observed fixture once.',
                   '_receipts': deepcopy(prior_receipts or [])}
        worker.store.accept(identity, command);worker.commands[identity] = command
        def observe(_):
            index = len(observations)
            shot = {'observation_id': str(index), 'width': 256, 'height': 256, 'title': 'Fixture',
                    'data': 'data:image/jpeg;base64,' + base64.b64encode(bytes([index]) * 20000).decode()}
            observations.append(shot);return shot
        worker.observe = observe
        worker.approve = lambda *args: approvals.append(deepcopy(args))
        monkeypatch.setattr(browser, 'LocalOllama', Transport)
        return worker, identity, command, wires, assessments, approvals, checked, inputs, observations
    yield create
    for worker in workers:worker.store.close()


def decoded_events(worker):
    return [unseal(worker.key, item['event_id'], item['payload']) for item in worker.store.pending()]


def test_stale_preapproval_reobserves_and_only_approves_fresh_model_proposal(setup_worker):
    prior = {'step': 0, 'action': 'desktop_type', 'arguments': {'text': 'Already typed'}, 'input_sent': True}
    w, identity, command, wires, assessments, approvals, checked, inputs, shots = setup_worker(
        [proposal(0), proposal(1), FINISH], [StaleDesktopObservation('pixel change'), None], prior_receipts=[prior])
    w.execute(identity, command, False)
    assert len(wires) == len(shots) == 3 and len(checked) == 2
    assert [entry[2]['observation_id'] for entry in approvals] == ['1']
    assert inputs == [('desktop_key', proposal(1)['arguments'])]
    assert all(a['admitted'] for a in assessments)
    assert [a['telemetry']['epoch'] for a in assessments] == [0, 1, 2]
    assert all(p['options']['num_ctx'] == 32768 for p in wires)
    for index, wire in enumerate(wires):
        assert wire['messages'][1]['content'] == command['text']
        assert [m['images'] for m in wire['messages'] if 'images' in m] == [[shots[index]['data'].split(',', 1)[1]]]
    evidence = json.loads(wires[1]['messages'][-1]['content'])
    feedback = evidence['preapproval_feedback']
    assert feedback['outcome'] == 'not_dispatched' and feedback['approval_requested'] is False
    assert feedback['proposal'] == {'name': 'desktop_key', 'arguments': proposal(0)['arguments']}
    assert feedback['consecutive_stales'] == 1 and evidence['recent_receipts'] == [prior]
    assert not any(m['role'] == 'assistant' for m in wires[1]['messages']), 'Rejected proposal must not become executed dialogue'
    assert json.loads(wires[2]['messages'][-1]['content'])['preapproval_feedback'] is None
    saved, state = w.store.get(identity)
    assert state == 'paused' and saved['_receipts'][0] == prior
    assert len(saved['_receipts']) == 2 and saved['_receipts'][1]['arguments'] == proposal(1)['arguments']
    assert '_desktop_preapproval_feedback' not in saved and '_pending_input' not in saved


def test_three_consecutive_preapproval_stales_pause_without_approval_or_input(setup_worker):
    w, identity, command, wires, _, approvals, checked, inputs, shots = setup_worker(
        [proposal(i) for i in range(4)], [StaleDesktopObservation('pixel change')] * 4)
    w.execute(identity, command, False)
    assert len(wires) == len(checked) == len(shots) == 3 and not approvals and not inputs
    saved, state = w.store.get(identity)
    assert state == 'paused' and saved['text'] == command['text'] and not saved['_receipts']
    assert saved['_desktop_preapproval_feedback']['consecutive_stales'] == 3
    assert saved['_desktop_preapproval_feedback']['outcome'] == 'not_dispatched'
    assert '_pending_input' not in saved
    task = [event for event in decoded_events(w) if event['type'] == 'task'][-1]
    assert task['reason'] == 'stale_observation' and task['requires_review'] is False


def test_successful_actual_input_resets_consecutive_stale_bound(setup_worker):
    w, identity, command, wires, _, approvals, _, inputs, _ = setup_worker(
        [proposal(i) for i in range(6)] + [FINISH],
        [StaleDesktopObservation('pixel change'), StaleDesktopObservation('pixel change'), None] * 2)
    w.execute(identity, command, False)
    assert len(wires) == 7 and len(approvals) == len(inputs) == 2
    assert [args['observation_id'] for _, args in inputs] == ['2', '5']
    saved, state = w.store.get(identity)
    assert state == 'paused' and len(saved['_receipts']) == 2
    assert '_desktop_preapproval_feedback' not in saved


def test_postapproval_stale_is_uncertain_and_never_reobserved_or_retried(setup_worker):
    w, identity, command, wires, _, approvals, _, inputs, shots = setup_worker(
        [proposal(0), proposal(1)], [None], act_error=StaleDesktopObservation('pixel change after approval'))
    w.execute(identity, command, False)
    assert len(wires) == len(approvals) == len(inputs) == len(shots) == 1
    saved, state = w.store.get(identity)
    assert state == 'paused' and not saved['_receipts']
    assert saved['_pending_input']['arguments'] == proposal(0)['arguments']
    assert '_desktop_preapproval_feedback' not in saved
    task = [event for event in decoded_events(w) if event['type'] == 'task'][-1]
    assert task['reason'] == 'uncertain_action' and task['requires_review'] is True


@pytest.mark.parametrize('message', ['Foreground focus changed', 'Observation expired', 'Target pixels changed'])
def test_generic_preapproval_failure_is_not_classified_by_error_text_or_retried(setup_worker, message):
    w, identity, command, wires, _, approvals, _, inputs, shots = setup_worker(
        [proposal(0), proposal(1)], [RuntimeError(message)])
    w.execute(identity, command, False)
    assert len(wires) == len(shots) == 1 and not approvals and not inputs
    saved, state = w.store.get(identity)
    assert state == 'paused' and '_desktop_preapproval_feedback' not in saved and '_pending_input' not in saved
