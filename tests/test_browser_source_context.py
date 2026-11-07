"""Source-checkpoint retirement contract, recorded before implementation.

Source: docs/browser-source-checkpoint-plan.md and existing context protocol.
Run from the repository with conda Python -m pytest -q this file plus
test_browser_context.py, test_browser_json_contract.py and test_browser_json_replay.py,
with -W error. Expected independently of implementation:

* Exact optional source_ids order authorizes the same copied-history boundary.
* Wrong types, duplicates, omissions, extra arguments and changed receipts do not.
* Host registration remains authoritative for source integrity and scope.
* Native/JSON and thinking-compat replay retain all other exact model state.
* Legacy record-only/default behavior remains covered by the unchanged suites.

No model calls, source extraction, facts or semantic completion are performed.
"""
from copy import deepcopy
import json

import pytest

from ledger.browser import LocalOllama
from ledger.browser_context import ContextCheckpointError, retire_checkpoint


def source_receipt(ids=None, *, records=False):
    ids = ['ui-alpha', 'ui-beta'] if ids is None else ids
    value = {
        'kind': 'ledger_work_checkpoint', 'checkpoint_id': 'checkpoint-exact',
        'scope': 'task-one', 'summary': 'Preserve the selected inputs exactly.',
        'next_step': 'Read the pinned input views, then inspect current controls.',
        'record_count': 0, 'status_counts': {'pending': 0},
        'authored_by': 'model', 'verified': False, 'source_ids': deepcopy(ids),
        'retained_sources': [
            {'source_id': item, 'view': 'raw', 'view_version': 'raw-v1',
             'sha256': 'a'*64, 'source_chars': 25}
            for item in ids if isinstance(item, str)
        ] if isinstance(ids, list) else [],
    }
    if records:
        value['record_keys'] = ['my-record']
        value['retained_records'] = [{'key': 'my-record', 'revision': 1, 'sha256': 'b'*64}]
        value['record_count'] = 1
        value['status_counts'] = {'pending': 1}
    return value


def group(name, arguments, content, identity, *, transport='native'):
    assistant = {'role': 'assistant', 'content': '', 'thinking': 'My model-owned plan '+identity,
                 'tool_calls': [{'function': {'name': name, 'arguments': deepcopy(arguments)}}]}
    response = {'role': 'tool', 'tool_name': name, 'content': content}
    if transport == 'json':
        assistant['_ledger_json_content'] = json.dumps(
            {'tool': name, 'arguments': arguments}, ensure_ascii=False, separators=(', ', ': '))
    else:
        assistant['tool_calls'][0]['id'] = identity
        response['tool_call_id'] = identity
    return [assistant, response]


def history(receipt, *, transport='native'):
    result = [{'role': 'system', 'content': 'Keep exact model-authored state.'},
              {'role': 'user', 'content': 'Preserve the selected sources; do not invent facts.'}]
    for number in range(4):
        result += group('browser_snapshot', {},
                        '### Snapshot\n- paragraph [ref=e1]: Source '+str(number),
                        'observe-'+str(number), transport=transport)
    arguments = {key: deepcopy(receipt[key]) for key in ('summary', 'next_step', 'source_ids')}
    if 'record_keys' in receipt:
        arguments['record_keys'] = deepcopy(receipt['record_keys'])
    result += group('work_checkpoint', arguments, json.dumps(receipt, ensure_ascii=False),
                    'checkpoint-call', transport=transport)
    result[-2]['model_metadata'] = {'opaque': ['unchanged', 0, False]}
    return result


@pytest.mark.parametrize('transport', ['native', 'native-string', 'json'])
@pytest.mark.parametrize('compat', [False, True])
@pytest.mark.parametrize('records', [False, True])
def test_source_selection_retires_only_its_copied_thinking_with_exact_provider_state(transport, compat, records):
    value = source_receipt(['ui-Zo\u00eb', 'ui-beta'], records=records)
    original = history(value, transport='native' if transport == 'native-string' else transport)
    if transport == 'native-string':
        function = original[-2]['tool_calls'][0]['function']
        function['arguments'] = json.dumps(function['arguments'], ensure_ascii=False, indent=2)
    before = deepcopy(original)
    seen = []
    result = retire_checkpoint(original, value, validate=lambda candidate: seen.append(deepcopy(candidate)) or candidate == value)
    expected = deepcopy(original[:2]+original[6:])
    expected[-2].pop('thinking')
    assert result == expected
    assert seen == [value]
    assert original == before
    assert result[-1]['content'] == original[-1]['content']
    assert result[-2]['tool_calls'] == original[-2]['tool_calls']
    client = LocalOllama()
    client.thinking_content_compat = compat
    client.json_tools = transport == 'json'
    wire = client.history_for_context(result)
    checkpoint = wire[-2]
    assert 'thinking' not in checkpoint
    assert '<think>' not in checkpoint['content']
    assert checkpoint['content'] == (original[-2]['_ledger_json_content'] if transport == 'json' else '')
    assert result == expected and original == before
    result[-2]['model_metadata']['opaque'].append('copied only')
    assert original == before


