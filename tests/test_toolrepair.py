"""Deterministic tool-call repair: lossless reshapes run, everything else
goes back to the model exactly as before."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from ledger import browser
from ledger.toolrepair import repair_call, repair_text

TOOLS = [{'type': 'function', 'function': {'name': name, 'parameters': params}} for name, params in [
    ('browser_click', {'type': 'object', 'properties': {'target': {'type': 'string'}},
                       'required': ['target'], 'additionalProperties': False}),
    ('read_page', {'type': 'object', 'properties': {
        'offset': {'type': 'integer', 'minimum': 0}, 'full': {'type': 'boolean'},
        'keys': {'type': 'array', 'items': {'type': 'string'}},
        'filter': {'type': 'object'}, 'url': {'type': 'string'}},
        'required': ['url'], 'additionalProperties': False}),
    ('send_mail', {'type': 'object', 'properties': {'to': {'type': 'string'}},
                   'required': ['to'], 'additionalProperties': False}),
    ('Send_Mail', {'type': 'object', 'properties': {}, 'additionalProperties': False}),
]]


@pytest.mark.parametrize('raw, expected', [
    ('{"tool":"browser_click","arguments":{"target":"a\nb"}}',
     {'tool': 'browser_click', 'arguments': {'target': 'a\nb'}}),
    ('{"tool":"browser_click","arguments":{"target":"p7",},}',
     {'tool': 'browser_click', 'arguments': {'target': 'p7'}}),
    ('{"tool":"read_page","arguments":{"url":"u","keys":["a","b",]}}',
     {'tool': 'read_page', 'arguments': {'url': 'u', 'keys': ['a', 'b']}}),
    ('{"tool":"browser_click","arguments":{"target":"p7"}}\n```\nDone.',
     {'tool': 'browser_click', 'arguments': {'target': 'p7'}}),
])
def test_text_repairs(raw, expected):
    value, notes = repair_text(raw)
    assert value == expected and notes


@pytest.mark.parametrize('raw', [
    '{"tool":"browser_click","arguments":{"target":"p7',      # cut inside a string
    '{"tool":"browser_click","arguments":{"target":"p7"}',    # cut before the last brace
    '{"tool":"browser_click","arguments":{"target":"p7"}}',   # already valid: nothing to do
    'Sure! {"tool":"browser_click","arguments":{}}',          # prose first: not ours to guess
    '{"a":1,"a":2}',                                          # duplicate key stays an error
])
def test_text_refuses(raw):
    assert repair_text(raw) is None


@pytest.mark.parametrize('arguments, expected', [
    ({'url': 'u', 'offset': None}, {'url': 'u'}),
    ({'url': 'u', 'filter': '{"k": 1}'}, {'url': 'u', 'filter': {'k': 1}}),
    ({'url': 'u', 'keys': '["a"]'}, {'url': 'u', 'keys': ['a']}),
    ({'url': 'u', 'offset': '3'}, {'url': 'u', 'offset': 3}),
    ({'url': 'u', 'full': 'true'}, {'url': 'u', 'full': True}),
    ({'url': 'u', 'keys': 'a'}, {'url': 'u', 'keys': ['a']}),
    ({'url': '[x.com/a](x.com/a)'}, {'url': 'x.com/a'}),
    ('{"url": "u"}', {'url': 'u'}),
])
def test_schema_repairs(arguments, expected):
    call, notes = repair_call({'tool': 'read_page', 'arguments': arguments}, TOOLS)
    assert call == {'tool': 'read_page', 'arguments': expected} and notes


def test_tool_name_repair_needs_exactly_one_match():
    assert repair_call({'tool': 'Browser-Click', 'arguments': {'target': 'p'}}, TOOLS)[0] == {
        'tool': 'browser_click', 'arguments': {'target': 'p'}}
    assert repair_call({'tool': 'send-mail', 'arguments': {'to': 'x'}}, TOOLS) is None


@pytest.mark.parametrize('arguments', [
    {'url': 'u', 'offset': 'abc'},          # no lossless number
    {'url': 'u', 'offset': '3.5'},          # not an integer
    {'url': 'u', 'full': 'yes'},            # not a JSON boolean
    {'url': 'u', 'keys': 4},                # list item would still be the wrong type
    {'url': 'u', 'keys': '[1,2'},           # broken JSON string
    {'url': '[a](b)'},                      # link text and target differ
])
def test_schema_refuses(arguments):
    assert repair_call({'tool': 'read_page', 'arguments': arguments}, TOOLS) is None


def test_required_null_is_kept_so_validation_still_fails():
    call, _ = repair_call({'tool': 'read_page', 'arguments': {'url': None, 'offset': '1'}}, TOOLS)
    assert call['arguments'] == {'url': None, 'offset': 1}


def test_repairs_never_add_keys():
    for arguments in [{'url': 'u', 'offset': '3', 'full': None}, {'url': 'u', 'keys': 'a'}]:
        call, _ = repair_call({'tool': 'read_page', 'arguments': arguments}, TOOLS)
        assert set(call['arguments']) <= set(arguments)


# --- through the real decoder and agent loop ---

BROWSER_TOOLS = [TOOLS[0], {'type': 'function', 'function': {'name': 'browser_snapshot', 'parameters': {
    'type': 'object', 'properties': {}, 'required': [], 'additionalProperties': False}}}]


def scripted(*contents):
    client = browser.LocalOllama()
    client.json_tools = True
    requests, replies = [], iter(contents)
    def request(path, payload):
        requests.append(deepcopy(payload))
        return {'message': {'role': 'assistant', 'content': next(replies)}}
    client.request = request
    return client, requests


def backend():
    dispatches = []
    return SimpleNamespace(tools=BROWSER_TOOLS, call=lambda name, args: (
        dispatches.append((name, args)) or {'text': 'visible'})), dispatches


def test_repaired_call_dispatches_once_with_a_host_note():
    client, requests = scripted('{"tool":"Browser-Click","arguments":{"target":"p7",}}',
                                json.dumps({'answer': 'ok'}))
    stub, dispatches = backend()
    agent = browser.BrowserAgent(client, stub, max_tools=10)
    assert agent.ask('One task.') == 'ok'
    assert dispatches == [('browser_click', {'target': 'p7'})]
    result = requests[1]['messages'][-1]['content']
    assert result.startswith('visible') and 'Host note' in result and "'Browser-Click'" in result
    assert requests[1]['messages'][-2]['content'] == json.dumps(
        {'tool': 'browser_click', 'arguments': {'target': 'p7'}})
    assert '_ledger_repaired' not in json.dumps([requests, agent.messages])


def test_valid_call_gets_no_note():
    client, requests = scripted('{"tool": "browser_click", "arguments": {"target": "pé"}}',
                                json.dumps({'answer': 'ok'}))
    stub, dispatches = backend()
    browser.BrowserAgent(client, stub, max_tools=10).ask('One task.')
    assert requests[1]['messages'][-1]['content'] == 'visible'
    assert requests[1]['messages'][-2]['content'] == '{"tool": "browser_click", "arguments": {"target": "pé"}}'


def test_unrepairable_calls_still_pause_after_three():
    bad = json.dumps({'tool': 'browser_click', 'arguments': {'target': 7}})
    client, requests = scripted(bad, bad, bad)
    stub, dispatches = backend()
    agent = browser.BrowserAgent(client, stub, max_tools=10)
    agent.ask('One task.')
    assert (agent.paused, agent.pause_reason, dispatches) == (True, 'invalid_decision', [])


def test_truncated_output_stays_fatal():
    client, _ = scripted('{"tool":"browser_click","arguments":{"target":"p7')
    stub, dispatches = backend()
    with pytest.raises(RuntimeError):
        browser.BrowserAgent(client, stub, max_tools=10).ask('One task.')
    assert dispatches == []


def test_text_repaired_but_invalid_call_replays_cleanly():
    # A trailing comma plus a wrong-typed argument: the model gets a TOOL ERROR,
    # and the retained history must still be valid JSON for the next request.
    client, requests = scripted('{"tool":"browser_click","arguments":{"target":7,}}',
                                json.dumps({'answer': 'ok'}))
    stub, dispatches = backend()
    assert browser.BrowserAgent(client, stub, max_tools=10).ask('One task.') == 'ok'
    assert dispatches == []
    assert requests[1]['messages'][-1]['content'].startswith('TOOL ERROR')
    assert 'Host note' not in requests[1]['messages'][-1]['content']
    assert json.loads(requests[1]['messages'][-2]['content']) == {
        'tool': 'browser_click', 'arguments': {'target': 7}}
