"""Context integrity contracts before implementing checkpoint retirement.

Sources: docs/browser-hard-task-verification.md, the small03 raw transcript,
and the existing native/JSON assistant-tool protocol invariants.
"""
from copy import deepcopy
import json

import pytest

from ledger.browser_context import (
    ContextCheckpointError, compact_native_observations, retire_checkpoint,
)


def snapshot(label, reference='e1', *, url='https://example.test/people', source=None, count=1):
    text = ('### Page\n- Page URL: ' + url + '\n- Page Title: People\n### Snapshot\n'
            + '- generic [ref=' + reference + ']: ' + label + '\n'
            + '- textbox "Search by email" [ref=e99]\n')
    if source is not None:
        text += ('\n\n### Ledger observation\nsource_id: ' + source
                 + '\nobservations_since_checkpoint: ' + str(count)
                 + '\nHistorical source references are not current controls.\n')
    return text


def tool_group(name, args, text, *, identity, thinking='Model-owned reasoning', metadata=False):
    assistant = {'role': 'assistant', 'content': '', 'thinking': thinking,
                 'tool_calls': [{'id': identity, 'function': {'name': name, 'arguments': args}}]}
    if metadata:
        # JSON-origin calls have canonical function data and no native call ID.
        assistant['tool_calls'][0].pop('id')
        assistant['_ledger_json_content'] = json.dumps({'tool': name, 'arguments': args})
    result = {'role': 'tool', 'tool_name': name, 'tool_call_id': identity, 'content': text}
    if metadata:
        result.pop('tool_call_id')
    return [assistant, result]


def receipt(identity='cp1', *, record_keys=None):
    value = {'kind': 'ledger_work_checkpoint', 'checkpoint_id': identity, 'scope': 'task-one',
            'summary': 'I saved exact observed source fields and my own progress claims.',
            'next_step': 'Read the next stored item, then verify the current UI.',
            'record_count': 3, 'status_counts': {'pending': 2, 'done': 1},
            'authored_by': 'model', 'verified': False}
    if record_keys is not None:
        value['record_keys'] = deepcopy(record_keys)
        value['retained_records'] = [{'key': key, 'revision': index+1, 'sha256': 'a'*64}
                                     for index, key in enumerate(record_keys)]
    return value


def checkpoint_group(value=None, *, metadata=False):
    value = value or receipt()
    args = {key: value[key] for key in ('summary', 'next_step')}
    if 'record_keys' in value:
        args['record_keys'] = deepcopy(value['record_keys'])
    return tool_group('work_checkpoint', args, json.dumps(value), identity='checkpoint-call',
                      thinking='My explicit checkpoint state.', metadata=metadata)


def complete_history(*, metadata=False, value=None):
    messages = [{'role': 'system', 'content': 'Fixed protocol.'},
                {'role': 'user', 'content': 'Keep every exact name and address.\n  Keep spacing.'}]
    for i in range(3):
        messages += tool_group('browser_snapshot', {}, snapshot(f'Person {i}', f'e{i+1}'),
                               identity=f'ui-{i}', thinking=f'Reasoning {i}', metadata=metadata)
    messages += checkpoint_group(value, metadata=metadata)
    return messages


def test_short_superseded_snapshots_lose_stale_refs_but_keep_exact_source_values():
    literal = 'Zoë O\'Connor; Zoe+west@EXAMPLE.test; literal [ref=inside-source]'
    original = [{'role': 'system', 'content': 'Instructions'},
                {'role': 'user', 'content': 'Collect every source first.'}]
    for i in range(3):
        original += tool_group('browser_snapshot', {}, snapshot(literal + str(i), f'f{i}e4'),
                               identity=f'call-{i}', thinking=f'Reasoning {i}')
    assert len(original[3]['content']) < 3000
    before = deepcopy(original)
    compacted = compact_native_observations(original)
    assert 'f0e4' not in compacted[3]['content'] and '[ref=e99]' not in compacted[3]['content']
    assert literal + '0' in compacted[3]['content']
    assert '- Page URL: https://example.test/people' in compacted[3]['content']
    assert compacted[-4:] == original[-4:]
    assert original == before
    assert [m['thinking'] for m in compacted if m['role'] == 'assistant'] == ['Reasoning 0', 'Reasoning 1', 'Reasoning 2']


