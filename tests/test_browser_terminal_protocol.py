"""Opt-in terminal contract; scripted decisions are not autonomous success."""
from copy import deepcopy
import importlib
import json

import pytest

from ledger.browser import (BrowserAgent, ContextBudgetError, LocalOllama,
                            function_tool, json_tool_schema, parse_json_decision)


PROTOCOL = 'task_finish-v1'
DECISION = {'status': 'completed', 'summary': 'Observed the saved item. É + exact Unicode.'}
ACTION = function_tool('write_value', 'Save one literal test value',
                       {'value': {'type': 'string'}}, ['value'])


def call(name, arguments, ident='model-call'):
    return {'id': ident, 'function': {'name': name, 'arguments': deepcopy(arguments)}}


def turn(*calls, **extra):
    return {'role': 'assistant', 'content': '', 'tool_calls': list(calls), **extra}


class ScriptedModel:
    vision = False
    json_tools = False
    completion_protocol = 'legacy'
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
    def chat(self, messages, tools, **kwargs):
        self.requests.append((deepcopy(messages), deepcopy(tools), deepcopy(kwargs)))
        if not self.responses:
            raise AssertionError('Unexpected extra model request')
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return deepcopy(item)


class BrowserDouble:
    redact = staticmethod(lambda text: text)
    logins = None
    def __init__(self, tools=None):
        self.tools = deepcopy([ACTION] if tools is None else tools)
        self.effects, self.guards = [], []
        self.reply = {'text': 'Saved the exact test value.'}
        self.guard_error = None
    def before_tool_dispatch(self, name, arguments):
        self.guards.append((name, deepcopy(arguments)))
        if self.guard_error:
            raise self.guard_error
    def call(self, name, arguments):
        self.effects.append((name, deepcopy(arguments)))
        return deepcopy(self.reply)


def broker():
    return importlib.import_module('ledger.browser_terminal').TaskFinishBroker()


def assert_unfinished(agent):
    assert agent.completion_channel is None
    assert agent.terminal_decision is None
    assert agent.terminal_receipt is None
    assert agent.terminal_call is None


def test_legacy_default_text_final_is_unchanged():
    model = ScriptedModel({'role': 'assistant', 'content': 'Legacy observed answer.'})
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser)
    assert agent.ask('Read the item') == 'Legacy observed answer.'
    assert len(model.requests) == 1 and browser.effects == []
    assert [t['function']['name'] for t in model.requests[0][1]] == ['write_value']
    assert agent.messages[-1] == {'role': 'assistant', 'content': 'Legacy observed answer.'}


@pytest.mark.parametrize('value', [None, False, 1, '', 'task_finish', 'TASK_FINISH-V1', [], {}])
def test_invalid_completion_protocol_rejects_before_effects(value):
    model, browser = ScriptedModel(), BrowserDouble()
    with pytest.raises(ValueError, match='completion_protocol'):
        BrowserAgent(model, browser, completion_protocol=value)
    assert model.requests == browser.effects == browser.guards == []


def test_opt_in_disallows_automatic_completion_callback():
    model, browser = ScriptedModel(), BrowserDouble()
    with pytest.raises(ValueError):
        BrowserAgent(model, browser, completion_protocol=PROTOCOL,
                     check_complete=lambda: 'Pretend independently verified')
    assert model.requests == browser.effects == browser.guards == []


@pytest.mark.parametrize('status,summary', [
    ('completed', DECISION['summary']), ('blocked', 'Observed login blocker.'),
    ('incomplete', 'The remaining items are unsent.'), ('completed', '🦊' * 1024),
], ids=['completed-unicode', 'blocked', 'incomplete', 'summary-1024-codepoints'])
def test_sole_native_finish_preserves_call_receipt_and_stops_once(status, summary):
    args = {'status': status, 'summary': summary}
    raw = turn(call('task_finish', args, 'exact-finish-id'), thinking='Model-owned reasoning')
    model, browser = ScriptedModel(raw), BrowserDouble()
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Finish the declared work')) == args
    assert model.completion_protocol == PROTOCOL and len(model.requests) == 1
    assert [t['function']['name'] for t in model.requests[0][1]] == ['write_value', 'task_finish']
    assert browser.effects == [] and browser.guards == [('task_finish', args)]
    assert agent.messages[-2] == raw and agent.messages[-1]['role'] == 'tool'
    assert agent.messages[-1]['tool_name'] == 'task_finish'
    assert agent.messages[-1]['tool_call_id'] == 'exact-finish-id'
    receipt = json.loads(agent.messages[-1]['content'])
    assert receipt == {'protocol': PROTOCOL, 'tool': 'task_finish', 'decision': args}
    assert agent.completion_channel == 'task_finish'
    assert agent.terminal_decision == args and agent.terminal_receipt == receipt
    assert agent.terminal_call == raw['tool_calls'][0]
    assert sum(m['role'] == 'assistant' for m in agent.messages) == 1


