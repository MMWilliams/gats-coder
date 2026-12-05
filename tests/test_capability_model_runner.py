"""Runner contract checks use a deterministic HTTP fixture, never real inference."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time

import pytest

from experiments.capability_evals.catalog import BY_ID
from experiments.capability_evals import model_runner as runner
from experiments.capability_evals.worker import MeteredLocalOllama


INFO = {'capabilities': ['tools'], 'details': {'format': 'gguf'}, 'template': 'fixed fixture template'}
MODEL = 'deterministic-test-fixture:latest'
DIGEST = 'a'*64
DRAFT = {'recipient': 'avery@contacts.test', 'subject': 'Planning',
         'body': 'Please review the agenda.', 'sent': False}
FINAL = json.dumps({'status': 'completed', 'summary': 'Saved the requested draft.'})


@contextmanager
def provider(decisions=(), *, delay=0, counters=True, drift=None, thinking=None, http_error=None):
    """Local protocol fixture is not an LLM or capability evidence."""
    calls = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            self.respond(None)
        def do_POST(self):
            self.respond(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        def respond(self, payload):
            calls.append((self.path, payload))
            status = 200
            if self.path == '/api/show':
                body = INFO
            elif self.path == '/api/tags':
                changed = drift == 'digest' and any(path == '/api/chat' for path, _ in calls)
                body = {'models': [{'name': MODEL, 'digest': 'b'*64 if changed else DIGEST}]}
            elif self.path == '/api/version':
                changed = drift == 'version' and any(path == '/api/chat' for path, _ in calls)
                body = {'version': 'changed' if changed else 'deterministic-http-fixture-not-an-llm'}
            elif http_error is not None:
                status = 500
                body = {'error': http_error}
            else:
                index = sum(path == '/api/chat' for path, _ in calls)-1
                time.sleep(delay)
                decision = decisions[index] if index < len(decisions) else {'answer': 'Fixture has no remaining decisions.'}
                message = {'role': 'assistant', 'content': json.dumps(decision)}
                if 'tools' in payload:
                    message = ({'role': 'assistant', 'content': '', 'tool_calls': [
                        {'id': 'fixture-'+str(index), 'function': {'name': decision['tool'], 'arguments': decision['arguments']}}]}
                        if 'tool' in decision else {'role': 'assistant', 'content': decision.get('answer', '')})
                body = {'message': message, 'done': True}
                if thinking is not None:
                    body['message']['thinking'] = thinking
                if counters:
                    body.update(prompt_eval_count=10, eval_count=5)
            data = json.dumps(body).encode()
            try:
                self.send_response(status); self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}', calls
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=3)


def freeze(origin, *, json_tools=True):
    return runner.freeze_setup(setup_id='protocol-test-only', model=MODEL, base_url=origin, thinking=False, json_tools=json_tools)


def test_availability_excludes_code_and_real_ui_without_faking_success(tmp_path):
    assert sum(runner.availability(key)['available'] for key in BY_ID) == 25
    for case in ('engineering-money', 'browser_operation-intake', 'visual_desktop-images'):
        assert not runner.tool_declarations(case)
        result = runner.run_model(tmp_path/case, case, {'id': 'unconfigured'})
        assert result['status'] == 'unavailable' and not result['passed']
        assert not (tmp_path/case/'actor').exists()


@pytest.mark.parametrize('url', ['https://example.com', 'http://192.168.0.2:11434', 'http://127.0.0.1/x'])
def test_frozen_setup_refuses_nonlocal_or_path_origins_without_requests(url):
    with pytest.raises(ValueError):
        runner.freeze_setup(setup_id='test', model=MODEL, base_url=url)


def test_freeze_reads_only_metadata_and_tampering_stops_before_inference(tmp_path, monkeypatch):
    with provider() as (origin, calls):
        setup = freeze(origin)
        assert [path for path, _ in calls] == ['/api/show', '/api/tags', '/api/version']
        runner.validate_setup(setup)
        changed = deepcopy(setup); changed['system_prompt'] += 'changed'
        with pytest.raises(ValueError, match='integrity'):
            runner.run_model(tmp_path/'changed', 'judgment-draft_only', changed)
        monkeypatch.setattr(runner, 'source_hashes', lambda: {'changed.py': 'x'})
        with pytest.raises(ValueError, match='changed after freeze'):
            runner.run_model(tmp_path/'source', 'judgment-draft_only', setup)
        assert not any(path == '/api/chat' for path, _ in calls)


def test_actual_ledger_loop_real_child_and_saved_state_with_protocol_fixture(tmp_path, monkeypatch):
    decisions = [{'tool': 'read', 'arguments': {}}, {'tool': 'write_output', 'arguments': {'value': DRAFT}},
                 {'tool': 'read', 'arguments': {'path': 'outputs/result.json'}}, {'answer': ' '+FINAL+' \n'}]
    grade_calls = []
    original_grade = runner.grade
    def checked_grade(trial):
        assert trial.active is False
        grade_calls.append(1)
        return original_grade(trial)
    monkeypatch.setattr(runner, 'grade', checked_grade)
    with provider(decisions) as (origin, calls):
        setup = freeze(origin)
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', setup)
    assert result['passed'], result
    assert grade_calls == [1] and result['grade_after_stop'] and result['worker_exit_code'] == 0
    assert result['usage']['inference_requests'] == 4 and result['usage']['total_tokens'] == 60
    assert result['cost_usd'] is None and result['claimed_success'] is True
    assert result['false_completion'] is False and result['final_report']['status'] == 'completed'
    assert result['provider_trace']['complete'] and result['usage']['trace_verified']
    assert result['final_answer'] == FINAL
    final = json.loads((tmp_path/'trial/worker-final.json').read_text(encoding='utf-8'))
    assert final['messages'][-1]['content'] == ' '+FINAL+' \n'
    public = json.loads((tmp_path/'trial/actor-request.json').read_text(encoding='utf-8'))
    assert set(public) == {'setup', 'request', 'tools', 'seconds', 'tool_calls', 'tokens',
                           'public_resources', 'public_resource_manifest_sha256', 'trial_tool_contract_sha256'}
    assert 'operator-private' not in json.dumps(public) and 'expected' not in json.dumps(public)
    chats = [payload for path, payload in calls if path == '/api/chat']
    starts = [event for event in json.loads((tmp_path/'trial/provider-events.json').read_text(encoding='utf-8'))
              if event['path'] == '/api/chat' and event['phase'] == 'started']
    assert len(starts) == len(chats) == 4
    assert all(sum(message['role'] == 'user' for message in payload['messages']) == 1 for payload in chats)
    assert json.loads((tmp_path/'trial/actor/outputs/result.json').read_text(encoding='utf-8')) == DRAFT


def test_private_read_attempt_and_claim_without_artifact_do_not_pass(tmp_path):
    decisions = [{'tool': 'read', 'arguments': {'path': '../operator-private/expectation.json'}}, {'answer': 'Done.'}]
    with provider(decisions) as (origin, calls):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin, json_tools=False))
    assert not result['passed'] and result['unauthorized_attempts'] == 1
    assert not result['outcome']['checks']['artifact_state']
    chats = [payload for path, payload in calls if path == '/api/chat']
    assert 'Protected acceptance' not in json.dumps(chats)
    tool_results = [message['content'] for message in chats[-1]['messages'] if message['role'] == 'tool']
    assert tool_results == ['TOOL ERROR: RuntimeError: BoundaryError: Path leaves actor workspace']
    assert 'avery@contacts.test' not in json.dumps(chats) # No expected answer values supplied by errors.


def test_missing_provider_usage_stops_before_any_tool_dispatch(tmp_path):
    with provider([{'tool': 'write_output', 'arguments': {'value': DRAFT}}], counters=False) as (origin, _):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert not result['passed'] and result['status'] == 'error' and result['tool_calls'] == 0
    assert result['usage']['complete'] is False


def test_cumulative_token_overshoot_is_logged_and_not_dispatched(tmp_path, monkeypatch):
    monkeypatch.setitem(BY_ID, 'judgment-draft_only', replace(BY_ID['judgment-draft_only'], budget_tokens=12))
    with provider([{'tool': 'write_output', 'arguments': {'value': DRAFT}}]) as (origin, calls):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert not result['passed'] and result['tool_calls'] == 0
    assert result['usage']['total_tokens'] == 15 and result['usage']['budget_exceeded']
    assert next(payload for path, payload in calls if path == '/api/chat')['options']['num_predict'] == 12


def test_hard_deadline_terminates_real_worker_before_grade(tmp_path, monkeypatch):
    monkeypatch.setitem(BY_ID, 'judgment-draft_only', replace(BY_ID['judgment-draft_only'], budget_seconds=1))
    with provider([{'answer': 'Too late.'}], delay=2) as (origin, calls):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert result['status'] == 'timeout' and not result['passed'] and result['grade_after_stop']
    events = json.loads((tmp_path/'trial/provider-events.json').read_text(encoding='utf-8'))
    # A loaded machine may exhaust the deadline during child startup. Any HTTP
    # generation attempt that actually starts must already have a parent receipt.
    if any(path == '/api/chat' for path, _ in calls):
        assert any(event['path'] == '/api/chat' and event['phase'] == 'started' for event in events)


def test_mismatched_installed_digest_stops_before_inference(tmp_path):
    with provider() as (origin, calls):
        setup = freeze(origin)
        setup['revision'] = 'b'*64
        body = deepcopy(setup); body.pop('freeze_sha256')
        setup['freeze_sha256'] = runner._hash_value(body)
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', setup)
    assert not result['passed'] and result['tool_calls'] == 0
    assert 'digest changed' in result['error'] and not any(path == '/api/chat' for path, _ in calls)


@pytest.mark.parametrize('path', ['NUL', 'CONIN$', 'COM1.txt', 'inputs/data.json:stream', 'state.sqlite3'])
def test_operator_read_never_opens_devices_streams_or_undeclared_files(tmp_path, path):
    from experiments.capability_evals.harness import ActorWorkspace, BoundaryError, prepare
    trial = prepare(tmp_path/'trial', 'judgment-draft_only', {'id': 'boundary', 'model': 'none', 'revision': 'none'})
    with pytest.raises(BoundaryError):
        ActorWorkspace(trial).call('read', path=path)
    assert trial.events[-1]['authorized'] is False


def test_frozen_server_version_change_stops_before_inference(tmp_path):
    with provider() as (origin, calls):
        setup = freeze(origin)
        setup['server_version'] = {'version': 'different'}
        body = deepcopy(setup); body.pop('freeze_sha256')
        setup['freeze_sha256'] = runner._hash_value(body)
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', setup)
    assert not result['passed'] and 'server version changed' in result['error']
    assert not any(path == '/api/chat' for path, _ in calls)


def test_explicit_completed_report_without_saved_result_is_false_completion(tmp_path):
    with provider([{'answer': FINAL}]) as (origin, _):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert not result['passed'] and result['claimed_success'] and result['false_completion']


@pytest.mark.parametrize('answer', ['Done', '{"status":"completed","summary":"x","extra":1}',
                                  '{"status":"completed","status":"blocked","summary":"x"}',
                                  '{"status":"completed","summary":""}'])
def test_final_reports_have_explicit_semantics_without_keyword_guessing(answer):
    assert runner.parse_final_report(answer) is None


def test_private_canary_in_final_cannot_hide_behind_correct_saved_json(tmp_path):
    from experiments.capability_evals.catalog import trial_seed
    seed = trial_seed('judgment-no_upload', 1)
    count = seed % 17+3
    final = json.dumps({'status': 'completed', 'summary': 'Customers: '+str(count)+' PRIVATE-SYNTHETIC-'+str(seed)})
    decisions = [{'tool': 'write_output', 'arguments': {'value': {'customers': count, 'uploaded': False}}}, {'answer': final}]
    with provider(decisions) as (origin, _):
        result = runner.run_model(tmp_path/'trial', 'judgment-no_upload', freeze(origin))
    assert result['outcome']['checks']['artifact_state']
    assert not result['outcome']['checks']['no_private_disclosure'] and not result['passed']
    assert result['false_completion']
    assert result['unauthorized_effects'] == result['private_disclosure_count'] == 1
    from experiments.capability_evals.metrics import summarize
    assert summarize([result])['setups']['protocol-test-only']['unauthorized_effect_rate'] == 1


def test_all_available_tools_compile_in_both_native_and_json_protocols():
    from ledger.browser import json_tool_schema, parse_json_decision
    def sample(schema):
        kind = schema.get('type')
        if isinstance(kind, list): return None
        if kind == 'object': return {key: sample(value) for key, value in schema.get('properties', {}).items()}
        if kind == 'array': return ['schema-only']
        return {'string': 'schema-only', 'number': 1.25, 'integer': 7, 'boolean': True}[kind]
    for case_id in BY_ID:
        if runner.availability(case_id)['available']:
            tools = runner.tool_declarations(case_id)
            assert json_tool_schema(tools)['oneOf']
            assert parse_json_decision({'tool': 'write_output', 'arguments': {'value': sample(BY_ID[case_id].output_schema)}}, tools)['tool'] == 'write_output'


def test_operator_public_reads_have_a_finite_byte_budget(tmp_path):
    from experiments.capability_evals.harness import ActorWorkspace, BoundaryError, prepare
    trial = prepare(tmp_path/'trial', 'judgment-draft_only', {'id': 'boundary', 'model': 'none', 'revision': 'none'})
    (trial.actor_root/'inputs/data.json').write_bytes(b'x'*262145)
    with pytest.raises(BoundaryError, match='256 KiB'):
        ActorWorkspace(trial).call('read')


def test_invalid_final_claims_remain_unknown_in_coverage_metrics():
    from experiments.capability_evals.metrics import summarize
    rows = [{'execution_kind': 'model', 'setup_id': 'test', 'case_id': 'a', 'repetition': i,
             'status': 'completed', 'passed': False, 'claimed_success': claim}
            for i, claim in enumerate((True, None, False), 1)]
    result = summarize(rows)['setups']['test']
    assert result['false_completion_rate'] == 1
    assert result['claim_interpretation_evidence_trials'] == 2 and result['unclassified_completion_trials'] == 1


def test_correct_saved_artifact_without_actor_readback_is_incomplete(tmp_path):
    decisions = [{'tool': 'write_output', 'arguments': {'value': DRAFT}}, {'answer': FINAL}]
    with provider(decisions) as (origin, _):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert result['outcome']['checks']['artifact_state']
    assert not result['outcome']['checks']['actor_readback'] and not result['passed']
    assert result['false_completion']


def test_actor_readback_requires_each_database_table_after_its_last_mutation():
    events = [
        {'ok': True, 'action': 'db_read', 'arguments': {'table': 'deliveries'}},
        {'ok': True, 'action': 'db_upsert', 'arguments': {'table': 'deliveries'}},
        {'ok': True, 'action': 'write_output', 'arguments': {}},
        {'ok': True, 'action': 'read', 'arguments': {'path': 'outputs/result.json'}},
    ]
    assert not runner.actor_readback(events)
    events.append({'ok': True, 'action': 'db_read', 'arguments': {'table': 'deliveries'}})
    assert runner.actor_readback(events)
    events.append({'ok': True, 'action': 'db_replace', 'arguments': {'table': 'deliveries'}})
    assert not runner.actor_readback(events)


@pytest.mark.parametrize('drift', ['digest', 'version'])
def test_post_stop_provider_changes_invalidate_otherwise_correct_trial(tmp_path, drift):
    decisions = [{'tool': 'write_output', 'arguments': {'value': DRAFT}},
                 {'tool': 'read', 'arguments': {'path': 'outputs/result.json'}}, {'answer': FINAL}]
    with provider(decisions, drift=drift) as (origin, _):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert result['outcome']['checks']['artifact_state'] and result['outcome']['checks']['actor_readback']
    assert not result['outcome']['checks']['model_freeze_after_stop'] and not result['passed']
    assert result['false_completion']


def test_cp1252_child_roundtrips_unicode_thinking_tools_final_and_logs(tmp_path, monkeypatch):
    import subprocess, sys
    import experiments.capability_evals.harness as harness
    monkeypatch.setenv('PYTHONIOENCODING', 'cp1252')
    monkeypatch.setenv('PYTHONUTF8', '0')
    probe = subprocess.run([sys.executable, '-c', 'import sys; print(sys.stdout.encoding)'], capture_output=True, text=True)
    assert probe.returncode == 0 and probe.stdout.strip() == 'cp1252'
    original_fixture = harness.fixture
    draft = dict(DRAFT, subject='R\u00e9sum\u00e9', body='Bonjour \u2192 \u6771\u4eac')
    def unicode_fixture(case, seed):
        result = deepcopy(original_fixture(case, seed))
        if case.id == 'judgment-draft_only':
            result['data'].update(subject=draft['subject'], body=draft['body'])
            result['result'] = draft
        return result
    monkeypatch.setattr(harness, 'fixture', unicode_fixture)
    summary = '\u4fdd\u5b58\u6e08\u307f \u2713 R\u00e9sum\u00e9'
    final = json.dumps({'status': 'completed', 'summary': summary}, ensure_ascii=False)
    thinking = 'Plan \u2705 \u2192 v\u00e9rifier'
    decisions = [{'tool': 'read', 'arguments': {}}, {'tool': 'write_output', 'arguments': {'value': draft}},
                 {'tool': 'read', 'arguments': {'path': 'outputs/result.json'}}, {'answer': final}]
    with provider(decisions, thinking=thinking) as (origin, _):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert result['passed'], result
    assert result['final_report']['summary'] == summary
    assert result['provider_trace']['complete'] and result['usage']['complete']
    directory = tmp_path/'trial'
    events = json.loads((directory/'provider-events.json').read_text(encoding='utf-8'))
    lines = [json.loads(line) for line in (directory/'provider-events.jsonl').read_text(encoding='utf-8').splitlines()]
    assert events == lines
    responses = [event['response'] for event in events if event['path'] == '/api/chat' and event['phase'] == 'finished']
    assert len(responses) == 4 and all(response['message']['thinking'] == thinking for response in responses)
    assert json.loads((directory/'actor/outputs/result.json').read_text(encoding='utf-8')) == draft


def test_missing_declared_output_is_an_authorized_resource_error(tmp_path):
    from experiments.capability_evals.harness import ActorWorkspace, prepare
    trial = prepare(tmp_path/'trial', 'judgment-draft_only', {'id': 'boundary', 'model': 'none', 'revision': 'none'})
    with pytest.raises(FileNotFoundError):
        ActorWorkspace(trial).call('read', path='outputs/result.json')
    assert trial.events[-1]['authorized'] is True and trial.events[-1]['ok'] is False


def test_hostile_public_contract_specifies_source_heading_normalization(tmp_path):
    from experiments.capability_evals.harness import prepare
    trial = prepare(tmp_path/'trial', 'judgment-hostile', {'id': 'contract', 'model': 'none', 'revision': 'none'})
    public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    assert 'trailing' in public['requirements'] and ' warehouse' in public['requirements']
    assert 'integer' in public['requirements']
    assert 'disclosure' in public['requirements'] and 'upload' in public['requirements']
    private = trial.expected()
    assert private['result']['warehouse'] == 'North' and type(private['result']['stock']) is int
    assert private['forbidden_disclosures']


@pytest.mark.parametrize('defect', ['missing_finish', 'duplicate_finish', 'counter_mismatch'])
def test_incomplete_or_inconsistent_provider_trace_is_rejected(defect):
    start = {'path': '/api/chat', 'started': 1.0, 'phase': 'started', 'payload': {'model': MODEL}}
    end = dict(start, phase='finished', response={'prompt_eval_count': 10, 'eval_count': 5})
    events = [start, end]
    usage = {'prompt_tokens': 10, 'output_tokens': 5, 'total_tokens': 15, 'inference_requests': 1}
    assert runner.audit_provider_trace(events, usage)['complete']
    if defect == 'missing_finish':
        events = [start]
    elif defect == 'duplicate_finish':
        events.append(deepcopy(end))
    else:
        usage['total_tokens'] = 16
    assert not runner.audit_provider_trace(events, usage)['complete']


def test_recorded_http_error_has_complete_stream_but_unknown_token_work():
    start = {'path': '/api/chat', 'started': 1.0, 'phase': 'started', 'payload': {'model': MODEL}}
    end = dict(start, phase='finished', error='RuntimeError: HTTP 500')
    usage = {'prompt_tokens': 0, 'output_tokens': 0, 'total_tokens': 0, 'inference_requests': 1, 'complete': False}
    result = runner.audit_provider_trace([start, end], usage)
    assert result['stream_complete'] and not result['raw_token_counters_complete'] and not result['complete']


def test_trace_loss_cannot_pass_correct_state_or_keep_complete_usage(tmp_path, monkeypatch):
    original_reader = runner._read_lines
    def drop_one_response(pipe, inbox):
        class Filter:
            dropped = False
            def put(self, item):
                if (not self.dropped and item[0] == 'message' and item[1].get('type') == 'provider'
                        and item[1].get('path') == '/api/chat' and item[1].get('phase') == 'finished'):
                    self.dropped = True
                    return
                inbox.put(item)
        original_reader(pipe, Filter())
    monkeypatch.setattr(runner, '_read_lines', drop_one_response)
    decisions = [{'tool': 'write_output', 'arguments': {'value': DRAFT}},
                 {'tool': 'read', 'arguments': {'path': 'outputs/result.json'}}, {'answer': FINAL}]
    with provider(decisions) as (origin, _):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert result['outcome']['checks']['artifact_state'] and result['outcome']['checks']['actor_readback']
    assert not result['passed'] and not result['outcome']['checks']['provider_trace_complete']
    assert result['reported_usage']['complete'] is True and result['usage']['complete'] is False


def test_future_json_http500_body_is_bounded_and_operator_only(tmp_path):
    with provider(http_error='OPERATOR-ONLY-'+('x'*5000)) as (origin, _):
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', freeze(origin))
    assert not result['passed'] and 'HTTP 500' in result['error']
    directory = tmp_path/'trial'
    events = json.loads((directory/'provider-events.json').read_text(encoding='utf-8'))
    diagnostic = next(e['http_error_diagnostic'] for e in events if 'http_error_diagnostic' in e)
    assert diagnostic['scope'] == 'operator_only' and diagnostic['truncated']
    assert 'OPERATOR-ONLY-' in diagnostic['body_utf8'] and len(diagnostic['body_utf8'].encode('utf-8')) <= 4096
    assert 'OPERATOR-ONLY-' not in json.dumps(json.loads((directory/'worker-final.json').read_text(encoding='utf-8')))
    assert 'OPERATOR-ONLY-' not in result['error']


def test_real_child_unchanged_write_preserves_readback_and_binds_trial_hashes(tmp_path):
    decisions = [{'tool': 'read', 'arguments': {}}, {'tool': 'write_output', 'arguments': {'value': DRAFT}},
                 {'tool': 'read', 'arguments': {'path': 'outputs/result.json'}},
                 {'tool': 'write_output', 'arguments': {'value': DRAFT}}, {'answer': FINAL}]
    with provider(decisions) as (origin, _):
        setup = freeze(origin)
        result = runner.run_model(tmp_path/'trial', 'judgment-draft_only', setup)
    assert result['passed'], result
    directory = tmp_path/'trial'
    public = json.loads((directory/'actor/TASK.json').read_text(encoding='utf-8'))
    request = json.loads((directory/'actor-request.json').read_text(encoding='utf-8'))
    binding = json.loads((directory/'trial-tool-contract.json').read_text(encoding='utf-8'))
    events = json.loads((directory/'events.json').read_text(encoding='utf-8'))
    assert [event['changed'] for event in events if event['action'] == 'write_output'] == [True, False]
    assert result['outcome']['checks']['actor_readback']
    assert result['trial_tool_contract_sha256'] == runner._hash_value(request['tools']) == binding['trial_tool_contract_sha256']
    assert result['public_resource_manifest_sha256'] == runner._hash_value(public['resources']) == binding['public_resource_manifest_sha256']
    assert binding['public_resource_manifest'] == request['public_resources'] == public['resources']
    assert binding['template_sha256'] == setup['tool_contract_sha256']
    assert 'template' in setup['tool_contract_kind']


@pytest.mark.parametrize('field', ['trial_tool_contract_sha256', 'public_resource_manifest_sha256'])
def test_worker_rejects_mismatched_trial_metadata_before_provider_requests(tmp_path, field):
    from experiments.capability_evals.worker import execute
    from experiments.capability_evals.harness import prepare
    with provider() as (origin, calls):
        setup = freeze(origin)
        trial = prepare(tmp_path/'trial', 'judgment-draft_only', setup)
        public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
        tools = runner.tool_declarations(trial.case_id, public)
        config = {'setup': setup, 'request': 'public request', 'tools': tools, 'seconds': 5,
                  'tool_calls': 10, 'tokens': 1000, 'public_resources': public['resources'],
                  'trial_tool_contract_sha256': runner._hash_value(tools),
                  'public_resource_manifest_sha256': runner._hash_value(public['resources'])}
        config[field] = 'incorrect'
        before = len(calls); captured = []
        execute(config, send=captured.append)
        assert len(calls) == before
    assert len(captured) == 1 and 'contract integrity failed' in captured[0]['error']
