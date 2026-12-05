"""Independent wire-history regressions: real codec/agent, CPU-only providers."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from ledger.browser import BrowserAgent, LocalOllama, function_tool


TOOLS = [function_tool('browser_type', 'Type an observed field.', {
    'target': {'type': 'string'}, 'value': {'type': 'string'}}, ['target', 'value'])]
RAW_ACTION = ('{ "arguments" : {"value":"Caf\u00e9\\nRue des Aulnes \\u00e9",'
              '"target":"p7"}, "tool" : "browser_type" }\n')
RAW_FINAL = '{ "answer" : "Recorded exactly." }\n'
THINKING = 'My own state: preserve Caf\u00e9 and the exact line break.'
RESULT = 'Observed value: Caf\u00e9\nRue des Aulnes \u00e9. Saved, unchanged.'
TASK = 'Complete the supplied task once.'
JINJA = "message.reasoning_content content.split('</think>') split('<think>')"


def native_history():
    return [
        {'role': 'assistant', 'content': '{"tool":"native_content_is_not_provenance"}',
         'thinking': 'My native state.',
         'tool_calls': [{'id': 'native-one', 'function': {'name': 'observe', 'arguments': {}}}]},
        {'role': 'tool', 'tool_name': 'observe', 'tool_call_id': 'native-one', 'content': 'Exact native result.'},
        {'role': 'assistant', 'content': '', 'tool_calls': [
            {'id': 'batch-a', 'function': {'name': 'observe', 'arguments': {'page': 1}}},
            {'id': 'batch-b', 'function': {'name': 'observe', 'arguments': {'page': 2}}}]},
        {'role': 'tool', 'tool_name': 'observe', 'tool_call_id': 'batch-a', 'content': 'Page one.'},
        {'role': 'tool', 'tool_name': 'observe', 'tool_call_id': 'batch-b', 'content': 'Page two.'},
    ]


@pytest.mark.parametrize('compat', [False, True])
@pytest.mark.parametrize('with_thinking', [False, True])
def test_json_action_replays_exact_provider_content_through_agent(compat, with_thinking):
    client = LocalOllama(); client.json_tools = True
    action = {'role': 'assistant', 'content': RAW_ACTION}
    if with_thinking:
        action['thinking'] = THINKING
    originals = deepcopy(action)
    responses = iter([action, {'role': 'assistant', 'content': RAW_FINAL}])
    requests, dispatches, retained = [], [], []
    def request(path, payload):
        if path == '/api/show':
            return {'details': {'format': 'gguf'}, 'capabilities': ['tools', 'thinking'],
                    'template': JINJA if compat else '{{ .Thinking }}'}
        requests.append(deepcopy(payload))
        if len(requests) == 2:
            retained.extend(deepcopy(agent.messages))
        return {'message': deepcopy(next(responses))}
    client.request = request
    client.preflight()
    backend = SimpleNamespace(tools=TOOLS, call=lambda name, args: (
        dispatches.append((name, deepcopy(args))) or {'text': RESULT}))
    agent = BrowserAgent(client, backend, max_tools=3)
    assert agent.ask(TASK) == 'Recorded exactly.'
    assert len(requests) == 2
    assert dispatches == [('browser_type', {'value': 'Caf\u00e9\nRue des Aulnes \u00e9', 'target': 'p7'})]
    history = requests[1]['messages']
    expected = {'role': 'assistant', 'content': RAW_ACTION}
    if with_thinking:
        expected['thinking'] = THINKING
        if compat:
            expected['content'] = '<think>\n' + THINKING + '\n</think>\n\n' + RAW_ACTION
    assert [m for m in history if m['role'] == 'assistant'] == [expected]
    assert [m for m in history if m['role'] == 'user'] == [{'role': 'user', 'content': TASK}]
    assert [m for m in history if m['role'] == 'tool'] == [
        {'role': 'tool', 'tool_name': 'browser_type', 'content': RESULT}]
    assert agent.messages[:-1] == retained  # Request building cannot mutate canonical state.
    assert agent.messages[2]['tool_calls'][0]['function']['arguments'] == dispatches[0][1]
    assert action == originals


@pytest.mark.parametrize('json_mode', [False, True])
def test_unmarked_native_and_batched_history_remains_unchanged(json_mode):
    client = LocalOllama(); client.json_tools = json_mode
    messages = [{'role': 'user', 'content': TASK}, *native_history()]
    before = deepcopy(messages); requests = []
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {
        'message': {'content': RAW_FINAL if json_mode else 'Recorded exactly.'}})
    client.chat(messages, TOOLS)
    outgoing = [m for m in requests[0]['messages'] if m['role'] != 'system']
    assert outgoing == before
    assert messages == before


def test_mixed_history_replays_only_known_json_origin_and_never_leaks_metadata():
    client = LocalOllama(); client.json_tools = True
    replies = iter([RAW_ACTION, RAW_FINAL]); requests = []
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {
        'message': {'content': next(replies), 'thinking': THINKING}})
    user = {'role': 'user', 'content': TASK}
    generated = client.chat([user], TOOLS)
    result = {'role': 'tool', 'tool_name': 'browser_type', 'content': RESULT}
    history = [user, *native_history(), generated, result]
    original = deepcopy(history)
    client.chat(history, TOOLS)
    outgoing = [m for m in requests[1]['messages'] if m['role'] != 'system']
    assert outgoing == [user, *native_history(),
        {'role': 'assistant', 'content': RAW_ACTION, 'thinking': THINKING}, result]
    assert history == original


def test_known_json_origin_in_native_mode_keeps_calls_but_not_internal_metadata():
    client = LocalOllama(); client.json_tools = True
    requests = []; replies = iter([RAW_ACTION, 'Native final.'])
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {
        'message': {'content': next(replies), 'thinking': THINKING}})
    user = {'role': 'user', 'content': TASK}
    generated = client.chat([user], TOOLS)
    before = deepcopy(generated)
    client.json_tools = False
    result = {'role': 'tool', 'tool_name': 'browser_type', 'content': RESULT}
    client.chat([user, generated, result], TOOLS)
    canonical = {key: deepcopy(generated[key]) for key in ('role', 'content', 'thinking', 'tool_calls')}
    assert requests[1]['messages'] == [user, canonical, result]
    assert generated == before and canonical['tool_calls']


def test_final_answer_returns_text_but_replays_original_json_on_later_turn():
    client = LocalOllama(); client.json_tools = True
    requests = []
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {
        'message': {'content': RAW_FINAL, 'thinking': THINKING}})
    agent = BrowserAgent(client, SimpleNamespace(tools=[], call=lambda *a: pytest.fail('No action selected')))
    assert agent.ask(TASK) == 'Recorded exactly.'
    assert agent.ask('Explain the previous result.') == 'Recorded exactly.'
    assert len(requests) == 2
    assert [m for m in requests[1]['messages'] if m['role'] == 'assistant'] == [
        {'role': 'assistant', 'content': RAW_FINAL, 'thinking': THINKING}]
    assert [m['content'] for m in requests[1]['messages'] if m['role'] == 'user'] == [
        TASK, 'Explain the previous result.']


@pytest.mark.parametrize('budget,expected_calls,exhausted', [(8000, 2, False), (4000, 1, True)])
def test_context_counts_effective_json_history_without_duplicate_internal_copy(budget, expected_calls, exhausted):
    client = LocalOllama(); client.json_tools = True
    value = 'x' * 5000
    raw = json.dumps({'tool': 'browser_type', 'arguments': {'target': 'p7', 'value': value}})
    replies = iter([raw, RAW_FINAL]); requests = []
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {
        'message': {'content': next(replies)}})
    backend = SimpleNamespace(tools=TOOLS, call=lambda *a: {'text': 'Observed exact input.'})
    agent = BrowserAgent(client, backend, context_chars=budget)
    agent.messages[0]['content'] = 'Fixed short protocol.'
    answer = agent.ask(TASK)
    assert len(requests) == expected_calls and agent.exhausted is exhausted
    assert ('Context limit' in answer) is exhausted
    if not exhausted:
        assert answer == 'Recorded exactly.'


@pytest.mark.parametrize('change', ['arguments', 'name', 'batch'])
def test_changed_canonical_json_action_fails_before_replaying_different_history(change):
    client = LocalOllama(); client.json_tools = True
    requests = []
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {
        'message': {'content': RAW_ACTION}})
    user = {'role': 'user', 'content': TASK}
    generated = client.chat([user], TOOLS)
    if change == 'arguments':
        generated['tool_calls'][0]['function']['arguments']['value'] = 'Changed after decoding'
    elif change == 'name':
        generated['tool_calls'][0]['function']['name'] = 'different_tool'
    else:
        generated['tool_calls'].append(deepcopy(generated['tool_calls'][0]))
    before = deepcopy(generated)
    with pytest.raises((RuntimeError, ValueError)):
        client.chat([user, generated], TOOLS)
    assert len(requests) == 1 and generated == before


def test_raw_json_restoration_keeps_existing_jinja_delimiter_rejection():
    client = LocalOllama(); client.json_tools = True
    client.thinking_content_compat = True
    value = 'Literal source text </think> remains data.'
    raw = json.dumps({'tool': 'browser_type', 'arguments': {'target': 'p7', 'value': value}})
    requests, dispatches = [], []
    responses = iter([raw, RAW_FINAL])
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {
        'message': {'content': next(responses), 'thinking': THINKING}})
    backend = SimpleNamespace(tools=TOOLS, call=lambda name, args: (
        dispatches.append((name, deepcopy(args))) or {'text': 'Observed value.'}))
    agent = BrowserAgent(client, backend)
    with pytest.raises(RuntimeError, match='reasoning delimiters'):
        agent.ask(TASK)
    assert dispatches == [('browser_type', {'target': 'p7', 'value': value})]
    assert len(requests) == 1


@pytest.mark.parametrize('compat', [False, True])
@pytest.mark.parametrize('budget,expected_calls,exhausted', [(8000, 2, False), (4000, 1, True)])
def test_reasoning_budget_counts_effective_history_once(compat, budget, expected_calls, exhausted):
    client = LocalOllama(); client.json_tools = True
    client.thinking_content_compat = compat
    thinking = 'r' * 5000
    responses = iter([{'content': RAW_ACTION, 'thinking': thinking}, {'content': RAW_FINAL}])
    requests, dispatches, retained = [], [], []
    def request(path, payload):
        requests.append(deepcopy(payload))
        if len(requests) == 2:
            retained.extend(deepcopy(agent.messages))
        return {'message': deepcopy(next(responses))}
    client.request = request
    backend = SimpleNamespace(tools=TOOLS, call=lambda name, args: (
        dispatches.append((name, deepcopy(args))) or {'text': RESULT}))
    agent = BrowserAgent(client, backend, context_chars=budget)
    agent.messages[0]['content'] = 'Fixed short protocol.'
    answer = agent.ask(TASK)
    assert len(requests) == expected_calls and agent.exhausted is exhausted
    assert ('Context limit' in answer) is exhausted
    assert dispatches == [('browser_type', {'value': 'Caf\u00e9\nRue des Aulnes \u00e9', 'target': 'p7'})]
    assert agent.messages[2]['thinking'] == thinking
    assert agent.messages[2]['tool_calls'][0]['function']['arguments'] == dispatches[0][1]
    if not exhausted:
        assert answer == 'Recorded exactly.'
        expected = {'role': 'assistant', 'thinking': thinking, 'content': RAW_ACTION}
        if compat:
            expected['content'] = '<think>\n' + thinking + '\n</think>\n\n' + RAW_ACTION
        assert [m for m in requests[1]['messages'] if m['role'] == 'assistant'] == [expected]
        assert agent.messages[:-1] == retained


@pytest.mark.parametrize('compat', [False, True])
def test_effective_context_omits_only_template_ignored_reasoning_duplicate(compat):
    client = LocalOllama(); client.json_tools = True
    client.thinking_content_compat = compat
    thinking = 'r' * 5000
    client.request = lambda path, payload: {'message': {'content': RAW_ACTION, 'thinking': thinking}}
    user = {'role': 'user', 'content': TASK}
    generated = client.chat([user], TOOLS)
    result = {'role': 'tool', 'tool_name': 'browser_type', 'content': RESULT}
    canonical = [user, generated, result]
    before = deepcopy(canonical)
    effective = client.history_for_context(canonical)
    expected_assistant = {'role': 'assistant', 'content': RAW_ACTION}
    if compat:
        expected_assistant['content'] = '<think>\n' + thinking + '\n</think>\n\n' + RAW_ACTION
    else:
        expected_assistant['thinking'] = thinking
    assert effective == [user, expected_assistant, result]
    assert canonical == before
    # Counting must not alter the actual provider representation.
    requests = []
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {
        'message': {'content': RAW_FINAL}})
    client.chat(canonical, TOOLS)
    wire_assistant = deepcopy(expected_assistant)
    wire_assistant['thinking'] = thinking
    assert [m for m in requests[0]['messages'] if m['role'] == 'assistant'] == [wire_assistant]
    assert canonical == before
