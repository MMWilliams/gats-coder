"""Real request admission; scripted provider counters and synthetic image wire bytes.

No native input, image decoding, network request, or model inference is exercised.
The worker integration retains its real payload builder, budget, and encrypted store.
"""
import base64
from copy import deepcopy
import json
import os
import uuid

import pytest

from ledger import browser
from ledger.browser import LocalOllama, function_tool
from ledger.browser_budget import ContextBudgetError, RequestBudget
from ledger.remote_agent import Worker
from ledger.remote_protocol import encode


TOOLS = [function_tool('desktop_observe', 'Observe the current desktop.', {}, [])]


def snapshot_messages(index, *, size=20000):
    # The image remains in prompt accounting even though the output grammar does not.
    encoded = base64.b64encode(bytes([index % 256]) * size).decode('ascii')
    return [{'role': 'system', 'content': 'Use the current observation.'},
            {'role': 'user', 'content': 'Inspect the controlled desktop fixture.'},
            {'role': 'user', 'content': json.dumps({'observation_id': str(index)}),
             'images': [encoded]}]


def client():
    model = LocalOllama('fixture', thinking=False, output_tokens=2048, context_headroom=2048)
    model.json_tools = True
    return model


def test_replacement_screenshot_needs_explicit_epoch_and_retains_calibration():
    model = client()
    budget = model._budget()
    assert isinstance(budget, RequestBudget)
    first = model.prepare_request(snapshot_messages(1), TOOLS)
    assert budget.begin(first).admitted
    budget.observe(first, {'prompt_eval_count': 10000, 'eval_count': 128})
    ratios = deepcopy(budget.ratios)
    replacement = model.prepare_request(snapshot_messages(2), TOOLS)
    old_epoch = budget.assess(replacement)
    assert not old_epoch.admitted, 'Baseline reproduces whole-image addition to the old prompt floor'
    assert old_epoch.telemetry['matching_anchor']

    model.new_context_epoch()
    current = budget.begin(replacement)
    assert model._budget() is budget and budget.ratios == ratios
    assert current.admitted and not current.telemetry['matching_anchor']
    assert current.telemetry['estimate_quality'] == 'calibrated_ratio_contract_or_epoch_changed'
    assert current.telemetry['context_limit'] == 32768
    assert current.telemetry['output_reserve'] == 2048
    assert current.telemetry['observation_reserve'] == 2048
    assert current.telemetry['recovery_reserve'] == 2048


def test_fresh_epoch_still_rejects_oversized_replacement():
    model = client()
    first = model.prepare_request(snapshot_messages(1), TOOLS)
    model._budget().begin(first)
    model._budget().observe(first, {'prompt_eval_count': 10000, 'eval_count': 128})
    model.new_context_epoch()
    oversized = model.prepare_request(snapshot_messages(2, size=200000), TOOLS)
    with pytest.raises(ContextBudgetError):
        model._budget().begin(oversized)
    assert oversized.context_limit == 32768