INVALID_ARGUMENTS = [
    None, [], {}, {'status': 'completed'}, {'summary': 'x'},
    {'status': 'done', 'summary': 'x'}, {'status': True, 'summary': 'x'},
    {'status': 'completed', 'summary': None}, {'status': 'completed', 'summary': ''},
    {'status': 'completed', 'summary': ' \t\r\n'},
    {'status': 'completed', 'summary': '🦊' * 1025},
    {'status': 'completed', 'summary': 'x', 'extra': True},
    {'status': 'completed', 'summary': float('nan')},
    {'status': 'completed', 'summary': 'x', 'extra': float('inf')},
]


@pytest.mark.parametrize('arguments', INVALID_ARGUMENTS)
def test_broker_rejects_invalid_arguments_without_repair(arguments):
    item = broker()
    with pytest.raises((ValueError, TypeError)):
        item.call(arguments)


def test_broker_declaration_and_receipt_identity_are_not_forgeable():
    item = broker()
    declared = item.declaration()
    schema = declared['function']['parameters']
    assert declared['function']['name'] == 'task_finish'
    assert schema['required'] == ['status', 'summary'] and schema['additionalProperties'] is False
    assert schema['properties']['status']['enum'] == ['completed', 'blocked', 'incomplete']
    assert schema['properties']['summary']['minLength'] == 1
    assert schema['properties']['summary']['maxLength'] == 1024
    assert 'pattern' not in schema['properties']['summary']
    declared['function']['parameters']['properties']['summary']['maxLength'] = 999999
    assert item.declaration()['function']['parameters']['properties']['summary']['maxLength'] == 1024
    arguments = deepcopy(DECISION)
    receipt = item.call(arguments)
    arguments['summary'] = 'Changed after issuance'
    assert json.loads(receipt['text'])['decision'] == DECISION
    assert item.accepts(receipt, DECISION)
    assert not item.accepts(deepcopy(receipt), DECISION)
    assert not broker().accepts(receipt, DECISION)
    assert not item.accepts(receipt, arguments)
    receipt['text'] += ' '
    assert not item.accepts(receipt, DECISION)


