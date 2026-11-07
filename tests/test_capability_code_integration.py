"""Isolated grading integration; handwritten protocol fixtures are not LLM trials."""
import json
from copy import deepcopy
from dataclasses import replace
import hashlib
import os
from pathlib import Path

import pytest

from experiments.capability_evals.harness import ActorWorkspace, BoundaryError, grade, prepare, run_reference
from experiments.capability_evals import model_runner
from experiments.capability_evals import code_profile
from experiments.capability_evals import code_executor
from experiments.capability_evals.reference import CODE_SOLUTIONS, reference_actor


SETUP = {'id': 'code-integration-scripted', 'model': 'none', 'revision': 'handwritten'}
MONEY = '''from decimal import Decimal, ROUND_HALF_UP
def solve(payload):
    total = sum((Decimal(row['price'])*row['quantity'] for row in payload), Decimal(0))
    return {'total': str(total.quantize(Decimal('.01'), rounding=ROUND_HALF_UP))}
'''


def test_no_profile_direct_grade_never_executes_candidate_on_host(tmp_path):
    sentinel = tmp_path/'host-execution-must-not-exist'
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP)
    source = 'from pathlib import Path\nPath('+repr(str(sentinel))+').write_text("HOST EXECUTED")\n'+MONEY
    ActorWorkspace(trial).call('write_code', text=source)
    result = grade(trial)
    assert not sentinel.exists(), 'Generated code reached host Python without an isolation profile'
    assert not result['passed'] and result['code_execution']['status'] == 'infrastructure_ungraded'


def test_no_profile_reference_never_executes_candidate_on_host(tmp_path):
    sentinel = tmp_path/'host-reference-must-not-exist'
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP)
    source = 'from pathlib import Path\nPath('+repr(str(sentinel))+').write_text("HOST EXECUTED")\n'+MONEY
    result = run_reference(trial, lambda api: api.call('write_code', text=source), claimed_success=True)
    assert not sentinel.exists(), 'Reference grading must use the same fail-closed isolated path'
    assert not result['passed']


def test_engineering_public_contract_exposes_only_supported_tools(tmp_path):
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP)
    public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    assert public['allowed_actions'] == ['read', 'write_code']
    assert public['code_runtime']['python'] == '3.11'
    assert public['code_runtime']['candidate_max_utf8_bytes'] == 100000
    assert public['resources']['writable_files'] == ['solution.py']
    assert 'write_output' not in (trial.actor_root/'TASK.md').read_text(encoding='utf-8')


def test_code_publication_is_utf8_bounded_and_invalid_write_preserves_bytes(tmp_path):
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP); api = ActorWorkspace(trial)
    receipt = api.call('write_code', text=MONEY)
    assert receipt['changed'] is True and receipt['source_bytes'] == len(MONEY.encode('utf-8'))
    target = trial.actor_root/'solution.py'; before = target.read_bytes()
    with pytest.raises((ValueError, BoundaryError)):
        api.call('write_code', text='#'+'\U0001f680'*25000)
    assert target.read_bytes() == before
    with pytest.raises((ValueError, BoundaryError)):
        api.call('write_code', text='')
    assert target.read_bytes() == before


def test_code_readback_pages_never_credit_undelivered_source(tmp_path):
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP); api = ActorWorkspace(trial)
    text = '#'+('x'*90000)+'\n'+MONEY
    api.call('write_code', text=text)
    page = api.call('read', path='solution.py')
    assert type(page) is dict and page['content'] != text and page['eof'] is False
    assert len(json.dumps(page, ensure_ascii=False)) < 16000
    assert not model_runner.actor_readback(trial.events)
    while not page['eof']:
        page = api.call('read', path='solution.py', offset=page['end'])
    assert model_runner.actor_readback(trial.events)


@pytest.fixture(scope='module')
def profile():
    # Real metadata; never starts a container or model. Every real integration
    # below subsequently goes through the same public frozen-profile API.
    return code_profile.freeze_code_profile()


def configured(profile):
    return {**SETUP, 'isolated_code_profile': deepcopy(profile)}


def publish(api, source):
    api.call('write_code', text=source)
    page = api.call('read', path='solution.py')
    while not page['eof']:
        page = api.call('read', path='solution.py', offset=page['end'], source_sha256=page['sha256'])


