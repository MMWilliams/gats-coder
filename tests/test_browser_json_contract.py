"""Independent contracts for JSON tools, grounded in real tool declarations.

No model, browser, network or grader is called. Fake provider responses exercise
the real LocalOllama decoder and BrowserAgent dispatch boundary.
"""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from ledger import browser
from experiments.browser_lab.prompt_only import tool_contract


TOOLS = tool_contract()
VALID = [
    {'tool': 'browser_navigate', 'arguments': {'url': 'http://127.0.0.1:8877/arena'}},
    {'tool': 'browser_snapshot', 'arguments': {}},
    {'tool': 'browser_click', 'arguments': {'target': 'p4'}},
    {'tool': 'browser_type', 'arguments': {'target': 'p7', 'value': '32 Allée des Aulnes\nBâtiment C'}},
    {'tool': 'browser_select', 'arguments': {'target': 'p9', 'value': 'sam.west'}},
    {'tool': 'browser_reload', 'arguments': {}},
    {'tool': 'remember', 'arguments': {'contact_handle': 'sam.west', 'key': 'address',
        'value': '32 Allée des Aulnes', 'source_id': 7, 'source_quote': 'Address: 32 Allée des Aulnes.'}},
    {'tool': 'commit_memory', 'arguments': {'contact_handle': 'sam.west', 'candidate_id': 3,
        'value': 'Keep the seal intact.', 'value_kind': 'sentence_text', 'punctuation_role': 'part_of_value',
        'reason': 'The sentence is the complete supplied preference.'}},
    {'tool': 'cancel_memory', 'arguments': {'contact_handle': 'sam.west', 'candidate_id': 3, 'reason': 'Review incomplete'}},
    {'tool': 'recall', 'arguments': {'contact_handle': 'sam.west', 'query': 'delivery preference', 'history': True}},
    {'tool': 'read_source', 'arguments': {'contact_handle': 'sam.west', 'source_id': 7}},
    {'tool': 'write_task_note', 'arguments': {'note': 'Unverified work note; no customer fact.'}},
    {'tool': 'read_task_note', 'arguments': {}},
]


def provider(value):
    client = browser.LocalOllama()
    client.json_tools = True
    requests = []
    response = {'message': {'role': 'assistant', 'content': json.dumps(value, ensure_ascii=False),
                            'thinking': 'My own model state.'}}
    def request(path, payload):
        requests.append(deepcopy(payload))
        return deepcopy(response)
    client.request = request
    return client, requests


BAD_ENVELOPES = [
    {'tool': 'browser_snapshot', 'arguments': {}, 'answer': 'Finished'},
    {'tool': 'browser_snapshot', 'arguments': {}, 'extra': 'undeclared'},
    {'answer': 'Finished', 'extra': 'undeclared'},
    {'answer': 'Finished', 'arguments': {}},
    {'tool': 'unknown_tool', 'arguments': {}},
    {'browser_snapshot': {}},
]


@pytest.mark.parametrize('raw', [
    '{"tool":"browser_type","tool":"browser_snapshot","arguments":{}}',
    '{"tool":"browser_type","arguments":{"target":"p7","value":"first","value":"second"}}',
    '{"answer":"First answer","answer":"Conflicting answer"}',
    '{"tool":"read_source","arguments":{"contact_handle":"sam.west","source_id":NaN}}',
    '{"tool":"read_source","arguments":{"contact_handle":"sam.west","source_id":Infinity}}',
    '{"tool":"read_source","arguments":{"contact_handle":"sam.west","source_id":-Infinity}}',
])
def test_ambiguous_or_nonfinite_raw_json_is_rejected_before_semantic_decode(raw, monkeypatch):
    client = browser.LocalOllama()
    client.json_tools = True
    requests = []
    def request(path, payload):
        requests.append(payload)
        return {'message': {'content': raw}}
    client.request = request
    monkeypatch.setattr(browser, 'parse_json_decision',
        lambda *args: pytest.fail('Ambiguous/non-JSON input must fail before semantic decoding'))
    dispatches = []
    backend = SimpleNamespace(tools=TOOLS,
        call=lambda name, args: (dispatches.append((name, args)) or {'text': 'visible'}))
    with pytest.raises((RuntimeError, ValueError)):
        browser.BrowserAgent(client, backend, max_tools=1).ask('One task.')
    assert dispatches == [] and len(requests) == 1