def test_invalid_finish_is_a_counted_tool_error_then_valid_finish_works():
    invalid = {'status': 'completed', 'summary': ' '}
    first = turn(call('task_finish', invalid, 'invalid'))
    second = turn(call('task_finish', DECISION, 'valid'))
    model, browser = ScriptedModel(first, second), BrowserDouble()
    agent = BrowserAgent(model, browser, max_tools=2, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Finish when ready')) == DECISION
    tools = [m for m in agent.messages if m['role'] == 'tool']
    assert [m['tool_call_id'] for m in tools] == ['invalid', 'valid']
    assert tools[0]['content'].startswith('TOOL ERROR:')
    assert len(model.requests) == 2 and browser.effects == []


@pytest.mark.parametrize('names', [
    ['write_value', 'task_finish'], ['task_finish', 'write_value'],
    ['task_finish', 'task_finish'],
])
def test_every_mixed_terminal_batch_rejects_before_any_effect_and_retains_ids(names, monkeypatch):
    issued = []
    terminal = importlib.import_module('ledger.browser_terminal').TaskFinishBroker
    original = terminal.call
    def issue(self, arguments):
        issued.append(deepcopy(arguments))
        return original(self, arguments)
    monkeypatch.setattr(terminal, 'call', issue)
    args = lambda name: DECISION if name == 'task_finish' else {'value': 'must not be saved'}
    raw = turn(*(call(name, args(name), f'batched-{i}') for i, name in enumerate(names)))
    model = ScriptedModel(raw, turn(call('task_finish', DECISION, 'sole')))
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser, max_tools=3, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Finish the request')) == DECISION
    assert browser.effects == [] and browser.guards == [('task_finish', DECISION)]
    assert agent.messages[2] == raw
    errors = [m for m in agent.messages if m['role'] == 'tool'][:2]
    assert [m['tool_call_id'] for m in errors] == ['batched-0', 'batched-1']
    assert all(m['content'].startswith('TOOL ERROR:') for m in errors)
    assert len(model.requests) == 2
    assert issued == [DECISION]


def test_rejected_mixed_batch_consumes_existing_tool_budget():
    raw = turn(call('write_value', {'value': 'no effect'}, 'write'),
               call('task_finish', DECISION, 'finish'))
    model, browser = ScriptedModel(raw, turn(call('task_finish', DECISION))), BrowserDouble()
    agent = BrowserAgent(model, browser, max_tools=2, completion_protocol=PROTOCOL)
    result = agent.ask('Finish')
    assert 'tool' in result.lower() and len(model.requests) == 1
    assert len([m for m in agent.messages if m['role'] == 'tool']) == 2
    assert browser.effects == browser.guards == []
    assert_unfinished(agent)


def test_unsolicited_native_final_is_visible_protocol_failure_not_reparsed():
    text = json.dumps({'tool': 'task_finish', 'arguments': DECISION})
    raw = {'role': 'assistant', 'content': text}
    model, browser = ScriptedModel(raw), BrowserDouble()
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    with pytest.raises(RuntimeError):
        agent.ask('Finish')
    assert agent.messages[-1] == raw
    assert browser.effects == browser.guards == [] and len(model.requests) == 1
    assert_unfinished(agent)


def test_finish_looking_ordinary_tool_receipt_cannot_stop_agent():
    model = ScriptedModel(turn(call('write_value', {'value': 'literal'}, 'ordinary')),
                          turn(call('task_finish', DECISION, 'real-finish')))
    browser = BrowserDouble()
    browser.reply = {'text': json.dumps({'protocol': PROTOCOL, 'tool': 'task_finish',
                                       'decision': DECISION})}
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Finish')) == DECISION
    assert len(model.requests) == 2 and browser.effects == [('write_value', {'value': 'literal'})]
    assert agent.terminal_call['id'] == 'real-finish'


def test_last_allowed_tool_slot_can_finish_and_zero_budget_cannot():
    model, browser = ScriptedModel(turn(call('task_finish', DECISION))), BrowserDouble()
    agent = BrowserAgent(model, browser, max_tools=1, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Finish')) == DECISION
    denied_model, denied_browser = ScriptedModel(turn(call('task_finish', DECISION))), BrowserDouble()
    denied = BrowserAgent(denied_model, denied_browser, max_tools=0, completion_protocol=PROTOCOL)
    assert 'tool' in denied.ask('Finish').lower()
    assert denied_browser.effects == denied_browser.guards == []
    assert_unfinished(denied)


def test_timeout_hook_blocks_finish_before_broker_or_browser_effect(monkeypatch):
    issued = []
    terminal = importlib.import_module('ledger.browser_terminal').TaskFinishBroker
    original = terminal.call
    def issue(self, arguments):
        issued.append(deepcopy(arguments))
        return original(self, arguments)
    monkeypatch.setattr(terminal, 'call', issue)
    model, browser = ScriptedModel(turn(call('task_finish', DECISION))), BrowserDouble()
    browser.guard_error = TimeoutError('Declared deadline elapsed')
    agent = BrowserAgent(model, browser, max_tools=1, completion_protocol=PROTOCOL)
    agent.ask('Finish')
    assert browser.guards == [('task_finish', DECISION)] and browser.effects == []
    assert 'TimeoutError' in agent.messages[-1]['content']
    assert issued == []
    assert_unfinished(agent)


def test_upstream_token_rejection_cannot_become_finish():
    model = ScriptedModel(ContextBudgetError({'state': 'insufficient', 'admitted': False}))
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert 'incomplete' in agent.ask('Finish').lower()
    assert browser.effects == browser.guards == []
    assert_unfinished(agent)


def test_required_reader_empty_menu_cannot_be_bypassed_by_finish():
    model, browser = ScriptedModel(), BrowserDouble()
    browser.context_tools = lambda: []
    browser.context_readback_required = lambda: True
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert 'readback' in agent.ask('Finish').lower()
    assert model.requests == browser.effects == browser.guards == []
    assert_unfinished(agent)


def test_legitimate_empty_normal_menu_can_offer_finish_alone():
    model, browser = ScriptedModel(turn(call('task_finish', DECISION))), BrowserDouble([])
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Finish')) == DECISION
    assert [t['function']['name'] for t in model.requests[0][1]] == ['task_finish']
    assert browser.effects == []


def test_opt_in_duplicate_terminal_name_rejects_and_legacy_remains_ordinary():
    terminal_named = function_tool('task_finish', 'An ordinary legacy tool', {}, [])
    model, browser = ScriptedModel(), BrowserDouble([terminal_named])
    with pytest.raises(ValueError):
        BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert model.requests == browser.effects == browser.guards == []
    legacy_model = ScriptedModel(turn(call('task_finish', {}, 'ordinary-legacy')),
                                 {'role': 'assistant', 'content': 'Legacy answer'})
    legacy_browser = BrowserDouble([terminal_named])
    assert BrowserAgent(legacy_model, legacy_browser).ask('Use the tool') == 'Legacy answer'
    assert legacy_browser.effects == [('task_finish', {})]


def test_JSON_terminal_mode_requires_registered_finish_and_omits_answer_branch():
    declared = broker().declaration()
    tools = [ACTION, declared]
    schema = json_tool_schema(tools, completion_protocol=PROTOCOL)
    assert set(schema) == {'oneOf'} and len(schema['oneOf']) == 2
    assert [b['properties']['tool']['enum'] for b in schema['oneOf']] == [
        ['write_value'], ['task_finish']]
    assert all(b['required'] == ['tool', 'arguments'] and b['additionalProperties'] is False
               for b in schema['oneOf'])
    assert schema['oneOf'][1]['properties']['arguments'] == declared['function']['parameters']
    envelope = {'tool': 'task_finish', 'arguments': DECISION}
    assert parse_json_decision(envelope, tools, completion_protocol=PROTOCOL) == envelope
    with pytest.raises((ValueError, RuntimeError)):
        parse_json_decision({'answer': 'I will act later'}, tools, completion_protocol=PROTOCOL)
    with pytest.raises(ValueError):
        json_tool_schema([ACTION], completion_protocol=PROTOCOL)
    assert json_tool_schema(tools) == json_tool_schema(tools, completion_protocol='legacy')
    assert parse_json_decision({'answer': 'Legacy answer'}, tools) == {'answer': 'Legacy answer'}
    legacy = LocalOllama._json_protocol(tools)
    selected = LocalOllama._json_protocol(tools, completion_protocol=PROTOCOL)
    assert 'When finished, reply {"answer":' in legacy
    assert 'task_finish' in selected and 'reply {"answer":' not in selected


@pytest.mark.parametrize('arguments', [
    {'status': 'done', 'summary': 'x'}, {'status': 'completed', 'summary': ' \t'},
    {'status': 'completed', 'summary': '🦊' * 1025},
    {'status': 'completed', 'summary': 'x', 'extra': False},
    {'status': 'completed', 'summary': float('nan')},
    {'status': True, 'summary': 'x'}, {},
], ids=['bad-status', 'nonblank-semantic', 'overbound-codepoints', 'extra-key',
        'nonfinite', 'bool-status', 'missing-required'])
def test_JSON_terminal_parser_rejects_same_native_invalid_arguments(arguments):
    with pytest.raises((ValueError, RuntimeError)):
        parse_json_decision({'tool': 'task_finish', 'arguments': arguments},
                            [ACTION, broker().declaration()], completion_protocol=PROTOCOL)


def test_JSON_parser_accepts_exact_Unicode_summary_bound_without_truncation():
    args = {'status': 'incomplete', 'summary': '🦊' * 1024}
    decision = {'tool': 'task_finish', 'arguments': args}
    assert parse_json_decision(decision, [broker().declaration()], completion_protocol=PROTOCOL) == decision
    assert len(decision['arguments']['summary'].encode('utf-8')) == 4096


def test_finish_is_appended_after_caller_binding_without_widening_tools():
    browser = BrowserDouble()
    original = deepcopy(browser.tools)
    bound_inputs = []
    def bind(tools):
        bound_inputs.append(deepcopy(tools))
        assert [t['function']['name'] for t in tools] == ['write_value']
        narrowed = deepcopy(tools)
        narrowed[0]['function']['parameters']['properties']['value']['enum'] = ['only-observed-value']
        return narrowed
    browser.bind_context_tools = bind
    model = ScriptedModel(turn(call('task_finish', DECISION)))
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Finish')) == DECISION
    actual = model.requests[0][1]
    assert actual[0]['function']['parameters']['properties']['value']['enum'] == ['only-observed-value']
    assert actual[1]['function']['name'] == 'task_finish'
    assert bound_inputs == [original] and browser.tools == original


def test_empty_recovery_menu_cannot_gain_finish_as_escape():
    model, browser = ScriptedModel(), BrowserDouble([])
    assessments, pressure = [], []
    def assess(messages, tools, *, recovery=False):
        assessments.append((recovery, deepcopy(tools)))
        return {'state': 'normal' if recovery else 'recovery', 'admitted': recovery}
    model.context_assessment = assess
    browser.set_provider_context_pressure = lambda value: pressure.append(value)
    browser.context_tools = lambda: []
    browser.context_readback_required = lambda: False
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert 'incomplete' in agent.ask('Finish').lower()
    assert pressure == [True] and model.requests == browser.effects == browser.guards == []
    assert [t['function']['name'] for t in assessments[0][1]] == ['task_finish']
    assert_unfinished(agent)


def test_character_budget_is_checked_before_terminal_generation():
    model, browser = ScriptedModel(), BrowserDouble()
    agent = BrowserAgent(model, browser, context_chars=1, completion_protocol=PROTOCOL)
    assert 'context limit' in agent.ask('Finish').lower()
    assert model.requests == browser.effects == browser.guards == []
    assert_unfinished(agent)


def test_new_ask_resets_old_terminal_fields_before_protocol_failure():
    raw = {'role': 'assistant', 'content': 'A new unsolicited textual report'}
    model = ScriptedModel(turn(call('task_finish', DECISION, 'first-task')), raw)
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('First task')) == DECISION
    with pytest.raises(RuntimeError):
        agent.ask('Second task')
    assert agent.messages[-1] == raw and len(model.requests) == 2
    assert_unfinished(agent)


def test_unissued_own_broker_result_cannot_be_accepted(monkeypatch):
    terminal = importlib.import_module('ledger.browser_terminal').TaskFinishBroker
    forged = {'text': json.dumps({'protocol': PROTOCOL, 'tool': 'task_finish', 'decision': DECISION})}
    monkeypatch.setattr(terminal, 'call', lambda self, arguments: deepcopy(forged))
    model, browser = ScriptedModel(turn(call('task_finish', DECISION))), BrowserDouble()
    agent = BrowserAgent(model, browser, max_tools=1, completion_protocol=PROTOCOL)
    result = agent.ask('Finish')
    assert 'tool' in result.lower() and agent.messages[-1]['content'].startswith('TOOL ERROR:')
    assert browser.effects == []
    assert_unfinished(agent)


def test_legacy_automatic_callback_behavior_remains_unchanged():
    model = ScriptedModel(turn(call('write_value', {'value': 'legacy'}, 'legacy-write')))
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser, check_complete=lambda: 'Legacy callback evidence')
    assert agent.ask('Legacy task') == 'Verified completion: Legacy callback evidence'
    assert browser.effects == [('write_value', {'value': 'legacy'})] and len(model.requests) == 1