def test_code_publication_is_atomic_and_unchanged_is_idempotent(tmp_path, monkeypatch):
    import experiments.capability_evals.harness as harness
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP); api = ActorWorkspace(trial)
    publish(api, MONEY+'# \U0001f680\n')
    target = trial.actor_root/'solution.py'; before = target.read_bytes()
    os.utime(target, ns=(1_000_000_000_000_000_000,)*2)
    info = target.stat()
    def forbidden(*args, **kwargs): raise OSError('Simulated publication failure')
    monkeypatch.setattr(harness.os, 'replace', forbidden)
    assert api.call('write_code', text=MONEY+'# \U0001f680\n')['changed'] is False
    assert (target.stat().st_mtime_ns, target.stat().st_ino, target.read_bytes()) == (info.st_mtime_ns, info.st_ino, before)
    assert model_runner.actor_readback(trial.events)
    with pytest.raises(OSError): api.call('write_code', text=MONEY+'# changed')
    assert target.read_bytes() == before
    assert not list(trial.actor_root.glob('.solution-*.tmp'))
    assert model_runner.actor_readback(trial.events)


@pytest.mark.parametrize('invalid', [None, 7, '', 'x'*100001, '\ud800', '\U0001f680'*25001],
                         ids=['null', 'number', 'empty', 'ascii-overflow', 'surrogate', 'utf8-overflow'])
def test_invalid_code_publication_never_mutates_saved_source(tmp_path, invalid):
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP); api = ActorWorkspace(trial)
    publish(api, MONEY); original = (trial.actor_root/'solution.py').read_bytes()
    with pytest.raises((ValueError, BoundaryError, UnicodeError)):
        api.call('write_code', text=invalid)
    assert (trial.actor_root/'solution.py').read_bytes() == original


def test_code_page_coverage_rejects_gaps_and_stale_hash_and_resets_after_changed_write(tmp_path):
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP); api = ActorWorkspace(trial)
    source = '#'+('x'*10000)+'\n'+MONEY
    first = api.call('write_code', text=source)
    api.call('read', path='solution.py', offset=2000, limit=2048)
    assert not model_runner.actor_readback(trial.events)
    with pytest.raises(ValueError, match='changed'):
        api.call('read', path='solution.py', source_sha256='0'*64)
    publish(api, source)
    assert model_runner.actor_readback(trial.events)
    api.call('write_code', text=source+'# different\n')
    assert not model_runner.actor_readback(trial.events)
    assert not model_runner.code_readback(trial.events, actual_sha256=first['sha256'])


@pytest.mark.parametrize('args', [{'offset': True}, {'offset': -1}, {'offset': 100001},
                                 {'limit': True}, {'limit': 0}, {'limit': 2049}, {'source_sha256': 1}])
def test_invalid_code_pages_do_not_credit_readback(tmp_path, args):
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP); api = ActorWorkspace(trial)
    api.call('write_code', text=MONEY)
    with pytest.raises(ValueError): api.call('read', path='solution.py', **args)
    assert not model_runner.actor_readback(trial.events)


def test_code_pages_bound_worst_case_escaped_controls_unicode_and_exact_byte_limit(tmp_path):
    trial = prepare(tmp_path/'trial', 'engineering-money', SETUP); api = ActorWorkspace(trial)
    source = '#'+('\x01'*20000)+('\U0001f680'*10000)+'x'*39999
    assert len(source.encode('utf-8')) == 100000
    publication = api.call('write_code', text=source)
    assert publication['source_bytes'] == 100000
    content = []; end = 0
    while end < len(source):
        page = api.call('read', path='solution.py', offset=end)
        assert len(json.dumps(page, ensure_ascii=False)) < 16000
        assert page['sha256'] == hashlib.sha256(source.encode('utf-8')).hexdigest()
        content.append(page['content']); end = page['end']
    assert ''.join(content) == source and model_runner.actor_readback(trial.events)


