"""CPU-only checks for the postmortem history encoding comparison."""
from copy import deepcopy
import json

import pytest

from ledger.browser import function_tool, json_tool_schema
from experiments.browser_json_history_diagnostic import (
    ARMS, encode_json_history, inspect_contract, last_payload, run_probe,
)


TOOLS = [function_tool('browser_click', 'Click one observed control.', {'target': {'type': 'string'}}, ['target'])]
PREFIX = '<think>\nI already observed the saved record.\n</think>\n\n'


def payload():
    return {'model': 'local-fixture-model', 'stream': False, 'think': True, 'truncate': False, 'shift': False,
        'keep_alive': '5m', 'options': {'num_ctx': 32768, 'num_predict': 8192, 'temperature': .6},
        'format': json_tool_schema(TOOLS),
        'messages': [{'role': 'system', 'content': 'Unchanged static protocol.'},
            {'role': 'user', 'content': 'One original task.'},
            {'role': 'assistant', 'content': PREFIX, 'thinking': 'My exact model-owned reasoning.',
             'tool_calls': [{'id': 'call-exact', 'function': {'name': 'browser_click',
                 'arguments': {'target': 'p7', 'literal_for_codec_only': 'Québec\nline 2'}}}]},
            {'role': 'tool', 'tool_name': 'browser_click', 'tool_call_id': 'call-exact',
             'content': 'Exact observation with punctuation. Do not reinterpret.'}]}


def fixture(tmp_path):
    source = tmp_path/'model-calls.jsonl'
    first = payload(); first['messages'][1]['content'] = 'Earlier ignored payload'
    source.write_text(json.dumps({'payload': first})+'\n'+json.dumps({'payload': payload()})+'\n', encoding='utf-8')
    (tmp_path/'input.json').write_text(json.dumps({'tools': TOOLS}), encoding='utf-8')
    return source


def test_transformation_changes_only_tool_wire_encoding_and_preserves_input():
    original = payload(); before = deepcopy(original)
    modified, indexes = encode_json_history(original)
    assert indexes == [2] and original == before
    changed = modified['messages'][2]
    expected = deepcopy(original['messages'][2]); calls = expected.pop('tool_calls')
    expected['content'] += json.dumps({'tool': calls[0]['function']['name'],
                                      'arguments': calls[0]['function']['arguments']}, ensure_ascii=False)
    assert changed == expected
    restored = deepcopy(modified); restored['messages'][2] = before['messages'][2]
    assert restored == before
    assert modified['messages'][3] == original['messages'][3]  # Even native call-ID metadata is unchanged.


def test_multiple_calls_nonassistant_and_empty_calls_are_not_rewritten():
    original = payload()
    original['messages'] += [
        {'role': 'assistant', 'content': 'Earlier text', 'tool_calls': [
            {'function': {'name': 'a', 'arguments': {}}}, {'function': {'name': 'b', 'arguments': {}}}]},
        {'role': 'tool', 'content': 'result', 'tool_calls': [{'function': {'name': 'x', 'arguments': {}}}]},
        {'role': 'assistant', 'content': 'Final prose', 'tool_calls': []}]
    modified, indexes = encode_json_history(original)
    assert indexes == [2]
    assert modified['messages'][4:] == original['messages'][4:]


def test_fixed_three_pairs_have_exact_payloads_without_feedback_or_dispatch(tmp_path):
    source = fixture(tmp_path); original_bytes = source.read_bytes()
    requests = []
    def request(path, value):
        requests.append((path, deepcopy(value)))
        # A tool response is recorded, never executed or fed into the next pair.
        return {'message': {'content': '{"tool":"browser_click","arguments":{"target":"p7"}}'},
                'done_reason': 'stop', 'prompt_eval_count': 10, 'eval_count': 5}
    report = run_probe(source, tmp_path/'probe', request=request)
    assert len(requests) == 6
    expected = payload(); encoded, _ = encode_json_history(expected)
    for index, seed in enumerate((7, 17, 41)):
        for offset, base in enumerate((expected, encoded)):
            wanted = deepcopy(base); wanted['options']['seed'] = seed
            assert requests[index*2+offset] == ('/api/chat', wanted)
    assert report['completed_completions'] == 6 and report['source_unchanged']
    assert report['actions_dispatched'] == report['grader_calls'] == 0
    assert all(r['contract'] == {'valid': True, 'kind': 'tool', 'tool': 'browser_click'} for r in report['results'])
    assert source.read_bytes() == original_bytes
    manifest = json.loads((tmp_path/'probe/manifest.json').read_text())
    assert manifest['seeds'] == [7, 17, 41] and manifest['arms'] == list(ARMS)
    assert manifest['planned_completions'] == 6 and manifest['changed_assistant_indexes'] == [2]