@pytest.fixture
def terminal_http_provider():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    state = {'requests': [], 'responses': [], 'length_stop': False, 'native_parser_failure': False}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            state['requests'].append((self.path, deepcopy(payload)))
            status = 200
            if self.path == '/api/show':
                response = {'details': {'format': 'gguf'}, 'capabilities': ['tools']}
            elif state['native_parser_failure'] and 'tools' in payload:
                status, response = 500, {'error': 'invalid tool call arguments'}
            else:
                finished = any(m['role'] == 'tool' for m in payload['messages'])
                name = 'task_finish' if finished else 'write_value'
                args = DECISION if finished else {'value': 'É + exact observed value'}
                if state['length_stop']:
                    content = '{"tool":"task_finish","arguments":{"status":"completed","summary":"unfinished'
                    response = {'done': True, 'done_reason': 'length', 'prompt_eval_count': 7120,
                                'eval_count': 8192, 'message': {'role': 'assistant', 'content': content}}
                else:
                    if 'format' in payload:
                        message = {'role': 'assistant', 'content': json.dumps(
                            {'tool': name, 'arguments': args}, ensure_ascii=False)}
                    else:
                        message = turn(call(name, args, 'native-finish' if finished else 'native-action'))
                    response = {'done': True, 'done_reason': 'stop', 'prompt_eval_count': 100,
                                'eval_count': 11, 'message': message}
            state['responses'].append((self.path, deepcopy(response)))
            body = json.dumps(response, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}', state
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