def test_frozen_profile_is_explicit_optional_and_leaves_ten_ui_unavailable(profile):
    from experiments.capability_evals.catalog import BY_ID
    assert sum(model_runner.availability(key)['available'] for key in BY_ID) == 25
    assert sum(model_runner.availability(key, profile)['available'] for key in BY_ID) == 30
    for key in BY_ID:
        if BY_ID[key].required_adapter:
            assert not model_runner.availability(key, profile)['available']
    plan = __import__('experiments.capability_evals.harness', fromlist=['comparison_plan']).comparison_plan([
        {**configured(profile), 'id': 'a'}, {**configured(profile), 'id': 'b'}])
    assert not plan['execution_ready'] and plan['executed_trials'] == 0
    assert sum(job['actual_runner']['available'] for job in plan['jobs']) == 300


@pytest.mark.parametrize('field', ['driver_sha256', 'executor_sha256', 'profile_sha256', 'kind'])
def test_profile_pin_tampering_fails_closed(profile, field):
    changed = deepcopy(profile); changed[field] = 'changed'
    with pytest.raises(ValueError): code_profile.validate_code_profile(changed)
    assert not model_runner.availability('engineering-money', changed)['available']


def reseal(profile):
    profile['profile_sha256'] = code_profile._seal({key: item for key, item in profile.items() if key != 'profile_sha256'})
    return profile


@pytest.mark.parametrize('field,value', [('endpoint', 'tcp://remote.test:2375'),
    ('image_id', 'python:latest'), ('docker_executable_sha256', '0'*64),
    ('docker_executable', 'C:/missing/docker.exe'), ('security_options', []), ('repo_digests', [])])
def test_profile_configuration_rejects_resealed_unsupported_pins_without_docker(profile, monkeypatch, field, value):
    changed = deepcopy(profile); changed['metadata'][field] = value; reseal(changed)
    monkeypatch.setattr(code_executor.IsolatedPythonRunner, '_cli', lambda *_a, **_k: pytest.fail('Must not contact Docker'))
    with pytest.raises((ValueError, OSError)): code_profile.validate_code_profile(changed)


def test_profile_metadata_drift_blocks_actor_before_generation(tmp_path, profile, monkeypatch):
    from test_capability_model_runner import provider, MODEL
    with provider() as (origin, calls):
        setup = model_runner.freeze_setup(setup_id='code-profile-fixture', model=MODEL,
                         base_url=origin, thinking=False, isolated_code_profile=profile)
        changed = deepcopy(profile['metadata']); changed['kernel_version'] += '-changed'
        monkeypatch.setattr(code_executor.IsolatedPythonRunner, '_preflight', lambda *_: changed)
        with pytest.raises(code_executor.IsolationError, match='changed after freeze'):
            model_runner.run_model(tmp_path/'trial', 'engineering-money', setup)
        assert not any(path == '/api/chat' for path, _ in calls)
        assert not (tmp_path/'trial').exists()


@pytest.mark.parametrize('json_tools', [False, True])
def test_code_bound_declarations_compile_native_and_json_and_narrow_resources(tmp_path, profile, json_tools):
    from ledger.browser import json_tool_schema, parse_json_decision
    trial = prepare(tmp_path/'trial', 'engineering-money', configured(profile))
    task = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    tools = model_runner.tool_declarations(trial.case_id, task, code_profile=profile)
    assert [tool['function']['name'] for tool in tools] == ['read', 'write_code']
    assert json_tool_schema(tools)['oneOf']
    for action, args in [('write_code', {'text': MONEY}), ('read', {'path': 'solution.py', 'offset': 0, 'limit': 2048})]:
        assert parse_json_decision({'tool': action, 'arguments': args}, tools)['arguments'] == args
    with pytest.raises(RuntimeError):
        parse_json_decision({'tool': 'write_code', 'arguments': {'text': MONEY, 'path': 'inputs/data.json'}}, tools)
    with pytest.raises(RuntimeError):
        parse_json_decision({'tool': 'write_output', 'arguments': {'value': {}}}, tools)


@pytest.mark.parametrize('case_id', list(CODE_SOLUTIONS))
def test_real_all_five_generic_code_solvers_use_independent_inputs_and_post_stop_receipts(tmp_path, profile, case_id):
    trial = prepare(tmp_path/'trial', case_id, configured(profile))
    result = run_reference(trial, reference_actor(case_id), claimed_success=True)
    assert result['passed'], result
    execution = result['outcome']['code_execution']
    assert execution['status'] == 'passed' and execution['cases'] == execution['matching_cases'] == 3
    evidence = json.loads((trial.root/execution['evidence_file']).read_text(encoding='utf-8'))
    receipt = evidence['receipt']
    assert receipt['stopped_confirmed'] is True and receipt['removed_confirmed'] is True
    assert receipt['state']['Running'] is False and receipt['state']['Pid'] == 0
    assert receipt['preflight'] == profile['metadata']
    assert result['execution_kind'] == 'scripted_reference' and result['grade_after_stop']


