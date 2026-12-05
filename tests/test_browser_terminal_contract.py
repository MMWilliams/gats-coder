"""Broker contract only; no provider, browser, filesystem tool or private grade."""
from copy import deepcopy
import importlib
import json

import pytest


def api():
    return importlib.import_module('ledger.browser_terminal')


def decision(status='completed', summary='Observed the requested result.'):
    return {'status': status, 'summary': summary}


def test_public_protocol_constants_are_exact_and_versioned():
    module = api()
    assert (module.LEGACY_PROTOCOL, module.TASK_FINISH_PROTOCOL, module.FINISH_TOOL_NAME,
            module.SUMMARY_MAX_CHARS) == ('legacy', 'task_finish-v1', 'task_finish', 1024)


@pytest.mark.parametrize('protocol', ['legacy', 'task_finish-v1'])
def test_exact_protocol_values_are_returned_without_aliasing(protocol):
    assert api().validate_completion_protocol(protocol) == protocol


class StringSubclass(str):
    pass


class DictSubclass(dict):
    pass


@pytest.mark.parametrize('protocol', [None, False, True, 0, 1, b'legacy', [], {}, '',
    'Legacy', 'task_finish', 'task_finish-v2', ' legacy', StringSubclass('legacy')],
    ids=['none', 'false', 'true', 'zero', 'one', 'bytes', 'list', 'dict', 'empty',
         'case', 'unversioned', 'wrong-version', 'space', 'subclass'])
def test_protocol_rejects_nonexact_types_and_values(protocol):
    with pytest.raises(ValueError): api().validate_completion_protocol(protocol)


def test_declaration_is_exact_bounded_and_has_no_pattern_or_defaults():
    tool = api().TaskFinishBroker().declaration()
    assert set(tool) == {'type', 'function'} and tool['type'] == 'function'
    function = tool['function']
    assert set(function) == {'name', 'description', 'parameters'}
    assert function['name'] == 'task_finish' and function['description'].strip()
    schema = function['parameters']
    assert set(schema) == {'type', 'properties', 'required', 'additionalProperties'}
    assert schema['type'] == 'object' and schema['additionalProperties'] is False
    assert schema['required'] == ['status', 'summary']
    assert set(schema['properties']) == {'status', 'summary'}
    assert schema['properties']['status'] == {'type': 'string', 'enum': ['completed', 'blocked', 'incomplete']}
    summary = schema['properties']['summary']
    assert summary['type'] == 'string' and summary['minLength'] == 1 and summary['maxLength'] == 1024
    assert 'nonblank' in summary['description'].lower()
    assert 'pattern' not in summary and 'default' not in summary


def test_declarations_are_detached_between_calls_and_brokers():
    broker = api().TaskFinishBroker()
    before = broker.declaration(); changed = broker.declaration()
    changed['function']['parameters']['properties']['status']['enum'].append('forged')
    changed['function']['parameters']['required'].clear()
    assert broker.declaration() == before == api().TaskFinishBroker().declaration()


@pytest.mark.parametrize('status', ['completed', 'blocked', 'incomplete'])
def test_shared_validator_returns_detached_exact_decision(status):
    args = decision(status, '  R\u00e9sum\u00e9 \U0001f680\nExact spacing.  ')
    before = deepcopy(args)
    validated = api().validate_finish_arguments(args)
    assert validated == before and validated is not args and args == before
    validated['summary'] = 'Changed only the returned copy.'
    assert args == before


@pytest.mark.parametrize('args', [None, [], 'completed', 1, DictSubclass(decision()), {},
    {'status': 'completed'}, {'summary': 'hello'}, decision(status=True), decision(status=1),
    decision(status='done'), decision(status=StringSubclass('completed')),
    decision(summary=None), decision(summary=b'hello'), decision(summary=1), decision(summary=[]),
    decision(summary=StringSubclass('hello')), decision(summary=''), decision(summary=' \t\r\n\u2003'),
    decision(summary='x' * 1025), {**decision(), 'extra': 'not allowed'}],
    ids=['none', 'list', 'string', 'number', 'dict-subclass', 'empty-dict', 'missing-summary',
         'missing-status', 'bool-status', 'number-status', 'unknown-status', 'status-subclass',
         'null-summary', 'bytes-summary', 'number-summary', 'list-summary', 'summary-subclass',
         'empty-summary', 'whitespace', 'too-long', 'extra-field'])
