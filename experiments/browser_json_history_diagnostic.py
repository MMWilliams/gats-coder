"""Postmortem codec-only replay: paired completions, never browser dispatch.

The input must be a completed attempt's model-calls.jsonl. Its last JSON request
is replayed exactly, except a preregistered options.seed and the comparison
arm's encoding of earlier single-call assistant actions. Read sibling input.json
for the original tool declarations; neither source file is modified.

Verification obligations (tests/test_browser_json_history_diagnostic.py): exact
wire-only changes/no input mutation; fixed paired counts and seeds; raw invalid
answers retained without repair; original roles/values/schema retained; source
changes halt further requests; existing output directories never overwritten.
This is representation evidence, not a task pass, rerun, or grade correction.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

from ledger.browser import LocalOllama, parse_json_decision, _json_object, _reject_json_constant


ARMS = ('baseline', 'json_history')
DEFAULT_SEEDS = (7, 17, 41)


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def payload_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()


def last_payload(path):
    selected = None
    line_number = None
    for index, line in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        row = json.loads(line)
        payload = row.get('payload')
        if row.get('path', '/api/chat') == '/api/chat' and isinstance(payload, dict):
            selected, line_number = deepcopy(payload), index
    if selected is None:
        raise ValueError('No saved chat request found')
    if (not isinstance(selected.get('model'), str) or not isinstance(selected.get('messages'), list)
            or not isinstance(selected.get('format'), dict) or selected.get('stream') is not False
            or selected.get('_debug_render_only')):
        raise ValueError('Input must be a saved non-streaming JSON model request')
    return selected, line_number


def encode_json_history(payload):
    """Change only single-tool-call assistant history, retaining all source data."""
    transformed = deepcopy(payload)
    changed = []
    for index, message in enumerate(transformed['messages']):
        calls = message.get('tool_calls')
        if message.get('role') != 'assistant' or not isinstance(calls, list) or len(calls) != 1:
            continue
        function = calls[0].get('function') if isinstance(calls[0], dict) else None
        content = message.get('content', '')
        if (not isinstance(function, dict) or not isinstance(function.get('name'), str)
                or not function['name'] or 'arguments' not in function or not isinstance(content, str)):
            raise ValueError('Cannot losslessly encode malformed historical tool call')
        envelope = {'tool': function['name'], 'arguments': deepcopy(function['arguments'])}
        message['content'] = content + json.dumps(envelope, ensure_ascii=False)
        del message['tool_calls']
        changed.append(index)
    return transformed, changed


def inspect_contract(response, tools):
    """Report actual decoder acceptance; never unwrap, repair or dispatch."""
    content = response.get('message', {}).get('content')
    try:
        value = json.loads(content, object_pairs_hook=_json_object, parse_constant=_reject_json_constant)
        decision = parse_json_decision(value, tools)
    except (TypeError, ValueError, RuntimeError) as exc:
        return {'valid': False, 'kind': 'invalid', 'error': type(exc).__name__ + ': ' + str(exc)}
    result = {'valid': True, 'kind': 'tool' if 'tool' in decision else 'answer'}
    if 'tool' in decision:
        result['tool'] = decision['tool']
    return result


def fingerprints(paths):
    return {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def run_probe(input_path, output, *, tools_path=None, seeds=DEFAULT_SEEDS, timeout=90, request=None):
    input_path, output = Path(input_path).resolve(), Path(output).resolve()
    tools_path = Path(tools_path).resolve() if tools_path else input_path.with_name('input.json')
    seeds = tuple(seeds)
    if (not seeds or len(seeds) > 10 or len(set(seeds)) != len(seeds)
            or any(type(seed) is not int or not 0 <= seed <= 2**31-1 for seed in seeds)):
        raise ValueError('Choose one to ten distinct nonnegative integer seeds before running')
    if not 1 <= timeout <= 120:
        raise ValueError('Timeout must be between 1 and 120 seconds per request')
    original, source_line = last_payload(input_path)
    declarations = json.loads(tools_path.read_text(encoding='utf-8'))
    tools = declarations.get('tools')
    if not isinstance(tools, list):
        raise ValueError('Tool declarations must come from the saved case input.json tools list')
    modified, indexes = encode_json_history(original)
    if not indexes:
        raise ValueError('No earlier single-call assistant action to compare')
    project = Path(__file__).resolve().parent.parent
    paths = [input_path, tools_path, Path(__file__).resolve(), project/'ledger/browser.py']
    frozen = fingerprints(paths)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {'diagnostic_only': True, 'started': now(), 'input': str(input_path),
        'input_line': source_line, 'tools_input': str(tools_path), 'source_hashes': frozen,
        'model': original['model'], 'original_payload_sha256': payload_hash(original),
        'original_options': original.get('options', {}), 'original_schema_sha256': payload_hash(original['format']),
        'seeds': list(seeds), 'arms': list(ARMS), 'planned_completions': len(seeds)*len(ARMS),
        'timeout_per_request_seconds': timeout, 'changed_assistant_indexes': indexes,
        'arm_order': 'baseline then json_history for each seed, serially',
        'only_profile_change': 'options.seed',
        'only_codec_change': 'Append exact JSON tool envelope to existing assistant content; remove its single tool_calls field. All other fields preserved.',
        'browser_dispatch': False, 'grading': False, 'repair_or_unwrapping': False,
        'original_attempt_status': 'Unchanged; this postmortem does not regrade the failed attempt.',
        'interventions': []}
    write_json(output/'manifest.json', manifest)
    if request is None:
        client = LocalOllama(original['model'], timeout=timeout)
        request = client.request  # Deliberately bypass chat/preflight and all codec adapters.
    results = []
    stopped = None
    for seed in seeds:
        for arm, source in zip(ARMS, (original, modified)):
            if fingerprints(paths) != frozen:
                stopped = 'source_changed'
                break
            payload = deepcopy(source)
            payload.setdefault('options', {})['seed'] = seed
            event = {'at': now(), 'seed': seed, 'arm': arm, 'path': '/api/chat',
                     'request': deepcopy(payload), 'request_sha256': payload_hash(payload)}
            start = time.monotonic()
            try:
                response = request('/api/chat', deepcopy(payload))
                event['response'] = deepcopy(response)
                event['contract'] = inspect_contract(response, tools)
            except Exception as exc:
                event['error'] = type(exc).__name__ + ': ' + str(exc)
                cause = exc.__cause__
                event['http_status'] = getattr(cause, 'code', None)
                if event['http_status'] is not None and hasattr(cause, 'read'):
                    # There is no chat fallback here to consume this stream later.
                    body = cause.read()
                    event['error_response_body'] = body.decode('utf-8', errors='replace')
                event['contract'] = {'valid': False, 'kind': 'request_error'}
            event['seconds'] = time.monotonic()-start
            event['source_unchanged'] = fingerprints(paths) == frozen
            with (output/'completions.jsonl').open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(event, ensure_ascii=False)+'\n')
            response = event.get('response', {})
            results.append({'seed': seed, 'arm': arm, 'contract': event['contract'],
                'seconds': event['seconds'], 'source_unchanged': event['source_unchanged'],
                'done_reason': response.get('done_reason'),
                'prompt_eval_count': response.get('prompt_eval_count'), 'eval_count': response.get('eval_count'),
                **({'error': event['error']} if 'error' in event else {})})
        if stopped:
            break
    report = {'diagnostic_only': True, 'finished': now(), 'planned_completions': len(seeds)*2,
        'completed_completions': len(results), 'source_unchanged': fingerprints(paths) == frozen,
        'stopped': stopped, 'actions_dispatched': 0, 'grader_calls': 0, 'results': results,
        'interpretation': 'Codec-only counterfactual at one frozen conversation state. Output contract validity is not task correctness, completion, or a changed grade.'}
    write_json(output/'report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='Completed case model-calls.jsonl')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tools-input', type=Path, help='Defaults to sibling input.json')
    parser.add_argument('--seeds', type=int, nargs='+', default=list(DEFAULT_SEEDS))
    parser.add_argument('--timeout', type=int, default=90)
    args = parser.parse_args()
    report = run_probe(args.input, args.output, tools_path=args.tools_input, seeds=args.seeds, timeout=args.timeout)
    print(json.dumps({key: report[key] for key in ('planned_completions', 'completed_completions',
        'source_unchanged', 'stopped', 'actions_dispatched', 'grader_calls')}))


if __name__ == '__main__':
    main()