@pytest.mark.parametrize('json_mode', [False, True], ids=['native', 'JSON'])
def test_real_LocalOllama_terminal_flow_preserves_wire_raw_history_and_no_extra_request(
        terminal_http_provider, json_mode):
    origin, state = terminal_http_provider
    model = LocalOllama(base_url=origin, thinking=False)
    model.json_tools = json_mode
    model.preflight()
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Save the literal observed value, then report')) == DECISION
    requests = [p for path, p in state['requests'] if path == '/api/chat']
    responses = [p for path, p in state['responses'] if path == '/api/chat']
    assert len(requests) == len(responses) == 2
    assert browser.effects == [('write_value', {'value': 'É + exact observed value'})]
    assert browser.guards == [('write_value', {'value': 'É + exact observed value'}),
                              ('task_finish', DECISION)]
    assert agent.completion_channel == 'task_finish' and agent.terminal_decision == DECISION
    assert agent.messages[-1]['role'] == 'tool'
    assert json.loads(agent.messages[-1]['content']) == agent.terminal_receipt
    for payload in requests:
        assert payload['options'] == {'temperature': 0.7, 'top_p': 0.8, 'top_k': 20,
                                      'min_p': 0, 'num_ctx': 32768, 'num_predict': 8192}
        if json_mode:
            assert 'tools' not in payload and len(payload['format']['oneOf']) == 2
            assert [b['properties']['tool']['enum'] for b in payload['format']['oneOf']] == [
                ['write_value'], ['task_finish']]
        else:
            assert 'format' not in payload
            assert [t['function']['name'] for t in payload['tools']] == ['write_value', 'task_finish']
    if json_mode:
        raw = responses[-1]['message']['content']
        assert agent.messages[-2]['_ledger_json_content'] == raw
        assert json.loads(raw) == {'tool': 'task_finish', 'arguments': DECISION}
        assert 'tool_call_id' not in agent.messages[-1]
    else:
        assert agent.messages[-2] == responses[-1]['message']
        assert agent.messages[-1]['tool_call_id'] == agent.terminal_call['id'] == 'native-finish'


