"""Transport invariants from Ollama's full-message loop and observed faults."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from ledger.browser import BrowserAgent, LocalOllama, function_tool


def test_native_model_owned_state_survives_tool_turn_and_final_answer():
    generated = {'role': 'assistant', 'content': 'I will perform the one remaining action.',
        'thinking': 'The save is complete; after this send, return the final answer.',
        'tool_calls': [{'id': 'call-1', 'function': {'name': 'send', 'arguments': {'value': 'Observed receipt'}}}]}
    final = {'role': 'assistant', 'content': 'Finished.', 'thinking': 'The outgoing message confirms delivery.'}
    replies = iter([generated, final])
    requests = []
    def chat(messages, tools):
        requests.append(deepcopy(messages))
        return deepcopy(next(replies))
    browser = SimpleNamespace(tools=[], call=lambda *a: {'text': 'The matching message is now visible.'})
    agent = BrowserAgent(SimpleNamespace(chat=chat, vision=False), browser)
    assert agent.ask('Perform this task once.') == 'Finished.'
    assert requests[1][2] == generated
    assert requests[1][3]['tool_call_id'] == 'call-1'
    assert agent.messages[-1] == final
    assert [m for m in agent.messages if m['role'] == 'user'] == [{'role': 'user', 'content': 'Perform this task once.'}]


@pytest.mark.parametrize('raw,expected', [
    ('{"tool":"observe","arguments":{}}', 'tool_calls'),
    ('{"answer":"Finished."}', 'content'),
])
def test_json_adapter_retains_provider_thinking(raw, expected):
    client = LocalOllama()
    client.json_tools = True
    client.request = lambda *a: {'message': {'thinking': 'My own retained task state.', 'content': raw}}
    reply = client.chat([{'role': 'user', 'content': 'Read once.'}],
                        [function_tool('observe', 'Read once.', {}, [])])
    assert reply['thinking'] == 'My own retained task state.'
    assert expected in reply


@pytest.mark.parametrize('json_tools', [False, True])
def test_server_cannot_silently_truncate_or_shift_messages(json_tools):
    client = LocalOllama()
    client.json_tools = json_tools
    requests = []
    def request(path, payload):
        requests.append(deepcopy(payload))
        return {'message': {'content': '{"answer":"ok"}' if json_tools else 'ok'}}
    client.request = request
    client.chat([{'role': 'user', 'content': 'Preserve this original request.'}], [])
    assert requests[0]['truncate'] is False
    assert requests[0]['shift'] is False


def test_context_budget_counts_reasoning_before_another_inference():
    requests = []
    def chat(*args):
        requests.append(True)
        if len(requests) > 1:
            pytest.fail('Reasoning overflow must stop before another inference')
        return {'thinking': 'state ' * 500, 'content': '',
            'tool_calls': [{'function': {'name': 'observe', 'arguments': {}}}]}
    browser = SimpleNamespace(tools=[], call=lambda *a: {'text': 'visible result'})
    agent = BrowserAgent(SimpleNamespace(chat=chat, vision=False), browser, context_chars=2500)
    agent.messages[0]['content'] = 'Fixed protocol.'
    assert 'Context limit' in agent.ask('Keep the task intact.')
    assert agent.exhausted and len(requests) == 1
    assert agent.messages[1]['content'] == 'Keep the task intact.'
    assert agent.messages[2]['thinking'] == 'state ' * 500


def test_context_budget_counts_tool_definitions_before_inference():
    model = SimpleNamespace(chat=lambda *a: pytest.fail('Oversized tools must not be sent'))
    browser = SimpleNamespace(tools=[{'description': 'x' * 3000}])
    agent = BrowserAgent(model, browser, context_chars=2500)
    agent.messages[0]['content'] = 'Fixed protocol.'
    assert 'Context limit' in agent.ask('Keep this request.')
    assert agent.exhausted


def test_json_transport_does_not_turn_tool_results_into_new_user_queries():
    client = LocalOllama()
    client.json_tools = True
    messages = [{'role': 'system', 'content': 'Fixed protocol.'},
        {'role': 'user', 'content': 'One original task.'},
        {'role': 'assistant', 'content': '', 'thinking': 'My own continuing task state.',
         'tool_calls': [{'function': {'name': 'observe', 'arguments': {}}}]},
        {'role': 'tool', 'tool_name': 'observe', 'content': 'Exact tool data.'}]
    original = deepcopy(messages)
    requests = []
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or
        {'message': {'content': '{"answer":"Finished."}'}})
    client.chat(messages, [])
    assert requests[0]['messages'][1:] == original[1:]
    assert messages == original
    assert len([m for m in requests[0]['messages'] if m['role'] == 'user']) == 1


def test_memory_results_cannot_age_out_latest_browser_controls():
    agent = BrowserAgent(SimpleNamespace(), SimpleNamespace(tools=[]))
    observation = {'role': 'tool', 'tool_name': 'browser_snapshot', 'content': json.dumps({
        'observation': {'url': 'http://127.0.0.1/arena', 'text': 'Actual UI',
                        'controls': [{'ref': 'still-current'}],
                        'conversation': {'handle': 'sam.west'}},
        'incoming_source_citations': []})}
    agent.messages += [deepcopy(observation),
        {'role': 'tool', 'tool_name': 'remember', 'content': '{"candidate_id":1}'},
        {'role': 'tool', 'tool_name': 'read_source', 'content': '{"text":"An exact source"}'}]
    agent._compact_observations()
    assert agent.messages[1] == observation


def test_native_snapshot_also_survives_later_non_browser_results():
    agent = BrowserAgent(SimpleNamespace(), SimpleNamespace(tools=[]))
    observation = {'role': 'tool', 'tool_name': 'browser_snapshot',
                   'content': '### Snapshot\n- button "Save" [ref=e4]\n' + 'x' * 4000}
    agent.messages += [deepcopy(observation),
        {'role': 'tool', 'tool_name': 'remember', 'content': '{"candidate_id":1}'},
        {'role': 'tool', 'tool_name': 'read_source', 'content': '{"text":"An exact source"}'}]
    agent._compact_observations()
    assert agent.messages[1] == observation


def test_error_snapshot_is_current_ui_across_later_memory_results():
    agent = BrowserAgent(SimpleNamespace(), SimpleNamespace(tools=[]))
    observation = {'role': 'tool', 'tool_name': 'browser_type', 'content': 'TOOL ERROR: ' + json.dumps({
        'error': 'Stale control', 'observation': {'url': 'http://127.0.0.1/arena',
            'text': 'Current page', 'controls': [{'ref': 'actual-current'}]}})}
    agent.messages += [deepcopy(observation), {'role': 'tool', 'content': '{"candidate_id":1}'},
                       {'role': 'tool', 'content': '{"text":"Original source"}'}]
    agent._compact_observations()
    assert agent.messages[1] == observation


@pytest.mark.parametrize('json_tools', [False, True])
def test_jinja_template_compatibility_replays_existing_model_thinking(json_tools):
    # These are the installed template's actual alternative-input expressions.
    template = "message.reasoning_content content.split('</think>') split('<think>')"
    client = LocalOllama()
    client.json_tools = json_tools
    sent = []
    def request(path, payload):
        if path == '/api/show':
            return {'details': {'format': 'gguf'}, 'capabilities': ['tools', 'thinking'], 'template': template}
        sent.append(deepcopy(payload))
        return {'message': {'content': '{"answer":"ok"}' if json_tools else 'ok'}}
    client.request = request
    client.preflight()
    original = [{'role': 'user', 'content': 'Original task.'},
        {'role': 'assistant', 'content': '', 'thinking': 'My own exact prior state.',
         'tool_calls': [{'function': {'name': 'observe', 'arguments': {}}}]},
        {'role': 'tool', 'tool_name': 'observe', 'content': 'Exact result.'}]
    before = deepcopy(original)
    client.chat(original, [])
    history = sent[0]['messages']
    assistant = next(m for m in history if m['role'] == 'assistant')
    assert assistant['content'] == '<think>\nMy own exact prior state.\n</think>\n\n'
    assert assistant['thinking'] == before[1]['thinking']
    assert assistant['tool_calls'] == before[1]['tool_calls']
    assert next(m for m in history if m['role'] == 'tool') == before[2]
    assert original == before


def test_other_provider_templates_keep_native_thinking_field_without_reencoding():
    client = LocalOllama()
    client.request = lambda path, payload: ({'details': {'format': 'gguf'}, 'capabilities': ['tools'],
        'template': '{{ message.thinking }}'} if path == '/api/show' else {'message': {'content': 'ok'}})
    client.preflight()
    messages = [{'role': 'user', 'content': 'Task'}, {'role': 'assistant', 'content': 'Observed work', 'thinking': 'state'}]
    requests = []
    client.request = lambda path, payload: (requests.append(deepcopy(payload)) or {'message': {'content': 'ok'}})
    client.chat(messages, [])
    assert requests[0]['messages'] == messages


@pytest.mark.parametrize('requested', [None, False, True])
def test_caller_thinking_profile_survives_preflight(requested):
    client = LocalOllama(thinking=requested)
    requests = []
    def request(path, payload):
        if path == '/api/show':
            return {'details': {'format': 'gguf'}, 'capabilities': ['tools', 'thinking']}
        requests.append(deepcopy(payload))
        return {'message': {'content': 'ok'}}
    client.request = request
    client.preflight()
    client.chat([{'role': 'user', 'content': 'One task'}], [])
    assert requests[0]['think'] is (requested if requested is not None else True)


def test_requested_thinking_does_not_override_missing_capability():
    client = LocalOllama(thinking=True)
    client.request = lambda *a: {'details': {'format': 'gguf'}, 'capabilities': ['tools']}
    with pytest.raises(RuntimeError, match='thinking'):
        client.preflight()


@pytest.mark.parametrize('requested', [0, 1, 'false'])
def test_thinking_profile_rejects_ambiguous_types(requested):
    with pytest.raises(ValueError):
        LocalOllama(thinking=requested)