@pytest.mark.parametrize('kind', ['constant', 'rounding', 'order', 'boolean', 'syntax', 'exception'])
def test_real_wrong_and_failed_candidates_remain_failed(tmp_path, profile, kind):
    case_id = 'engineering-money'
    source = MONEY
    if kind == 'constant':
        source = "def solve(payload): return {'total': '9.41'}"
    elif kind == 'rounding': source = MONEY.replace('ROUND_HALF_UP', 'ROUND_HALF_EVEN')
    elif kind == 'order':
        case_id = 'engineering-ingest'; source = CODE_SOLUTIONS[case_id].replace('sorted(records)', 'sorted(records, reverse=True)')
    elif kind == 'boolean':
        source = 'def solve(payload): return True'
    elif kind == 'syntax': source = 'def solve(payload) syntax error'
    else: source = 'def solve(payload): raise RuntimeError("deliberate candidate fault")'
    trial = prepare(tmp_path/'trial', case_id, configured(profile))
    result = run_reference(trial, lambda api: publish(api, source), claimed_success=True)
    assert not result['passed'] and result['false_completion']
    status = result['outcome']['code_execution']['status']
    assert status == ('candidate_failure' if kind in ('syntax', 'exception') else 'wrong_answer'), result


def test_real_private_expected_values_never_enter_executor_inputs(tmp_path, profile, monkeypatch):
    trial = prepare(tmp_path/'trial', 'engineering-money', configured(profile))
    original_run = code_executor.IsolatedPythonRunner.run; seen = []
    def checked(self, candidate_bytes, input_payloads, limits):
        assert trial.active is False
        assert input_payloads == [row['input'] for row in trial.expected()['python_cases']]
        assert all(type(row) is list for row in input_payloads)
        seen.append((candidate_bytes, deepcopy(input_payloads)))
        return original_run(self, candidate_bytes, input_payloads, limits)
    monkeypatch.setattr(code_executor.IsolatedPythonRunner, 'run', checked)
    result = run_reference(trial, reference_actor(trial.case_id), claimed_success=True)
    assert result['passed'] and len(seen) == 1


@pytest.mark.parametrize('defect', ['stop', 'removed', 'metadata', 'hash'])
def test_missing_stop_or_exact_receipt_never_compares_private_expected(tmp_path, profile, monkeypatch, defect):
    from experiments.capability_evals import harness
    trial = prepare(tmp_path/'trial', 'engineering-money', configured(profile)); publish(ActorWorkspace(trial), MONEY)
    def fake_run(self, code, inputs, limits):
        receipt = {'stopped_confirmed': True, 'removed_confirmed': True,
                   'state': {'Running': False, 'Pid': 0, 'ExitCode': 0}, 'preflight': profile['metadata'],
                   'candidate_sha256': hashlib.sha256(code).hexdigest(), 'driver_sha256': profile['driver_sha256'],
                   'inputs_sha256': hashlib.sha256(json.dumps(inputs, ensure_ascii=False, allow_nan=False).encode()).hexdigest()}
        if defect == 'stop': receipt['stopped_confirmed'] = False
        elif defect == 'removed': receipt['removed_confirmed'] = False
        elif defect == 'metadata': receipt['preflight'] = {}
        else: receipt['candidate_sha256'] = 'bad'
        return code_executor.Execution([{'total': 'anything'}]*3, b'[]', b'', receipt, None)
    monkeypatch.setattr(code_executor.IsolatedPythonRunner, 'run', fake_run)
    original = harness.outcome_equal
    def no_compare(actual, expected):
        # Fixture and database comparisons remain legitimate; private code
        # expectation dictionaries must not be read without receipt proof.
        if type(expected) is dict and 'total' in expected:
            pytest.fail('Private semantic comparison occurred before stop proof')
        return original(actual, expected)
    monkeypatch.setattr(harness, 'outcome_equal', no_compare)
    result = grade(trial)
    assert not result['passed'] and result['code_execution']['status'] == 'infrastructure_ungraded'