@pytest.mark.parametrize('decision', BAD_ENVELOPES)
def test_invalid_envelope_is_rejected_before_actual_agent_dispatch(decision):
    client, requests = provider(decision)
    dispatches = []
    backend = SimpleNamespace(tools=TOOLS,
        call=lambda name, args: (dispatches.append((name, args)) or {'text': 'visible tool result'}))
    agent = browser.BrowserAgent(client, backend, max_tools=1)
    with pytest.raises((RuntimeError, ValueError)):
        agent.ask('Perform the task using the declared tools.')
    assert dispatches == [] and len(requests) == 1


@pytest.mark.parametrize('decision', [
    {'tool': 'browser_type', 'arguments': {'target': 'p7'}},
    {'tool': 'browser_type', 'arguments': {'target': 'p7', 'value': 3}},
    {'tool': 'browser_snapshot', 'arguments': {'target': 'p7'}},
    {'tool': 'read_source', 'arguments': {'contact_handle': 'sam.west', 'source_id': True}},
    {'tool': 'read_source', 'arguments': {'contact_handle': 'sam.west', 'source_id': 0}},
    {'tool': 'cancel_memory', 'arguments': {'contact_handle': 'sam.west', 'candidate_id': -1, 'reason': 'cancel'}},
    {'tool': 'commit_memory', 'arguments': {**VALID[7]['arguments'], 'value_kind': 'guessed_kind'}},
    {'tool': 'commit_memory', 'arguments': {**VALID[7]['arguments'], 'punctuation_role': 'strip_every_period'}},
])
def test_invalid_declared_arguments_never_reach_browser(decision):
    # Bad arguments are a tool error the model can correct, not the end of the task.
    client, requests = provider(decision)
    dispatches = []
    backend = SimpleNamespace(tools=TOOLS,
        call=lambda name, args: (dispatches.append((name, args)) or {'text': 'visible'}))
    agent = browser.BrowserAgent(client, backend, max_tools=1)
    agent.ask('One task.')
    assert dispatches == [] and len(requests) == 1
    assert agent.messages[-1]['content'].startswith('TOOL ERROR')



@pytest.mark.parametrize('decision, arguments', [
    ({'tool': 'recall', 'arguments': {'contact_handle': 'sam.west', 'query': '', 'history': 'true'}},
     {'contact_handle': 'sam.west', 'query': '', 'history': True}),
    ({'tool': 'read_source', 'arguments': {'contact_handle': 'sam.west', 'source_id': '7'}},
     {'contact_handle': 'sam.west', 'source_id': 7}),
])
def test_lossless_type_repairs_dispatch_with_a_note(decision, arguments):
    # Since the 2026-11 harness study, a JSON-literal string in a typed field is
    # reshaped (toolrepair.py) instead of costing a model round trip.
    client, requests = provider(decision)
    dispatches = []
    backend = SimpleNamespace(tools=TOOLS,
        call=lambda name, args: (dispatches.append((name, args)) or {'text': 'visible'}))
    agent = browser.BrowserAgent(client, backend, max_tools=1)
    agent.ask('One task.')
    assert dispatches == [(decision['tool'], arguments)]
    assert 'Host note' in agent.messages[-1]['content']

def test_generated_schema_has_disjoint_branches_and_exact_declared_parameters():
    all_tools = deepcopy(TOOLS + browser.DATA_TOOLS)
    original = deepcopy(all_tools)
    schema = browser.json_tool_schema(all_tools)
    assert list(schema) == ['oneOf']
    assert len(schema['oneOf']) == len(all_tools) + 1
    found = {}
    answers = []
    for branch in schema['oneOf']:
        assert branch['type'] == 'object' and branch['additionalProperties'] is False
        props = branch['properties']
        if 'tool' in props:
            assert set(props) == {'tool', 'arguments'} and set(branch['required']) == {'tool', 'arguments'}
            assert props['tool']['type'] == 'string' and len(props['tool']['enum']) == 1
            found[props['tool']['enum'][0]] = props['arguments']
        else:
            assert set(props) == {'answer'} and branch['required'] == ['answer']
            assert props['answer']['type'] == 'string'
            answers.append(branch)
    assert len(answers) == 1
    assert found == {t['function']['name']: t['function']['parameters'] for t in all_tools}
    assert all_tools == original
    found['browser_type']['properties']['value']['description'] = 'Mutating result must not alter tool declarations.'
    assert all_tools == original


