"""Ollama grammar is output control, not a second prompt; no real inference."""
from contextlib import contextmanager
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import math
from pathlib import Path
import threading
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, ContextBudgetError, LocalOllama, SYSTEM, function_tool
from ledger.browser_budget import PreparedRequest, RequestBudget, ProviderContextRejection


POLICY = 'ollama-format-grammar-v1'
CONSERVATIVE = 'conservative-wire-v1'
TOOLS = [function_tool('observe', 'Read the visible page.', {}, [])]


def byte_count(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8'))


def client():
    model = LocalOllama(thinking=False)
    model.json_tools = True
    return model


def payload():
    return client().prepare_request([{'role': 'user', 'content': 'Inspect the public page.'}], TOOLS).payload


def prepared(value, policy=POLICY):
    return PreparedRequest.create(value, endpoint='http://127.0.0.1:11434', accounting_policy=policy)


@contextmanager
def http_provider(response, status=200):
    received = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args): pass
        def do_POST(self):
            raw = self.rfile.read(int(self.headers['Content-Length']))
            received.append((self.path, raw, json.loads(raw)))
            body = json.dumps(response).encode('utf-8')
            self.send_response(status); self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        yield 'http://127.0.0.1:' + str(server.server_port), received
    finally:
        server.shutdown(); thread.join(timeout=5); server.server_close()


@pytest.mark.parametrize('projection', ['raw_menu', 'bound_menu'])
def test_saved17_full_mcp_menu_is_admitted_without_counting_output_grammar_twice(tmp_path, projection):
    fixture = json.loads((Path(__file__).parent / 'fixtures/browser/first-json-menu-17.json').read_text(encoding='utf-8'))
    model = client()
    messages = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': fixture['prompt']}]
    tools = fixture['tools']
    if projection == 'bound_menu':
        browser = Browser.__new__(Browser)
        browser.logins = None; browser._credential_mode = False; browser._work = None
        browser._work_scope = 'grammar-budget'
        browser._work_observations = browser._work_observation_chars = 0
        browser.data = SimpleNamespace(output=tmp_path); browser.tools = deepcopy(tools)
        browser.set_context_usage(0, 120000)
        try:
            tools = browser.bind_context_tools(browser.context_tools())
        finally:
            if browser._work is not None: browser.work.close()
        assert list(tmp_path.rglob('*')) == []
    request = model.prepare_request(messages, tools)
    original = fixture['provenance']['prechange_preparation'][projection]
    assert len(fixture['tools']) == 28
    assert request.request_id == original['prepared_request_sha256']
    assert hashlib.sha256(SYSTEM.encode()).hexdigest() == fixture['provenance']['system_sha256']
    assessment = model.context_assessment(messages, tools)
    assert assessment['admitted'] and assessment['state'] == 'normal'
    data = assessment['telemetry']
    assert data['accounting_policy'] == POLICY
    assert data['prompt_input_bytes'] == original['prompt_input_bytes']
    assert data['grammar_bytes'] == original['grammar_bytes']
    assert data['wire_bytes'] == original['wire_bytes']
    assert data['output_reserve'] == 8192 and data['recovery_reserve'] == 2048
    assert data['context_limit'] == 32768 and data['recovery_attempt_limit'] == 3
    assert data['estimate_exact'] is False and data['last_measured_prompt_tokens'] is None
    assert data['next_prompt_estimate'] == (16563 if projection == 'raw_menu' else 16482)
    assert data['uncertainty_tokens'] == 1024
    assert 'work_source' in request.payload['messages'][0]['content']


def test_unknown_preparation_keeps_grammar_in_prompt_and_unsupported_policy_rejects():
    value = payload()
    value['format'] = {'type': 'string', 'enum': ['x' * 60000]}
    unknown = PreparedRequest.create(value)
    assert unknown.accounting_policy == CONSERVATIVE
    assert unknown.prompt_input_bytes == unknown.wire_bytes
    assert unknown.prompt_segments == unknown.segments
    assert not RequestBudget().assess(unknown).admitted
    with pytest.raises(ValueError, match='accounting_policy'):
        prepared(value, 'unknown-provider-exclude-format')