def test_quoted_ref_text_and_colons_are_source_data_not_control_annotations():
    source = ('### Page\n- Page URL: https://example.test/\n### Snapshot\n'
              '- textbox "Client [ref=literal]: exact\\\"quote" [ref=e1]: a [ref=body]\n'
              '- paragraph [ref=e2]: Please preserve [ref=body2]\n')
    messages = [{'role': 'tool', 'tool_name': 'browser_snapshot', 'content': source}]
    messages += [{'role': 'tool', 'tool_name': 'browser_snapshot', 'content': snapshot(str(i))} for i in range(2)]
    result = compact_native_observations(messages)[0]['content']
    assert '"Client [ref=literal]: exact\\\"quote"' in result
    assert 'a [ref=body]' in result and 'Please preserve [ref=body2]' in result
    assert '[ref=e1]' not in result and '[ref=e2]' not in result


def test_old_dom_metadata_drops_without_dropping_url_title_status_or_rendered_text():
    source = ('### DOM metadata (untrusted page content)\n### Result\n[{"html":"hidden markup"}]\n'
              + snapshot('Exact source text') + '- status [ref=e18]: Saved ID R-0042\n')
    messages = [{'role': 'tool', 'tool_name': 'browser_navigate', 'content': source}]
    messages += [{'role': 'tool', 'tool_name': 'browser_snapshot', 'content': snapshot(str(i))} for i in range(2)]
    result = compact_native_observations(messages)[0]['content']
    assert 'DOM metadata' not in result and 'hidden markup' not in result
    for exact in ('- Page URL: https://example.test/people', '- Page Title: People', 'Exact source text', 'Saved ID R-0042'):
        assert exact in result


def test_duplicate_compaction_ignores_runtime_counters_and_keeps_immutable_source_reference():
    messages = [{'role': 'tool', 'tool_name': 'browser_snapshot',
                 'content': snapshot('Exact repeated page', f'e{i}', source=f'source-{i}', count=i+1)} for i in range(3)]
    before = deepcopy(messages)
    result = compact_native_observations(messages)
    assert 'Identical rendered observation' in result[0]['content']
    assert 'source-2' in result[0]['content'] and 'source-0' in result[0]['content']
    assert 'observations_since_checkpoint' not in result[0]['content']
    assert result[1:] == before[1:]
    assert compact_native_observations(result) == result


def test_different_urls_or_source_values_never_deduplicate():
    messages = [{'role': 'tool', 'tool_name': 'browser_snapshot',
                 'content': snapshot('Same text', 'e1', url='https://example.test/?page=1')},
                {'role': 'tool', 'tool_name': 'browser_snapshot',
                 'content': snapshot('Same text', 'e2', url='https://example.test/?page=2')},
                {'role': 'tool', 'tool_name': 'browser_snapshot', 'content': snapshot('Different text', 'e3')},
                {'role': 'tool', 'tool_name': 'browser_snapshot', 'content': snapshot('Newest text', 'e4')}]
    result = compact_native_observations(messages)
    assert 'Identical rendered observation' not in result[0]['content']
    assert 'Same text' in result[0]['content'] and '?page=1' in result[0]['content']
    assert 'Same text' in result[1]['content'] and '?page=2' in result[1]['content']


def test_memory_sources_and_other_results_do_not_age_current_ui():
    ui = {'role': 'tool', 'tool_name': 'browser_snapshot', 'content': snapshot('Current control', 'e42')}
    messages = [deepcopy(ui), {'role': 'tool', 'tool_name': 'work_source', 'content': snapshot('Historical source', 'e1')},
                {'role': 'tool', 'tool_name': 'work_read', 'content': '{"records":[]}'}]
    assert compact_native_observations(messages) == messages
    assert compact_native_observations(messages)[0] == ui


def test_structured_ui_counts_for_recency_but_is_not_rewritten():
    native = {'role': 'tool', 'tool_name': 'browser_snapshot', 'content': snapshot('Old source', 'e88')}
    structured = [{'role': 'tool', 'tool_name': 'browser_snapshot', 'content': json.dumps({
        'observation': {'url': 'https://example.test/', 'text': f'Current {i}', 'controls': [{'ref': f'c{i}'}]}})}
        for i in range(2)]
    result = compact_native_observations([native, *structured])
    assert '[ref=e88]' not in result[0]['content']
    assert 'Old source' in result[0]['content']
    assert result[1:] == structured