@pytest.mark.parametrize('decision', VALID)
def test_all_thirteen_real_strict_tool_examples_decode_without_value_changes(decision):
    original = deepcopy(decision)
    decoded = browser.parse_json_decision(decision, TOOLS)
    assert decoded == original and decision == original
    decoded['arguments']['test_local_mutation'] = True
    assert decision == original


def test_final_answer_and_no_tools_remain_model_authored():
    answer = {'answer': 'Finished — vérifier Québec.\nSecond line.'}
    assert browser.parse_json_decision(answer, []) == answer
    branches = browser.json_tool_schema([])['oneOf']
    assert len(branches) == 1 and set(branches[0]['properties']) == {'answer'}
    with pytest.raises((RuntimeError, ValueError)):
        browser.parse_json_decision({'tool': 'browser_snapshot', 'arguments': {}}, [])


def test_finite_json_numbers_do_not_overflow_host_validation():
    tools = [browser.function_tool('number', 'Preserve the supplied number.',
                                  {'value': {'type': 'integer'}}, ['value'])]
    decision = {'tool': 'number', 'arguments': {'value': 10 ** 400}}
    assert browser.parse_json_decision(decision, tools) == decision
    # JSON's exponent spelling can overflow Python's float without using a
    # nonstandard NaN/Infinity token. Even an unconstrained field must reject it.
    loose = [browser.function_tool('number', 'Preserve JSON.', {'value': {}}, ['value'])]
    client, requests = provider({})
    client.request = lambda *args: {'message': {'content': '{"tool":"number","arguments":{"value":1e999}}'}}
    with pytest.raises((RuntimeError, ValueError)):
        client.chat([{'role': 'user', 'content': 'Use finite JSON.'}], loose)


@pytest.mark.parametrize('bad_tools', [
    [TOOLS[0], TOOLS[0]],
    [browser.function_tool('', 'Invalid empty identity', {}, [])],
])
def test_tool_registry_must_have_unique_nonempty_names(bad_tools):
    with pytest.raises(ValueError):
        browser.json_tool_schema(bad_tools)


def test_local_reference_keeps_its_meaning_inside_action_branch():
    tool = browser.function_tool('copy_pair', 'Copy supplied values.', {
        'first': {'$ref': '#/$defs/value'}, 'second': {'$ref': '#/$defs/value'}}, ['first', 'second'])
    params = tool['function']['parameters']
    params['$defs'] = {'value': {'type': 'object', 'properties': {'text': {'type': 'string'}},
                               'required': ['text'], 'additionalProperties': False}}
    original = deepcopy(tool)
    schema = browser.json_tool_schema([tool])
    args = schema['oneOf'][0]['properties']['arguments']
    # A bare #/$defs reference would resolve against the NEW wrapper root and
    # lose its original tool-local definition. Both repeated references resolve.
    assert args['properties']['first'] == params['$defs']['value']
    assert args['properties']['second'] == params['$defs']['value']
    good = {'tool': 'copy_pair', 'arguments': {'first': {'text': 'A'}, 'second': {'text': 'B'}}}
    assert browser.parse_json_decision(good, [tool]) == good
    bad = deepcopy(good)
    bad['arguments']['second']['text'] = 12
    with pytest.raises((RuntimeError, ValueError)):
        browser.parse_json_decision(bad, [tool])
    assert tool == original


def test_property_literally_named_ref_is_not_a_schema_reference():
    tool = browser.function_tool('label', 'Use supplied text.', {'$ref': {'type': 'string'}}, ['$ref'])
    schema = browser.json_tool_schema([tool])
    assert schema['oneOf'][0]['properties']['arguments'] == tool['function']['parameters']
    decision = {'tool': 'label', 'arguments': {'$ref': 'This is an ordinary value.'}}
    assert browser.parse_json_decision(decision, [tool]) == decision


@pytest.mark.parametrize('parameters', [
    {'type': 'object', 'properties': {'value': {'$ref': 'https://example.invalid/schema.json'}}},
    {'type': 'object', 'properties': {'value': {'$ref': '#/$defs/node'}},
     '$defs': {'node': {'type': 'object', 'properties': {'next': {'$ref': '#/$defs/node'}}}}},
    {'type': 'object', 'properties': {'first': {'type': 'string'}, 'second': {'type': 'string'}},
     'dependentRequired': {'first': ['second']}},
])
def test_unsupported_reference_or_validation_contract_fails_closed(parameters):
    tool = browser.function_tool('configured', 'Declared contract must remain enforced.', {}, [])
    tool['function']['parameters'] = parameters
    with pytest.raises(ValueError):
        browser.json_tool_schema([tool])