def test_provider8192_length_malformed_raw_never_decodes_dispatches_or_finishes(terminal_http_provider):
    origin, state = terminal_http_provider
    state['length_stop'] = True
    model = LocalOllama(base_url=origin, thinking=False)
    model.json_tools = True
    model.preflight()
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    # A cut JSON decision goes back to the model (small25); three in a row pause resumably.
    agent.ask('Report observed results')
    assert agent.paused and agent.pause_reason == 'invalid_decision' and agent.terminal_decision is None
    responses = [p for path, p in state['responses'] if path == '/api/chat']
    assert len(responses) == 3 and all(r['done_reason'] == 'length' for r in responses)
    with pytest.raises(json.JSONDecodeError):
        json.loads(responses[0]['message']['content'])
    assert model.provider_usage.prompt_tokens == 7120 and model.provider_usage.output_tokens == 8192
    assert not any(m['role'] in ('assistant', 'tool') for m in agent.messages)
    assert browser.effects == browser.guards == []
    assert_unfinished(agent)


def test_redacted_broker_receipt_cannot_be_accepted_or_leak_raw_result():
    model, browser = ScriptedModel(turn(call('task_finish', DECISION, 'redacted'))), BrowserDouble()
    browser.redact = lambda text: text.replace(PROTOCOL, '[MASK]')
    agent = BrowserAgent(model, browser, max_tools=1, completion_protocol=PROTOCOL)
    agent.ask('Finish')
    assert_unfinished(agent)
    assert agent.messages[-1]['role'] == 'tool'
    assert agent.messages[-1]['content'].startswith('TOOL ERROR:')
    assert PROTOCOL not in agent.messages[-1]['content']
    assert agent.terminal_events and agent.terminal_events[-1]['accepted'] is False
    assert all(PROTOCOL not in event['result']['text'] for event in agent.terminal_events)
    assert browser.effects == [] and len(model.requests) == 1