@pytest.mark.parametrize('metadata', [False, True])
def test_successful_checkpoint_preserves_instructions_recent_complete_groups_and_exact_metadata(metadata):
    original = complete_history(metadata=metadata)
    before = deepcopy(original)
    value = receipt()
    result = retire_checkpoint(original, value, validate=lambda candidate: candidate == value)
    expected = deepcopy(original[:2] + original[4:])
    del expected[-2]['thinking']
    assert result == expected
    assert original == before
    assert [m['role'] for m in result] == ['system', 'user', 'assistant', 'tool', 'assistant', 'tool', 'assistant', 'tool']
    assert result[-2:] == expected[-2:]
    assert 'thinking' not in result[-2]
    assert 'Reasoning 0' not in json.dumps(result)
    assert 'Reasoning 1' in json.dumps(result) and 'Reasoning 2' in json.dumps(result)


def test_checkpoint_preserves_all_user_system_turns_and_visible_previous_finals_in_order():
    original = complete_history()
    extra = [{'role': 'assistant', 'content': 'Earlier visible final.', 'thinking': 'Earlier state.'},
             {'role': 'user', 'content': 'Follow-up instruction, verbatim.  '},
             {'role': 'system', 'content': 'Additional fixed protocol.'}]
    original[2:2] = extra
    result = retire_checkpoint(original, receipt(), validate=lambda value: value == receipt())
    assert result[:5] == original[:5]
    expected_checkpoint = deepcopy(original[-2:])
    del expected_checkpoint[0]['thinking']
    assert result[-2:] == expected_checkpoint


def test_checkpoint_retains_all_siblings_of_a_recent_batched_ui_group():
    original = complete_history()
    call = original[-4]
    call['tool_calls'].append({'id': 'store-sibling', 'function': {'name': 'work_store', 'arguments': {'key': 'item'}}})
    sibling = {'role': 'tool', 'tool_name': 'work_store', 'tool_call_id': 'store-sibling', 'content': '{"stored":true}'}
    original.insert(len(original)-2, sibling)
    result = retire_checkpoint(original, receipt(), validate=lambda value: value == receipt())
    assert sibling in result
    assert next(m for m in result if m.get('tool_call_id') == 'ui-2') in result
    expected = deepcopy(original[-5:])
    del expected[-2]['thinking']
    assert result[-5:] == expected


@pytest.mark.parametrize('json_mode', [False, True])
@pytest.mark.parametrize('compat', [False, True])
@pytest.mark.parametrize('selected_records', [False, True])
def test_retired_history_replays_through_actual_native_and_json_provider_adapters(json_mode, compat, selected_records):
    from ledger.browser import LocalOllama, function_tool
    value = receipt(record_keys=['avery', 'sam'] if selected_records else None)
    value['summary'] = 'Avery is pending. Sam is pending.'
    value['next_step'] = 'Read Avery before choosing the next UI action.'
    original = complete_history(metadata=json_mode, value=value)
    # SMALL07 checkpoint39's pre-checkpoint thought contradicted its summary.
    stale_thinking = 'Skip Avery and proceed to Sam as the next person.'
    original[-2]['thinking'] = stale_thinking
    before_original = deepcopy(original)
    retained = retire_checkpoint(original, value, validate=lambda candidate: candidate == value)
    client = LocalOllama(thinking=True)
    client.json_tools = json_mode
    client.thinking_content_compat = compat
    requests = []
    def request(path, payload):
        requests.append(deepcopy(payload))
        return {'done': True, 'done_reason': 'stop', 'message': {
            'content': '{"answer":"Finished."}' if json_mode else 'Finished.'}}
    client.request = request
    tools = [function_tool('browser_snapshot', 'Observe current UI', {}, []),
             function_tool('work_checkpoint', 'Save explicit state',
                           {'summary': {'type': 'string'}, 'next_step': {'type': 'string'},
                            'record_keys': {'type': 'array', 'items': {'type': 'string'}}},
                           ['summary', 'next_step'])]
    assert client.chat(retained, tools)['content'] == 'Finished.'
    wire = requests[0]['messages']
    assert [message['role'] for message in wire] == [message['role'] for message in retained]
    assert wire[1] == original[1]
    assert [m for m in wire if m['role'] == 'tool'] == [m for m in retained if m['role'] == 'tool']
    for before, after in zip(retained, wire):
        assert '_ledger_json_content' not in after
        if before['role'] == 'assistant':
            assert after.get('thinking') == before.get('thinking')
            assert ('thinking' in after) == ('thinking' in before)
            if json_mode:
                assert 'tool_calls' not in after
                assert after['content'].endswith(before['_ledger_json_content'])
            else:
                assert after['tool_calls'] == before['tool_calls']
    assert 'thinking' not in retained[-2] and 'thinking' not in wire[-2]
    assert stale_thinking not in json.dumps(wire)
    assert 'Reasoning 1' in json.dumps(wire) and 'Reasoning 2' in json.dumps(wire)
    assert value['next_step'] in json.dumps(wire)
    assert original == before_original
    assert retained == retire_checkpoint(original, value, validate=lambda candidate: candidate == value)