def test_worker_replaces_screenshots_without_losing_task_or_action_evidence(tmp_path, monkeypatch):
    models = []
    wires = []
    assessments = []
    decisions = iter([
        {'tool': 'desktop_click', 'arguments': {'observation_id': '0', 'x': 3, 'y': 4}},
        {'tool': 'task_history', 'arguments': {'offset': 0}},
        {'tool': 'task_finish', 'arguments': {'status': 'completed', 'summary': 'Fixture inspected; review the actual desktop.'}},
    ])

    class ScriptedTransport(LocalOllama):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            models.append(self)

        def request(self, path, payload=None):
            if path == '/api/show':
                return {'capabilities': ['tools', 'vision'], 'details': {'format': 'gguf'}}
            assert path == '/api/chat'
            wires.append(deepcopy(payload))
            return {'message': {'role': 'assistant', 'content': json.dumps(next(decisions))},
                    'prompt_eval_count': 10000, 'eval_count': 128}

        def context_assessment(self, *args, **kwargs):
            value = super().context_assessment(*args, **kwargs)
            assessments.append(deepcopy(value))
            return value

    class Desktop:
        def __init__(self):
            self.actions = []

        def validate(self, observation_id, name, arguments):
            assert observation_id == '0'

        def act(self, name, arguments):
            self.actions.append((name, deepcopy(arguments)))
            return {'name': name, 'input_sent': True, 'observed': 'fixture receipt'}

    config = {'key': encode(os.urandom(32)), 'root': str(tmp_path), 'data_dir': str(tmp_path),
              'url': 'https://fixture.example', 'agent_token': 'fixture-only', 'model': 'fixture'}
    desktop = Desktop()
    worker = Worker(config, desktop=desktop)
    identity = str(uuid.uuid4())
    original = 'Inspect the controlled fixture after one approved click; preserve this original task.'
    uncertainties = [{'name': 'older action', 'outcome': 'unknown', 'review_id': 'explicit-review'}]
    command = {'type': 'task', 'text': original, 'mode': 'desktop', '_uncertainties': uncertainties}
    worker.store.accept(identity, command)
    worker.commands[identity] = command
    approvals = []
    worker.approve = lambda *args: approvals.append(args)
    shots = iter(range(3))

    def observe(_):
        index = next(shots)
        return {'observation_id': str(index), 'width': 256, 'height': 256, 'title': 'Fixture',
                'data': 'data:image/jpeg;base64,' + snapshot_messages(index)[-1]['images'][0]}

    worker.observe = observe
    monkeypatch.setattr(browser, 'LocalOllama', ScriptedTransport)
    try:
        worker.run_desktop(identity, command, resume=True)
        assert len(models) == 1 and isinstance(models[0]._budget(), RequestBudget)
        assert len(wires) == 3 and len(assessments) == 3
        assert all(item['admitted'] for item in assessments)
        assert [item['telemetry']['epoch'] for item in assessments] == [0, 1, 2]
        assert all(item['options']['num_ctx'] == 32768 for item in wires)
        assert len({item['messages'][-1]['images'][0] for item in wires}) == 3
        assert [len(item['messages']) for item in wires] == [3, 5, 5]
        assert all(item['messages'][1] == {'role': 'user', 'content': original} for item in wires)
        evidence = [json.loads(item['messages'][-1]['content']) for item in wires]
        receipt = command['_receipts'][0]
        public_receipt = {key: value for key, value in receipt.items() if key not in {'model_decision', 'tool_result'}}
        assert evidence[1]['recent_receipts'] == evidence[2]['recent_receipts'] == [public_receipt]
        assert evidence[2]['requested_history'] == [public_receipt]
        for wire in wires[1:]:
            assistant, result = wire['messages'][2:4]
            assert assistant['content'] == receipt['model_decision']['_ledger_json_content']
            assert 'tool_calls' not in assistant and '_ledger_json_content' not in assistant
            assert result == receipt['tool_result']
            assert sum('images' in message for message in wire['messages']) == 1
        assert all(item['reviewed_uncertainties'] == uncertainties for item in evidence)
        assert len(desktop.actions) == len(approvals) == 1
        saved, state = worker.store.get(identity)
        assert state == 'paused' and saved['text'] == original
        assert saved['_receipts'] == [receipt] and '_pending_input' not in saved
    finally:
        worker.store.close()