def test_invalid_decisions_raise_without_mutating_input(args):
    before = deepcopy(args)
    with pytest.raises(ValueError): api().validate_finish_arguments(args)
    with pytest.raises(ValueError): api().TaskFinishBroker().call(args)
    assert args == before


@pytest.mark.parametrize('summary', ['x', '\U0001f680' * 1024, ' ' * 1023 + 'x'])
def test_character_boundary_preserves_entire_unicode_source_without_truncation(summary):
    broker = api().TaskFinishBroker(); args = decision(summary=summary)
    result = broker.call(args)
    receipt = json.loads(result['text'])
    assert receipt == {'protocol': 'task_finish-v1', 'tool': 'task_finish', 'decision': args}
    assert receipt['decision']['summary'] == summary and len(receipt['decision']['summary']) == len(summary)
    assert broker.accepts(result, args) is True


def test_receipt_is_exact_model_decision_without_verification_fields():
    broker = api().TaskFinishBroker(); args = decision('blocked', 'Need the requested input.')
    result = broker.call(args)
    expected = {'protocol': 'task_finish-v1', 'tool': 'task_finish', 'decision': args}
    assert result == {'text': json.dumps(expected, ensure_ascii=False)}
    assert broker.accepts(result, deepcopy(args)) is True
    assert json.loads(result['text']) == expected


def test_equal_forged_receipt_and_foreign_broker_are_not_accepted():
    module = api(); broker = module.TaskFinishBroker(); args = decision()
    result = broker.call(args)
    assert broker.accepts(deepcopy(result), args) is False
    assert module.TaskFinishBroker().accepts(result, args) is False
    assert broker.accepts({'text': result['text']}, args) is False


@pytest.mark.parametrize('mutation', ['text', 'formatting', 'extra', 'missing', 'text-type'])
def test_mutated_issued_result_is_not_accepted(mutation):
    broker = api().TaskFinishBroker(); args = decision(); result = broker.call(args)
    if mutation == 'text': result['text'] = result['text'].replace('completed', 'blocked')
    elif mutation == 'formatting': result['text'] += '\n'
    elif mutation == 'extra': result['extra'] = True
    elif mutation == 'missing': result.clear()
    else: result['text'] = StringSubclass(result['text'])
    assert broker.accepts(result, args) is False


def test_argument_mutation_or_nonexact_arguments_cannot_authorize_a_receipt():
    broker = api().TaskFinishBroker(); args = decision(); original = deepcopy(args)
    result = broker.call(args); saved = deepcopy(result)
    args['summary'] = 'Changed after issue.'
    assert result == saved
    assert broker.accepts(result, args) is False
    assert broker.accepts(result, original) is True
    assert broker.accepts(result, {**original, 'extra': True}) is False
    assert broker.accepts(result, DictSubclass(original)) is False


def test_invalid_call_does_not_corrupt_previously_issued_result():
    broker = api().TaskFinishBroker(); args = decision(); result = broker.call(args)
    before = deepcopy(result)
    with pytest.raises(ValueError): broker.call(decision(summary='\n '))
    assert result == before and broker.accepts(result, args) is True


def test_each_issued_object_is_owned_but_never_cross_matches_other_arguments():
    broker = api().TaskFinishBroker(); first_args = decision('blocked', 'Input missing.')
    second_args = decision('incomplete', 'Resource boundary reached.')
    first, second = broker.call(first_args), broker.call(second_args)
    assert first is not second
    assert broker.accepts(first, first_args) is True and broker.accepts(second, second_args) is True
    assert broker.accepts(first, second_args) is False and broker.accepts(second, first_args) is False
    assert broker.accepts(None, first_args) is False