def test_regex_validation_is_explicitly_unsupported_instead_of_using_python_semantics():
    # ECMA-262 and Python disagree on \d for non-ASCII digits. These tools
    # need no regex, so reject the contract instead of silently weakening it.
    tool = browser.function_tool('label', 'Use a label.',
                                 {'value': {'type': 'string', 'pattern': '^\\d+$'}}, ['value'])
    with pytest.raises(ValueError, match='Unsupported'):
        browser.json_tool_schema([tool])


@pytest.mark.parametrize('columns,valid', [(['Name', 'Address'], True), (['Name', 12], False), ('Name', False)])
def test_actual_dataset_array_items_use_their_declared_schema(columns, valid):
    decision = {'tool': 'data_export', 'arguments': {'dataset': 'contacts', 'filename': 'contacts.csv', 'columns': columns}}
    if valid:
        assert browser.parse_json_decision(decision, browser.DATA_TOOLS) == decision
    else:
        with pytest.raises((RuntimeError, ValueError)):
            browser.parse_json_decision(decision, browser.DATA_TOOLS)


def test_valid_json_loop_preserves_exact_values_roles_thinking_and_one_prompt():
    client = browser.LocalOllama()
    client.json_tools = True
    value = '32 Allée des Aulnes, Bâtiment C\nKeep seal intact.'
    decisions = iter([{'tool': 'browser_type', 'arguments': {'target': 'p7', 'value': value}},
                      {'answer': 'Finished.'}])
    requests = []
    def request(path, payload):
        requests.append(deepcopy(payload))
        return {'message': {'content': json.dumps(next(decisions), ensure_ascii=False), 'thinking': 'My exact state.'}}
    client.request = request
    dispatches = []
    backend = SimpleNamespace(tools=TOOLS,
        call=lambda name, args: (dispatches.append((name, deepcopy(args))) or {'text': 'Exact rendered result.'}))
    agent = browser.BrowserAgent(client, backend)
    assert agent.ask('Complete this task once.') == 'Finished.'
    assert dispatches == [('browser_type', {'target': 'p7', 'value': value})]
    assert len(requests) == 2
    assert requests[0]['format'] == browser.json_tool_schema(TOOLS)
    assert [m['content'] for m in requests[1]['messages'] if m['role'] == 'user'] == ['Complete this task once.']
    assert requests[1]['messages'][-1] == {'role': 'tool', 'tool_name': 'browser_type', 'content': 'Exact rendered result.'}
    assert agent.messages[-1]['thinking'] == 'My exact state.'


@pytest.mark.parametrize('json_tools', [False, True])
def test_normal_browser_cli_selects_transport_before_preflight_and_agent(tmp_path, monkeypatch, json_tools):
    import argparse
    from contextlib import contextmanager
    from ledger import tui
    parser = argparse.ArgumentParser()
    browser.add_parser(parser.add_subparsers())
    args = parser.parse_args(['browser', '--ask', 'One task.', '--output', str(tmp_path)]
                             + (['--json-tools'] if json_tools else []))
    seen = []
    class Model:
        def __init__(self, *args, **kwargs):
            self.json_tools = False
        def preflight(self):
            assert self.json_tools is json_tools
            seen.append('preflight')
    @contextmanager
    def backend(*args, **kwargs):
        yield SimpleNamespace()
    @contextmanager
    def spinner(*args, **kwargs):
        yield lambda *args: None
    class Agent:
        def __init__(self, model, backend, max_tools):
            assert model.json_tools is json_tools
            self.exhausted = False
            seen.append('agent')
        def ask(self, request, progress):
            assert request == 'One task.'
            seen.append('one_request')
            return 'Model final.'
    monkeypatch.setattr(browser, 'LocalOllama', Model)
    monkeypatch.setattr(browser, 'Browser', backend)
    monkeypatch.setattr(browser, 'BrowserAgent', Agent)
    monkeypatch.setattr(tui, 'spinner', spinner)
    assert args.fn(args) == 0
    assert seen == ['preflight', 'agent', 'one_request']