def test_desktop_replays_six_exact_executed_decisions_and_latest_image_across_resume(tmp_path, monkeypatch):
    """Actual JSON preparation, eight actions, encrypted persistence and legacy receipts.

    The previous fresh-three-message implementation must fail: it loses the
    assistant/tool conversation despite keeping flattened receipt evidence.
    """
    raw = [json.dumps({'arguments': {'observation_id': str(i), 'text': f'Fixture {i}: café\n'},
                       'tool': 'desktop_type'}, ensure_ascii=False, indent=1) + '\n' for i in range(8)]
    final = json.dumps({'tool': 'task_finish', 'arguments': {'status': 'incomplete', 'summary': 'Review fixture.'}})
    decisions = iter(raw + [final, final])
    wires, assessments, returned = [], [], []
    class Transport(LocalOllama):
        def request(self, path, payload=None):
            if path == '/api/show':return {'capabilities': ['tools', 'vision'], 'details': {'format': 'gguf'}}
            assert path == '/api/chat'
            wires.append(deepcopy(payload))
            return {'message': {'role': 'assistant', 'content': next(decisions),
                                'thinking': f'Exact provider state {len(wires)}: π'},
                    'prompt_eval_count': 10000, 'eval_count': 128}
        def context_assessment(self, *args, **kwargs):
            assessment = super().context_assessment(*args, **kwargs)
            assessments.append(deepcopy(assessment));return assessment
        def chat(self, *args, **kwargs):
            response = super().chat(*args, **kwargs)
            returned.append(response);return response
    class Desktop:
        def __init__(self):self.results = []
        def validate(self, observation_id, name, arguments):assert name == 'desktop_type'
        def act(self, name, arguments):
            result = {'action': name, 'input_sent': True, 'verified_outcome': False,
                      'fixture_result': f'Exact result {len(self.results)}: café'}
            self.results.append(result);return result
    config = {'key': encode(os.urandom(32)), 'root': str(tmp_path), 'data_dir': str(tmp_path),
              'url': 'https://fixture.example', 'agent_token': 'fixture', 'model': 'fixture'}
    desktop = Desktop();worker = Worker(config, desktop=desktop)
    identity = str(uuid.uuid4());original = 'Execute the eight fixture inputs once, then retain exact progress.'
    legacy = {'step': 0, 'action': 'desktop_key', 'arguments': {'key': 'TAB'}, 'input_sent': True}
    command = {'type': 'task', 'text': original, 'mode': 'desktop', '_receipts': [deepcopy(legacy)]}
    worker.store.accept(identity, command);worker.commands[identity] = command
    shots = iter(range(10));approvals = []
    def observe(_):
        index = next(shots)
        return {'observation_id': str(index), 'width': 256, 'height': 256, 'title': 'Fixture',
                'data': 'data:image/jpeg;base64,' + snapshot_messages(index)[-1]['images'][0]}
    worker.observe = observe;worker.approve = lambda *args: approvals.append(deepcopy(args))
    monkeypatch.setattr(browser, 'LocalOllama', Transport)
    try:
        worker.run_desktop(identity, command, resume=True)
        saved, state = worker.store.get(identity)
        assert state == 'paused' and len(saved['_receipts']) == 9 and len(approvals) == 8
        assert saved['_receipts'][0] == legacy
        assert all(a['admitted'] for a in assessments)
        assert [a['telemetry']['epoch'] for a in assessments] == list(range(9))
        for index, wire in enumerate(wires):
            recent = saved['_receipts'][max(0, index + 1 - 6):index + 1]
            replayed = [r for r in recent if 'model_decision' in r]
            messages = wire['messages']
            assert len(messages) == 3 + 2 * len(replayed) <= 15
            assert messages[1] == {'role': 'user', 'content': original}
            assert sum(m.get('content') == original for m in messages) == 1
            assert [m['images'] for m in messages if 'images' in m] == [snapshot_messages(index)[-1]['images']]
            assert wire['options']['num_ctx'] == 32768 and wire['options']['num_predict'] == 2048
            for position, receipt in enumerate(replayed):
                assistant, result = messages[2 + position * 2:4 + position * 2]
                assert assistant == {'role': 'assistant', 'content': receipt['model_decision']['_ledger_json_content'],
                                     'thinking': receipt['model_decision']['thinking']}
                assert result == receipt['tool_result']
            evidence = json.loads(messages[-1]['content'])
            assert evidence['recent_receipts'] == [
                {key: value for key, value in receipt.items() if key not in {'model_decision', 'tool_result'}}
                for receipt in recent]
            assert '_ledger_json_content' not in json.dumps(wire)
        for index, receipt in enumerate(saved['_receipts'][1:]):
            assert receipt['model_decision'] == returned[index]
            assert receipt['model_decision']['_ledger_json_content'] == raw[index]
            assert json.loads(receipt['tool_result']['content']) == desktop.results[index]
        returned[0]['thinking'] = 'Mutating the caller-owned return must not rewrite durable history.'
        desktop.results[0]['fixture_result'] = 'Mutated external result.'
        assert worker.store.get(identity)[0] == saved
    finally:worker.store.close()

    restarted = Worker(config, desktop=desktop)
    restarted.observe = observe
    restarted.approve = lambda *args: pytest.fail('Resuming terminal report must not repeat input')
    try:
        restored, _ = restarted.store.get(identity)
        restarted.run_desktop(identity, restored, resume=True)
        assert len(wires) == 10 and len(desktop.results) == 8
        latest = wires[-1]['messages']
        assert len(latest) == 15 and latest[1]['content'] == original
        assert [m['content'] for m in latest if m['role'] == 'assistant'] == raw[-6:]
        assert [m for m in latest if m['role'] == 'tool'] == [r['tool_result'] for r in saved['_receipts'][-6:]]
        assert [m['images'] for m in latest if 'images' in m] == [snapshot_messages(9)[-1]['images']]
        assert assessments[-1]['admitted'] and assessments[-1]['telemetry']['epoch'] == 0
    finally:restarted.store.close()