def test_grammar_only_change_preserves_prompt_basis_but_changes_full_contract_and_request_seals():
    value = payload()
    first = prepared(value)
    changed = deepcopy(value)
    changed['format']['description'] = 'Output grammar metadata only. ' * 40
    second = prepared(changed)
    assert first.prompt_input_bytes == second.prompt_input_bytes
    assert first.prompt_segments == second.prompt_segments
    assert first.grammar_bytes < second.grammar_bytes
    assert first.wire_bytes < second.wire_bytes and first.full_wire_bytes < second.full_wire_bytes
    assert first.request_id != second.request_id and first.contract_id != second.contract_id
    assert first.provider_id == second.provider_id
    assert RequestBudget().assess(first).telemetry['next_prompt_estimate'] == RequestBudget().assess(second).telemetry['next_prompt_estimate']
    assert first.request_id == hashlib.sha256(first.payload_json.encode('utf-8')).hexdigest()
    assert first.full_wire_bytes == len(json.dumps(first.payload).encode('utf-8'))


def test_native_tools_and_json_protocol_remain_prompt_input_and_prepared_data_is_detached():
    model = client()
    messages = [{'role': 'user', 'content': 'Unicode: 漢 ✓', 'images': ['image-base64-bytes']}]
    native = model.prepare_request(messages, TOOLS, transport='native')
    structured = model.prepare_request(messages, TOOLS)
    assert native.prompt_input_bytes == native.wire_bytes and native.prompt_segments == native.segments
    assert native.grammar_bytes == 0
    expected = {k: structured.payload[k] for k in ('messages', 'tools') if k in structured.payload}
    assert structured.prompt_input_bytes == byte_count(expected)
    assert len(structured.prompt_segments) == len(messages) + 1
    assert 'Read the visible page.' in structured.payload['messages'][0]['content']
    assert structured.payload['messages'][-1]['images'] == ['image-base64-bytes']
    retained = structured.payload
    retained['format'].clear(); messages[0]['content'] = 'caller changed this'
    assert structured.payload['format'] and structured.payload['messages'][-1]['content'] == 'Unicode: 漢 ✓'


def test_calibration_uses_prompt_bytes_and_policy_identity_prevents_old_anchor_reuse():
    value = payload()
    value['messages'][0]['content'] += 'Visible prompt. ' * 100
    value['format']['description'] = 'Grammar only. ' * 1000
    grammar = prepared(value)
    legacy = prepared(value, CONSERVATIVE)
    assert legacy.request_id == grammar.request_id and legacy.provider_id != grammar.provider_id
    budget = RequestBudget()
    budget.observe(legacy, {'prompt_eval_count': 7000, 'eval_count': 80})
    migrated = budget.assess(grammar)
    assert migrated.telemetry['matching_anchor'] is False
    assert migrated.telemetry['last_measured_prompt_tokens'] is None
    assert migrated.telemetry['next_prompt_estimate'] == math.ceil(grammar.prompt_input_bytes / 2) + 512
    budget.observe(grammar, {'prompt_eval_count': 7000, 'eval_count': 80})
    assert budget.ratios[grammar.provider_id] == 7000 / grammar.prompt_input_bytes
    changed = deepcopy(value); changed['format']['description'] += ' changed grammar'
    other = prepared(changed)
    assessment = budget.assess(other)
    # Same epoch and provider: the grammar is outside the prompt, so the measured
    # anchor carries over with no added prompt bytes (7000 prompt + 80 output).
    assert assessment.telemetry['matching_anchor'] is True
    assert assessment.telemetry['next_prompt_estimate'] == 7080
    assert assessment.telemetry['estimate_exact'] is False
    budget.new_epoch()
    assert budget.assess(other).telemetry['last_measured_prompt_tokens'] is None
    assert budget.assess(other).telemetry['next_prompt_estimate'] == 8912


def test_grammar_resource_ceiling_is_separate_from_prompt_estimate():
    value = payload()
    small = prepared(value)
    value['format'] = {'type': 'string', 'enum': ['grammar-only-' * 6000]}
    huge = prepared(value)
    assessment = RequestBudget().assess(huge)
    assert small.prompt_input_bytes == huge.prompt_input_bytes
    assert not assessment.admitted and assessment.state == 'insufficient'
    assert assessment.telemetry['reason'] == 'grammar_resource_limit'
    assert assessment.telemetry['grammar_bytes'] > assessment.telemetry['grammar_resource_limit_bytes']
    assert assessment.telemetry['next_prompt_estimate'] == RequestBudget().assess(small).telemetry['next_prompt_estimate']