@pytest.mark.parametrize('bad_first,malformed', [
    (True, {'id': 'malformed-id', 'function': None}),
    (False, {'id': 'malformed-id', 'function': None}),
    (True, 17),
], ids=['bad-function-first', 'finish-first', 'nondict-call'])
def test_malformed_mixed_finish_batch_still_records_all_errors_and_no_effect(bad_first, malformed):
    finish = call('task_finish', DECISION, 'finish-id')
    items = [malformed, finish] if bad_first else [finish, malformed]
    model, browser = ScriptedModel(turn(*items)), BrowserDouble()
    agent = BrowserAgent(model, browser, max_tools=2, completion_protocol=PROTOCOL)
    result = agent.ask('Finish')
    assert 'tool' in result.lower() and len(model.requests) == 1
    assert browser.effects == browser.guards == []
    errors = [m for m in agent.messages if m['role'] == 'tool']
    assert len(errors) == 2 and all(m['content'].startswith('TOOL ERROR:') for m in errors)
    assert [m.get('tool_call_id') for m in errors] == [
        item.get('id') if isinstance(item, dict) else None for item in items]
    assert agent.messages[2]['tool_calls'] == items
    assert agent.terminal_events and all(not event['accepted'] for event in agent.terminal_events)
    assert_unfinished(agent)


def test_sequential_agents_rebind_shared_provider_mode_per_ask_and_clear():
    modes = []
    class SharedModel(ScriptedModel):
        def chat(self, messages, tools, **kwargs):
            modes.append(self.completion_protocol)
            return super().chat(messages, tools, **kwargs)
    model = SharedModel(turn(call('task_finish', DECISION)),
                        {'role': 'assistant', 'content': 'Legacy observed answer'})
    selected = BrowserAgent(model, BrowserDouble(), completion_protocol=PROTOCOL)
    legacy = BrowserAgent(model, BrowserDouble())
    assert json.loads(selected.ask('Explicit terminal task')) == DECISION
    assert legacy.ask('Legacy task') == 'Legacy observed answer'
    assert modes == [PROTOCOL, 'legacy']
    assert len(model.requests) == 2
    selected.clear()
    assert model.completion_protocol == PROTOCOL
    assert_unfinished(selected)


@pytest.mark.parametrize('projection', ['raw', 'bound'])
def test_saved_full_MCP_menu_with_terminal_protocol_keeps_normal_initial_admission(
        tmp_path, monkeypatch, projection):
    """New admission criterion; no preflight/request/model/browser execution."""
    from pathlib import Path
    from types import SimpleNamespace
    from ledger.browser import Browser
    fixture = json.loads((Path(__file__).parent / 'fixtures/browser/first-json-menu-17.json')
                         .read_text(encoding='utf-8'))
    model = LocalOllama(thinking=False)
    model.json_tools = True
    monkeypatch.setattr(model, 'request', lambda *a, **k: pytest.fail('Offline preparation contacted provider'))
    if projection == 'bound':
        browser = Browser.__new__(Browser)
        browser.logins = None
        browser._credential_mode = False
        browser._work = None
        browser._work_scope = 'terminal-admission-only'
        browser._work_observations = browser._work_observation_chars = 0
        browser.data = SimpleNamespace(output=tmp_path)
        browser.tools = deepcopy(fixture['tools'])
        browser.set_context_usage(0, 120000)
    else:
        browser = BrowserDouble(fixture['tools'])
    reached = []
    class OfflineNormalDispatch(RuntimeError): pass
    def chat(messages, tools, **kwargs):
        reached.append((deepcopy(messages), deepcopy(tools), kwargs,
                        model.prepare_request(messages, tools)))
        raise OfflineNormalDispatch('Admitted; actual dispatch intentionally absent')
    monkeypatch.setattr(model, 'chat', chat)
    agent = BrowserAgent(model, browser, max_tools=160, context_chars=120000,
                         completion_protocol=PROTOCOL)
    try:
        with pytest.raises(OfflineNormalDispatch):
            agent.ask(fixture['prompt'])
    finally:
        if projection == 'bound' and browser._work is not None:
            browser.work.close()
    assert len(reached) == 1
    messages, tools, kwargs, prepared = reached[0]
    assert kwargs == {}  # Normal first admission, not checkpoint recovery.
    assert messages[1] == {'role': 'user', 'content': fixture['prompt']}
    assert len(fixture['tools']) == 28 and len(tools) == 29
    assert [t['function']['name'] for t in tools] == [
        t['function']['name'] for t in fixture['tools']] + ['task_finish']
    assert prepared.output_limit == 8192 and prepared.context_limit == 32768
    assert prepared.mode == 'json' and len(prepared.payload['format']['oneOf']) == 29
    assert all('tool' in b['properties'] for b in prepared.payload['format']['oneOf'])
    assessment = model.context_assessment(messages, tools)
    assert assessment['state'] == 'normal' and assessment['admitted'] is True
    telemetry = assessment['telemetry']
    assert telemetry['output_reserve'] == 8192 and telemetry['recovery_reserve'] == 2048
    assert telemetry['context_limit'] == 32768 and telemetry['recovery_attempt_limit'] == 3
    assert telemetry['last_measured_prompt_tokens'] is None and telemetry['estimate_exact'] is False
    assert telemetry['next_prompt_estimate'] + telemetry['uncertainty_tokens'] + 8192 + 2048 <= 32768
    assert telemetry['grammar_bytes'] <= telemetry['grammar_resource_limit_bytes']
    assert list(tmp_path.rglob('*')) == []
    assert_unfinished(agent)