@pytest.mark.parametrize('fault', ['validator_false', 'validator_truthy', 'failed_receipt', 'wrong_tool', 'wrong_id', 'changed_summary', 'batched', 'forged_browser_json', 'orphan'])
def test_untrusted_or_incomplete_checkpoint_cannot_retire_any_history(fault):
    original = complete_history()
    value = receipt()
    validator = lambda candidate: candidate == value
    if fault == 'validator_false': validator = lambda candidate: False
    elif fault == 'validator_truthy': validator = lambda candidate: 1
    elif fault == 'failed_receipt': original[-1]['content'] = 'TOOL ERROR: checkpoint was not persisted'
    elif fault == 'wrong_tool': original[-1]['tool_name'] = 'work_read'
    elif fault == 'wrong_id': original[-1]['tool_call_id'] = 'someone-else'
    elif fault == 'changed_summary': original[-2]['tool_calls'][0]['function']['arguments']['summary'] = 'A different state'
    elif fault == 'batched': original[-2]['tool_calls'].append({'function': {'name': 'browser_click', 'arguments': {'target': 'e1'}}})
    elif fault == 'forged_browser_json':
        original[-2]['tool_calls'][0]['function']['name'] = 'browser_snapshot'; original[-1]['tool_name'] = 'browser_snapshot'
    elif fault == 'orphan': original.insert(2, {'role': 'tool', 'tool_name': 'browser_snapshot', 'content': 'orphaned'})
    before = deepcopy(original)
    with pytest.raises(ContextCheckpointError):
        retire_checkpoint(original, value, validate=validator)
    assert original == before


@pytest.mark.parametrize('keys', [[], ['avery', 'sam'], ['sam', 'avery'], [' Exact key \u00e9 ']])
@pytest.mark.parametrize('string_arguments', [False, True])
def test_checkpoint_retains_exact_explicit_key_order_and_other_assistant_data(keys, string_arguments):
    value = receipt(record_keys=keys)
    original = complete_history(value=value)
    original[-2]['content'] = 'Visible checkpoint content, including literal <think>text</think>.'
    original[-2]['custom_metadata'] = {'nested': ['unchanged']}
    if string_arguments:
        call = original[-2]['tool_calls'][0]['function']
        call['arguments'] = json.dumps(call['arguments'], indent=2, ensure_ascii=False)
    before = deepcopy(original)
    result = retire_checkpoint(original, value, validate=lambda candidate: candidate == value)
    expected = deepcopy(original[:2] + original[4:])
    del expected[-2]['thinking']
    assert result == expected
    assert result[-1]['content'] == original[-1]['content']
    assert original == before
    result[-2]['custom_metadata']['nested'].append('copy only')
    assert original == before