@pytest.mark.parametrize('content,kind,valid', [
    ('{"answer":"{\\"tool\\":\\"browser_click\\",\\"arguments\\":{\\"target\\":\\"p7\\"}}"}', 'answer', True),
    ('{"browser_click":{"target":"p7"}}', 'invalid', False),
    ('{"tool":"browser_click","arguments":{"target":"p7"},"answer":"Done"}', 'invalid', False),
    ('{"answer":"One","answer":"Two"}', 'invalid', False),
])
def test_contract_inspection_never_repairs_or_unwraps_model_output(content, kind, valid):
    response = {'message': {'content': content, 'thinking': 'Retained raw reasoning.'}}
    before = deepcopy(response)
    result = inspect_contract(response, TOOLS)
    assert result['valid'] is valid and result['kind'] == kind
    assert response == before


def test_invalid_outputs_and_request_errors_do_not_add_retries(tmp_path):
    source = fixture(tmp_path); calls = []
    def request(path, value):
        calls.append(deepcopy(value))
        if len(calls) == 1:
            raise RuntimeError('Synthetic unavailable response')
        return {'message': {'content': '{"browser_click":{"target":"p7"}}'}}
    report = run_probe(source, tmp_path/'probe', seeds=(17,), request=request)
    assert len(calls) == 2 and report['completed_completions'] == 2
    events = [json.loads(x) for x in (tmp_path/'probe/completions.jsonl').read_text().splitlines()]
    assert events[0]['contract']['kind'] == 'request_error'
    assert events[1]['contract']['kind'] == 'invalid'
    assert events[1]['response']['message']['content'] == '{"browser_click":{"target":"p7"}}'


def test_source_change_stops_before_next_completion(tmp_path):
    source = fixture(tmp_path); calls = []
    def request(path, value):
        calls.append(value)
        source.write_text(source.read_text()+'\n', encoding='utf-8')
        return {'message': {'content': '{"answer":"Done"}'}}
    report = run_probe(source, tmp_path/'probe', request=request)
    assert len(calls) == 1 and report['stopped'] == 'source_changed'
    assert not report['source_unchanged']


def test_existing_output_is_never_overwritten_or_sent(tmp_path):
    source = fixture(tmp_path); output = tmp_path/'probe'; output.mkdir()
    sentinel = output/'keep.txt'; sentinel.write_text('original')
    with pytest.raises(FileExistsError):
        run_probe(source, output, request=lambda *args: pytest.fail('No request may run'))
    assert sentinel.read_text() == 'original'


@pytest.mark.parametrize('seeds', [(), (7, 7), (True,), (-1,)])
def test_invalid_pair_configuration_never_starts_request(tmp_path, seeds):
    source = fixture(tmp_path)
    with pytest.raises(ValueError):
        run_probe(source, tmp_path/'probe', seeds=seeds, request=lambda *args: pytest.fail('No request may run'))
    assert not (tmp_path/'probe').exists()


def test_last_saved_chat_selected_without_later_metadata_request(tmp_path):
    source = fixture(tmp_path)
    with source.open('a') as stream:
        stream.write(json.dumps({'path': '/api/show', 'payload': {'model': 'not-a-chat'}})+'\n')
    selected, line = last_payload(source)
    assert selected == payload() and line == 2