@pytest.mark.parametrize('recovery,limit', [(False, 41886), (True, 57490)])
@pytest.mark.parametrize('extra', [0, 1])
def test_grammar_resource_boundary_cannot_borrow_a_small_measured_prompt_ratio(recovery, limit, extra):
    # These byte ceilings come from the OLD uncalibrated admission inequality
    # at context32768/output8192+reserve2048 or recovery output2048/reserve0.
    value = payload()
    if recovery: value['options']['num_predict'] = 2048
    budget = RequestBudget()
    budget.observe(prepared(value), {'prompt_eval_count': 10, 'eval_count': 1})
    value['format'] = {'type': 'string', 'enum': ['']}
    value['format']['enum'][0] = 'x' * (limit + extra - byte_count({'format': value['format']}))
    request = prepared(value)
    assert request.grammar_bytes == limit + extra
    assessment = budget.assess(request, recovery=recovery)
    assert assessment.telemetry['grammar_resource_limit_bytes'] == limit
    assert assessment.admitted is (extra == 0)
    assert assessment.telemetry['reason'] == (None if extra == 0 else 'grammar_resource_limit')
    assert assessment.telemetry['last_measured_prompt_tokens'] == 10
    assert assessment.telemetry['next_prompt_estimate'] < 1024


@pytest.mark.parametrize('mode', ['native', 'json'])
def test_image_heavy_input_stays_conservative_and_never_dispatches(mode):
    model = client(); model.json_tools = mode == 'json'
    seen = []
    model.request = lambda *args: seen.append(args)
    messages = [{'role': 'user', 'content': 'Inspect.', 'images': ['x' * 100000]}]
    assessment = model.context_assessment(messages, TOOLS)
    assert not assessment['admitted'] and assessment['telemetry']['estimate_exact'] is False
    with pytest.raises(ContextBudgetError): model.chat(messages, TOOLS)
    assert seen == [] and messages[0]['images'] == ['x' * 100000]


def test_actual_json_http_uses_exact_unchanged_wire_and_measured_prompt_basis():
    response = {'message': {'content': '{"answer":"Observed."}'}, 'prompt_eval_count': 1200, 'eval_count': 12}
    with http_provider(response) as (origin, received):
        model = LocalOllama(base_url=origin, thinking=False); model.json_tools = True
        messages = [{'role': 'user', 'content': 'Inspect the public page.'}]
        request = model.prepare_request(messages, TOOLS)
        assert model.chat(messages, TOOLS)['content'] == 'Observed.'
    assert len(received) == 1 and received[0] == ('/api/chat', json.dumps(request.payload).encode('utf-8'), request.payload)
    assert model.provider_usage.request_id == request.request_id
    assert model._budget().ratios[request.provider_id] == 1200 / request.prompt_input_bytes
    assert model.provider_usage.prompt_tokens == 1200 and model.provider_usage.output_tokens == 12


def test_downstream_format_mutation_rejects_before_http():
    class Changed(LocalOllama):
        def request(self, path, value=None):
            value = deepcopy(value); value['format']['description'] = 'Changed after admission.'
            return super().request(path, value)
    with http_provider({'message': {'content': 'unexpected'}}) as (origin, received):
        model = Changed(base_url=origin, thinking=False); model.json_tools = True
        with pytest.raises(ContextBudgetError) as caught:
            model.chat([{'role': 'user', 'content': 'Inspect.'}], TOOLS)
    assert received == [] and caught.value.assessment['telemetry']['reason'] == 'prepared_request_changed_downstream'


def test_actual_json_context_rejection_remains_typed_and_cannot_retry():
    response = {'error': {'n_prompt_tokens': 32951, 'n_ctx': 32768}}
    with http_provider(response, status=400) as (origin, received):
        model = LocalOllama(base_url=origin, thinking=False); model.json_tools = True
        messages = [{'role': 'user', 'content': 'Inspect.'}]
        with pytest.raises(ProviderContextRejection) as caught: model.chat(messages, TOOLS)
        with pytest.raises(ContextBudgetError): model.chat(messages, TOOLS)
    assert len(received) == 1
    assert caught.value.assessment['telemetry']['provider_rejection'] == {'requested_tokens': 32951, 'context_limit': 32768}