@pytest.mark.parametrize('ids', [[], ['ui-one'], ['ui-b', 'ui-a']])
def test_explicit_source_selection_list_keeps_exact_order_including_empty_primitive_form(ids):
    value = source_receipt(ids)
    messages = history(value)
    result = retire_checkpoint(messages, value, validate=lambda candidate: candidate == value)
    assert result[-2]['tool_calls'][0]['function']['arguments']['source_ids'] == ids
    assert json.loads(result[-1]['content'])['source_ids'] == ids


@pytest.mark.parametrize('fault', [
    'reorder', 'changed_id', 'argument_omitted', 'receipt_omitted', 'extra_argument',
    'wrong_list_type', 'wrong_item_type', 'empty_item', 'duplicate', 'too_many',
    'returned_changed_pin', 'returned_changed_view', 'returned_boolean_length',
])
def test_invalid_source_contract_never_retires_or_mutates_history(fault):
    value = source_receipt()
    messages = history(value)
    arguments = messages[-2]['tool_calls'][0]['function']['arguments']
    returned = deepcopy(value)
    if fault == 'reorder': arguments['source_ids'].reverse()
    elif fault == 'changed_id': arguments['source_ids'][0] = 'ui-other'
    elif fault == 'argument_omitted': del arguments['source_ids']
    elif fault == 'receipt_omitted': del value['source_ids']; returned = deepcopy(value)
    elif fault == 'extra_argument': arguments['retained_sources'] = deepcopy(value['retained_sources'])
    elif fault in ('wrong_list_type', 'wrong_item_type', 'empty_item', 'duplicate', 'too_many'):
        invalid = {'wrong_list_type': 'ui-alpha', 'wrong_item_type': [False],
                   'empty_item': [''], 'duplicate': ['ui-alpha', 'ui-alpha'],
                   'too_many': ['ui-'+str(i) for i in range(21)]}[fault]
        value['source_ids'] = deepcopy(invalid)
        arguments['source_ids'] = deepcopy(invalid)
        returned = deepcopy(value)
    elif fault == 'returned_changed_pin': returned['retained_sources'][0]['sha256'] = 'c'*64
    elif fault == 'returned_changed_view': returned['retained_sources'][0]['view'] = 'canonical'
    elif fault == 'returned_boolean_length':
        value['retained_sources'][0]['source_chars'] = 0
        returned = deepcopy(value); returned['retained_sources'][0]['source_chars'] = False
    messages[-1]['content'] = json.dumps(returned)
    before = deepcopy(messages)
    with pytest.raises(ContextCheckpointError):
        retire_checkpoint(messages, value, validate=lambda candidate: True)
    assert messages == before


@pytest.mark.parametrize('fault', ['host_rejects', 'host_raises', 'mixed', 'failed_response'])
def test_registered_source_integrity_and_sole_success_remain_authoritative(fault):
    value = source_receipt()
    messages = history(value)
    def validate(candidate):
        if fault == 'host_raises': raise ValueError('Intact same-scope source required')
        return fault != 'host_rejects'
    if fault == 'mixed':
        messages[-2]['tool_calls'].append({'function': {'name': 'work_source', 'arguments': {'source_id': 'ui-alpha'}}})
        messages.append({'role': 'tool', 'tool_name': 'work_source', 'content': 'Historical source.'})
    elif fault == 'failed_response': messages[-1]['content'] = 'TOOL ERROR: registered source is unavailable'
    before = deepcopy(messages)
    with pytest.raises(ContextCheckpointError):
        retire_checkpoint(messages, value, validate=validate)
    assert messages == before