def test_native_parser500_fallback_retains_terminal_only_JSON_contract(terminal_http_provider):
    origin, state = terminal_http_provider
    state['native_parser_failure'] = True
    model = LocalOllama(base_url=origin, thinking=False)
    model.preflight()
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Save the literal observed value, then finish')) == DECISION
    requests = [p for path, p in state['requests'] if path == '/api/chat']
    assert len(requests) == 3 and 'tools' in requests[0]
    assert model.json_tools is True and model.completion_protocol == PROTOCOL
    for payload in requests[1:]:
        assert 'tools' not in payload
        assert [b['properties']['tool']['enum'] for b in payload['format']['oneOf']] == [
            ['write_value'], ['task_finish']]
        assert all('answer' not in b['properties'] for b in payload['format']['oneOf'])
    assert browser.effects == [('write_value', {'value': 'É + exact observed value'})]
    assert agent.completion_channel == 'task_finish'


@pytest.mark.parametrize('recovery', [False, True], ids=['normal', 'recovery'])
@pytest.mark.parametrize('malformed', [{'id': 'sole-malformed', 'function': None}, 17],
                         ids=['bad-function', 'nondict-call'])
def test_sole_malformed_native_call_keeps_error_receipt_in_normal_and_recovery(recovery, malformed):
    raw = turn(malformed)
    model, browser = ScriptedModel(raw), BrowserDouble()
    batch_permissions = []
    if recovery:
        model.context_assessment = lambda messages, tools, recovery=False: {
            'state': 'normal' if recovery else 'recovery', 'admitted': recovery}
        browser.set_provider_context_pressure = lambda value: None
        browser.set_provider_recovery_batch = lambda allowed: batch_permissions.append(allowed)
    agent = BrowserAgent(model, browser, max_tools=1, completion_protocol=PROTOCOL)
    result = agent.ask('Handle this request')
    assert 'tool' in result.lower() and len(model.requests) == 1
    assert browser.effects == browser.guards == []
    assert agent.messages[2] == raw
    errors = [m for m in agent.messages if m['role'] == 'tool']
    assert len(errors) == 1 and errors[0]['content'].startswith('TOOL ERROR:')
    assert errors[0].get('tool_call_id') == (malformed.get('id') if isinstance(malformed, dict) else None)
    if recovery:
        assert batch_permissions == [False]
    assert_unfinished(agent)


@pytest.mark.parametrize('encoded', [
    '{"status":"completed","summary":"first","summary":"second"}',
    '{"status":"completed","summary":NaN}',
], ids=['duplicate-JSON-key', 'nonfinite-JSON-constant'])
def test_invalid_encoded_native_finish_arguments_reject_before_dispatch_hook(encoded):
    first = turn({'id': 'encoded-invalid', 'function': {'name': 'task_finish', 'arguments': encoded}})
    model = ScriptedModel(first, turn(call('task_finish', DECISION, 'valid-after-error')))
    browser = BrowserDouble()
    agent = BrowserAgent(model, browser, max_tools=2, completion_protocol=PROTOCOL)
    assert json.loads(agent.ask('Finish')) == DECISION
    assert agent.messages[2] == first
    assert agent.messages[3]['content'].startswith('TOOL ERROR:')
    assert agent.messages[3]['tool_call_id'] == 'encoded-invalid'
    assert browser.effects == [] and browser.guards == [('task_finish', DECISION)]
    assert len(model.requests) == 2