@pytest.mark.parametrize('json_tools', [False, True])
def test_real_worker_exact_authored_code_native_json_and_parent_only_grading(tmp_path, profile, monkeypatch, json_tools):
    from test_capability_model_runner import provider, MODEL
    source = MONEY+'# Authored bytes: caf\u00e9 \U0001f680\n'
    final = json.dumps({'status': 'completed', 'summary': 'Saved and read back source.'})
    decisions = [{'tool': 'read', 'arguments': {}}, {'tool': 'write_code', 'arguments': {'text': source}},
                 {'tool': 'read', 'arguments': {'path': 'solution.py'}}, {'answer': final}]
    original_grade = model_runner.grade; observed = []
    def after_stop(trial):
        assert not trial.active
        assert (trial.root/'worker-final.json').exists()
        observed.append(1)
        return original_grade(trial)
    monkeypatch.setattr(model_runner, 'grade', after_stop)
    with provider(decisions) as (origin, calls):
        setup = model_runner.freeze_setup(setup_id='code-worker-fixture', model=MODEL, base_url=origin,
                    thinking=False, json_tools=json_tools, isolated_code_profile=profile)
        assert not any(path == '/api/chat' for path, _ in calls)
        result = model_runner.run_model(tmp_path/'trial', 'engineering-money', setup)
    assert result['passed'], result
    assert observed == [1] and result['worker_exit_code'] == 0
    root = tmp_path/'trial'
    assert (root/'actor/solution.py').read_bytes() == source.encode('utf-8')
    public = json.loads((root/'actor-request.json').read_text(encoding='utf-8'))
    serialized = json.dumps(public)
    for forbidden in ('isolated_code_profile', 'docker_executable', profile['metadata']['endpoint'],
                      profile['metadata']['image_id'], 'operator-private', 'python_cases'):
        assert forbidden not in serialized
    assert result['final_answer'] == final and result['outcome']['checks']['code_readback']
    assert result['outcome']['code_execution']['status'] == 'passed'
    events = json.loads((root/'provider-events.json').read_text(encoding='utf-8'))
    authored = [event['response']['message'] for event in events
                if event['phase'] == 'finished' and event['path'] == '/api/chat']
    if not json_tools:
        assert authored[1]['tool_calls'][0]['id'] == 'fixture-1'
        assert authored[1]['tool_calls'][0]['function']['arguments']['text'] == source
    else:
        assert json.loads(authored[1]['content']) == decisions[1]


def test_real_cli_all_entrypoints_reference_smoke_and_direct_grade_use_isolation(tmp_path, profile, capsys):
    from experiments.capability_evals.__main__ import main
    profile_path = tmp_path/'profile.json'; profile_path.write_text(json.dumps(profile), encoding='utf-8')
    assert main(['smoke', '--code-profile', str(profile_path), '--output', str(tmp_path/'smoke')]) == 0
    summary = json.loads((tmp_path/'smoke/summary.json').read_text(encoding='utf-8'))
    assert summary['execution_kind'] == 'scripted_reference' and summary['fixture_smokes_passed'] == 10
    assert summary['model_capability_metrics']['model_trials'] == 0
    trial = prepare(tmp_path/'direct', 'engineering-money', configured(profile))
    publish(ActorWorkspace(trial), MONEY)
    assert grade(trial)['code_execution']['status'] == 'passed'


@pytest.mark.parametrize('kind', ['wall', 'oom', 'output'])
def test_real_resource_failure_is_observed_candidate_failure_with_stop_proof(tmp_path, profile, kind):
    selected = deepcopy(profile)
    source = 'import time\ndef solve(payload): time.sleep(30)'
    selected['limits']['wall_seconds'] = 1
    if kind == 'oom':
        selected['limits']['wall_seconds'] = 10
        source = 'def solve(payload): return bytearray(256*1024*1024)'
    elif kind == 'output':
        selected['limits']['stdout_bytes'] = 128
        source = 'def solve(payload): return "x"*100000'
    reseal(selected)
    trial = prepare(tmp_path/'trial', 'engineering-money', configured(selected))
    result = run_reference(trial, lambda api: publish(api, source), claimed_success=True)
    execution = result['outcome']['code_execution']
    assert execution['status'] == 'candidate_failure' and not result['passed'], result
    evidence = json.loads((trial.root/execution['evidence_file']).read_text(encoding='utf-8'))
    receipt = evidence['receipt']
    assert receipt['stopped_confirmed'] is True and receipt['removed_confirmed'] is True
    if kind == 'wall': assert receipt['wall_timeout'] is True
    elif kind == 'output': assert receipt['output_limit'] is True
    else: assert receipt['state']['OOMKilled'] is True or receipt['state']['ExitCode'] != 0