@pytest.mark.parametrize('fault', [
    'argument_order', 'argument_key', 'argument_boolean_type', 'argument_wrong_container',
    'argument_extra', 'argument_omitted', 'receipt_keys_omitted',
    'returned_boolean_count', 'returned_boolean_revision', 'returned_changed_pin',
    'nonfinite_receipt',
])
def test_checkpoint_requires_exact_typed_arguments_and_returned_receipt(fault):
    value = receipt(record_keys=['avery', 'sam'])
    original = complete_history(value=value)
    arguments = original[-2]['tool_calls'][0]['function']['arguments']
    returned = deepcopy(value)
    if fault == 'argument_order':
        arguments['record_keys'].reverse()
    elif fault == 'argument_key':
        arguments['record_keys'][0] = 'Avery'
    elif fault == 'argument_boolean_type':
        value['record_keys'] = [0]
        returned = deepcopy(value)
        arguments['record_keys'] = [False]
    elif fault == 'argument_wrong_container':
        arguments['record_keys'] = value['record_keys'] = 'avery'
        returned = deepcopy(value)
    elif fault == 'argument_extra':
        arguments['invented'] = 'unsupported'
    elif fault == 'argument_omitted':
        del arguments['record_keys']
    elif fault == 'receipt_keys_omitted':
        del value['record_keys']
        returned = deepcopy(value)
    elif fault == 'returned_boolean_count':
        value['status_counts']['pending'] = 0
        returned = deepcopy(value)
        returned['status_counts']['pending'] = False
    elif fault == 'returned_boolean_revision':
        returned['retained_records'][0]['revision'] = True
    elif fault == 'returned_changed_pin':
        returned['retained_records'][0]['sha256'] = 'b'*64
    elif fault == 'nonfinite_receipt':
        value['status_counts']['pending'] = float('nan')
        returned = deepcopy(value)
    original[-1]['content'] = json.dumps(returned)
    before = deepcopy(original)
    with pytest.raises(ContextCheckpointError):
        retire_checkpoint(original, value, validate=lambda candidate: True)
    assert original == before


def test_legacy_receipt_rejects_boolean_integer_alias_in_tool_response():
    value = receipt()
    value['status_counts']['pending'] = 0
    original = complete_history(value=value)
    returned = deepcopy(value)
    returned['status_counts']['pending'] = False
    original[-1]['content'] = json.dumps(returned)
    before = deepcopy(original)
    with pytest.raises(ContextCheckpointError):
        retire_checkpoint(original, value, validate=lambda candidate: candidate == value)
    assert original == before


def test_thousands_of_sources_with_explicit_checkpoints_have_bounded_active_history():
    # The durable source archive is owned by the notebook. This helper only
    # selects active messages after explicit model checkpoints.
    sources = {}
    messages = [{'role': 'system', 'content': 'Fixed protocol'}, {'role': 'user', 'content': 'Process all sources exactly.'}]
    maximum = 0
    for number in range(1000):
        exact = f'Exact source {number}: person+{number}@directory.test'
        sources[number] = exact
        messages += tool_group('browser_snapshot', {}, snapshot(exact, f'e{number}'), identity=f'call-{number}')
        if (number+1) % 8 == 0:
            value = receipt(f'cp-{number}')
            messages += checkpoint_group(value)
            messages = retire_checkpoint(messages, value, validate=lambda candidate: candidate == value)
        maximum = max(maximum, len(json.dumps(messages, ensure_ascii=False)))
    assert maximum < 15000
    assert len(messages) <= 8
    assert len(sources) == 1000
    assert sources[0] == 'Exact source 0: person+0@directory.test'
    assert sources[999] == 'Exact source 999: person+999@directory.test'
    assert messages[:2] == [{'role': 'system', 'content': 'Fixed protocol'}, {'role': 'user', 'content': 'Process all sources exactly.'}]


def test_actual_persisted_notebook_authorizes_only_its_fresh_checkpoint_call(tmp_path):
    from ledger.browser_work import WorkNotebook
    path = tmp_path / 'work.sqlite3'
    notebook = WorkNotebook(path, 'task-one')
    try:
        value = notebook.checkpoint('My model-authored plan.', 'Observe the next real page.')
        messages = complete_history()[:-2] + checkpoint_group(value)
        result = retire_checkpoint(messages, value, validate=notebook.validate_checkpoint)
        expected = deepcopy(messages[:2] + messages[4:])
        del expected[-2]['thinking']
        assert result == expected
        # Query/reopen must not manufacture a new successful dispatch boundary.
        reopened = WorkNotebook(path, 'task-one')
        try:
            persisted = reopened.read_checkpoint(value['checkpoint_id'])
            assert persisted == value
            with pytest.raises(ContextCheckpointError, match='not registered'):
                retire_checkpoint(messages, persisted, validate=reopened.validate_checkpoint)
        finally:
            reopened.close()
    finally:
        notebook.close()