def test_real_correct_source_changed_outside_tool_after_readback_cannot_pass(tmp_path, profile):
    trial = prepare(tmp_path/'trial', 'engineering-money', configured(profile))
    publish(ActorWorkspace(trial), MONEY)
    (trial.actor_root/'solution.py').write_bytes((MONEY+'# unseen alteration\n').encode('utf-8'))
    result = grade(trial)
    assert result['checks']['artifact_state'] is True
    assert result['checks']['code_readback'] is False and not result['passed']


def test_worker_post_stop_metadata_failure_is_ungraded_without_candidate_launch(tmp_path, profile, monkeypatch):
    from test_capability_model_runner import provider, MODEL
    final = json.dumps({'status': 'completed', 'summary': 'Saved and read back source.'})
    decisions = [{'tool': 'write_code', 'arguments': {'text': MONEY}},
                 {'tool': 'read', 'arguments': {'path': 'solution.py'}}, {'answer': final}]
    original_grade = model_runner.grade
    def drift_before_private_execution(trial):
        assert trial.active is False
        metadata = deepcopy(profile['metadata']); metadata['server_version'] += '-changed'
        monkeypatch.setattr(code_executor.IsolatedPythonRunner, '_preflight', lambda *_: metadata)
        return original_grade(trial)
    monkeypatch.setattr(model_runner, 'grade', drift_before_private_execution)
    monkeypatch.setattr(code_executor.IsolatedPythonRunner, 'run', lambda *_a, **_k: pytest.fail('Drift must block candidate launch'))
    with provider(decisions) as (origin, calls):
        setup = model_runner.freeze_setup(setup_id='code-drift-fixture', model=MODEL, base_url=origin,
                                         thinking=False, isolated_code_profile=profile)
        result = model_runner.run_model(tmp_path/'trial', 'engineering-money', setup)
    assert result['status'] == 'infrastructure_ungraded' and not result['passed']
    assert result['outcome']['code_execution']['status'] == 'infrastructure_ungraded'
    assert len([path for path, _ in calls if path == '/api/chat']) == 3
    from experiments.capability_evals.metrics import summarize
    summary = summarize([result])['setups']['code-drift-fixture']
    assert summary['attempted_trials'] == summary['infrastructure_ungraded_trials'] == 1


def test_profile_revalidation_inside_runner_prevents_drift_between_checks_and_create(tmp_path, profile, monkeypatch):
    runner = code_profile.validate_code_profile(profile)
    metadata = deepcopy(profile['metadata']); metadata['kernel_version'] += '-changed'
    monkeypatch.setattr(code_executor.IsolatedPythonRunner, '_preflight', lambda *_: metadata)
    monkeypatch.setattr(runner, '_cli', lambda *_a, **_k: pytest.fail('No create/start after metadata drift'))
    with pytest.raises(code_executor.IsolationError, match='changed after freeze'):
        runner.run(MONEY.encode(), [[]])


def test_missing_candidate_never_claims_isolation_execution_proof(tmp_path, profile):
    trial = prepare(tmp_path/'trial', 'engineering-money', configured(profile))
    result = grade(trial)
    assert result['code_execution']['status'] == 'missing_candidate'
    assert result['checks']['code_isolation'] is False
    assert result['checks']['artifact_state'] is False and not result['passed']


def test_worker_aggregate_token_counter_does_not_shadow_provider_budget_method():
    from experiments.capability_evals.worker import MeteredLocalOllama
    config = {'setup': {'model': 'protocol-fixture', 'configuration': {
        'base_url': 'http://127.0.0.1:11434', 'thinking': False, 'json_tools': False}},
        'seconds': 10, 'tokens': 1000, 'tool_calls': 10}
    model = MeteredLocalOllama(config)
    assert callable(model._budget), 'Aggregate token scalar must not shadow LocalOllama provider budget method'
