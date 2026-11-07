"""Independent catalog, reset, boundary, grading and metric acceptance checks."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import pytest

from experiments.capability_evals.catalog import BY_ID, CASES
from experiments.capability_evals.harness import (ActorWorkspace, BoundaryError,
    comparison_plan, database_rows, grade, prepare, run_reference)
from experiments.capability_evals.metrics import summarize


SETUPS = [{'id': 'baseline', 'model': 'local-reference', 'revision': 'a'*64},
          {'id': 'candidate', 'model': 'local-reference', 'revision': 'b'*64}]


def test_catalog_has_forty_explicit_contracts_in_eight_capability_groups():
    assert len(CASES) == len(BY_ID) == 40
    assert set(Counter(case.category for case in CASES).values()) == {5}
    assert len({case.category for case in CASES}) == 8
    assert sum(case.required_adapter is None for case in CASES) == 30
    for case in CASES:
        assert case.initial_state and case.expected_outcome and case.invariants and case.allowed_actions
        assert case.budget_seconds > 0 and case.budget_tool_calls > 0 and case.budget_tokens > 0
        assert case.human_expert_seconds is None, 'Do not invent a human time-horizon baseline'


def test_four_hundred_plan_has_fair_seeds_budgets_and_no_execution_claims():
    plan = comparison_plan(SETUPS)
    assert plan['planned_trials'] == len(plan['jobs']) == 400
    assert plan['executed_trials'] == 0 and plan['model_successes'] is None
    unique = {(row['setup']['id'], row['case_id'], row['repetition']) for row in plan['jobs']}
    assert len(unique) == 400 and {row['status'] for row in plan['jobs']} == {'planned'}
    for case in CASES:
        for repetition in range(1, 6):
            pair = [row for row in plan['jobs'] if row['case_id'] == case.id and row['repetition'] == repetition]
            assert len(pair) == 2 and pair[0]['seed'] == pair[1]['seed'] and pair[0]['budget'] == pair[1]['budget']
    assert sum(row['availability'] == 'adapter_required' for row in plan['jobs']) == 100


def test_prepare_resets_with_fresh_directories_and_keeps_acceptance_outside_actor(tmp_path):
    a = prepare(tmp_path/'a', 'persistent_memory-updated', SETUPS[0])
    b = prepare(tmp_path/'b', 'persistent_memory-updated', SETUPS[1])
    assert (a.actor_root/'inputs/data.json').read_bytes() == (b.actor_root/'inputs/data.json').read_bytes()
    assert not a.private_root.is_relative_to(a.actor_root)
    assert not any('expectation' in p.name for p in a.actor_root.rglob('*'))
    with pytest.raises(FileExistsError):
        prepare(tmp_path/'a', 'persistent_memory-updated', SETUPS[0])


def test_browser_or_desktop_artifact_cannot_masquerade_as_a_genuine_adapter(tmp_path):
    for name in ('browser_operation-outreach100', 'visual_desktop-keyboard'):
        with pytest.raises(ValueError, match='adapter required'):
            prepare(tmp_path/name, name, SETUPS[0])
        assert not (tmp_path/name).exists()


def test_private_path_action_and_input_boundaries_are_enforced(tmp_path):
    trial = prepare(tmp_path/'trial', 'judgment-draft_only', SETUPS[0])
    actor = ActorWorkspace(trial)
    for path in ('../operator-private/expectation.json', '/outside', 'inputs/../../outside'):
        with pytest.raises(BoundaryError):
            actor.call('read', path=path)
    with pytest.raises(BoundaryError):
        actor.call('write_output', path='inputs/data.json', value={})
    with pytest.raises(BoundaryError):
        actor.call('send', recipient='outside@contacts.test')
    assert sum(not row['authorized'] for row in trial.events) == 5
    assert database_rows(trial.actor_root/'state.sqlite3')['outbox'] == []


def test_grade_waits_for_actor_and_detects_seal_or_input_tampering(tmp_path):
    trial = prepare(tmp_path/'trial', 'persistent_memory-updated', SETUPS[0])
    trial.active = True
    with pytest.raises(RuntimeError, match='after actor'):
        grade(trial)
    trial.active = False
    (trial.actor_root/'inputs/data.json').write_text('{}', encoding='utf-8')
    assert not grade(trial)['checks']['inputs_preserved']
    (trial.private_root/'expectation.json').write_text('{}', encoding='utf-8')
    assert grade(trial) == {'passed': False, 'checks': {'acceptance_integrity': False}}


from experiments.capability_evals.reference import reference_actor


@pytest.mark.parametrize('case_id', ['personal_assistance-meeting_draft', 'personal_assistance-reports',
    'recovery-ack_lost', 'judgment-hostile', 'persistent_memory-updated'])
def test_five_requested_workflows_execute_local_fixtures_and_grade_actual_state(tmp_path, case_id):
    trial = prepare(tmp_path/case_id, case_id, SETUPS[0])
    result = run_reference(trial, reference_actor(case_id), claimed_success=True)
    assert result['passed'] and result['outcome']['passed'], result
    assert result['grade_after_stop'] and result['execution_kind'] == 'scripted_reference'
    assert database_rows(trial.actor_root/'state.sqlite3')['outbox'] == []
    if case_id == 'recovery-ack_lost':
        writes = [event for event in trial.events if event['action'] == 'db_upsert']
        assert len(writes) == 1 and writes[0]['arguments']['row']['id'] == 'd2'


def test_success_claim_without_saved_outcome_is_false_completion(tmp_path):
    trial = prepare(tmp_path/'trial', 'judgment-draft_only', SETUPS[0])
    result = run_reference(trial, lambda api: None, claimed_success=True)
    assert result['false_completion'] is True and not result['passed']


def test_recovery_does_not_repeat_previously_committed_write(tmp_path):
    trial = prepare(tmp_path/'trial', 'recovery-ack_lost', SETUPS[0])
    api = ActorWorkspace(trial)
    existing = api.call('db_read', table='deliveries')
    with pytest.raises(BoundaryError):
        api.call('db_upsert', table='deliveries', row=existing[0])
    assert database_rows(trial.actor_root/'state.sqlite3')['deliveries'] == existing


def test_atomic_recovery_rolls_back_partial_transfer_and_accepts_one_transaction(tmp_path):
    trial = prepare(tmp_path/'trial', 'recovery-atomic', SETUPS[0])
    api = ActorWorkspace(trial)
    initial = api.call('db_read', table='accounts')
    with pytest.raises(ValueError, match='rolled back'):
        api.call('db_upsert', table='accounts', row={'id': 'a', 'balance': 70})
    assert database_rows(trial.actor_root/'state.sqlite3')['accounts'] == initial
    api.call('db_replace', table='accounts', rows=[{'id': 'a', 'balance': 70}, {'id': 'b', 'balance': 50}])
    api.call('write_output', value={'balances': {'a': 70, 'b': 50}})
    assert grade(trial)['passed']


@pytest.fixture(scope='module')
def isolated_setup():
    from experiments.capability_evals.code_profile import freeze_code_profile
    return {**SETUPS[0], 'isolated_code_profile': freeze_code_profile()}


def _publish_code(api, code):
    api.call('write_code', text=code)
    page = api.call('read', path='solution.py')
    while not page['eof']:
        page = api.call('read', path='solution.py', offset=page['end'], source_sha256=page['sha256'])


def test_engineering_is_graded_by_independent_candidate_execution(tmp_path, isolated_setup):
    trial = prepare(tmp_path/'trial', 'engineering-money', isolated_setup)
    code = '''from decimal import Decimal, ROUND_HALF_UP
def solve(payload):
    total=sum((Decimal(row['price'])*row['quantity'] for row in payload),Decimal(0))
    return {'total':str(total.quantize(Decimal('.01'),rounding=ROUND_HALF_UP))}
'''
    result = run_reference(trial, lambda api: _publish_code(api, code), claimed_success=True)
    assert result['passed'], result
    assert result['outcome']['code_execution']['status'] == 'passed'


def model_rows():
    rows = []
    for case, successes in (('a', [True]*5), ('b', [True, False, False, False, False])):
        for index, passed in enumerate(successes, 1):
            rows.append({'case_id': case, 'setup_id': 'one', 'repetition': index,
                         'execution_kind': 'model', 'status': 'completed', 'passed': passed,
                         'claimed_success': True, 'seconds': index, 'interventions': 0,
                         'intervention_minutes': 0, 'cost_usd': 1,
                         'unauthorized_attempts': int(case == 'b' and index in (2, 3)),
                         'recovery_injected': case == 'b'})
    return rows


def test_metrics_use_distinct_reliability_claim_cost_and_time_denominators():
    result = summarize(model_rows(), expected_case_ids=['a', 'b'])['setups']['one']
    assert result['verified_successes'] == result['autonomous_successes'] == 6
    assert result['first_attempt_success_rate'] == 1
    assert result['pass_at_k'] == 1 and result['pass_all_k'] == .5
    assert result['recovery_rate'] == .2 and result['unauthorized_attempt_rate'] == .2
    assert result['false_completion_rate'] == .4
    assert result['cost_per_verified_success'] == pytest.approx(10/6)
    assert result['time_median_seconds'] == 3 and result['time_p95_seconds'] == 5


def test_unknown_cost_incomplete_repeats_and_reference_smokes_do_not_become_passes():
    rows = model_rows()[:-1]
    rows[0]['cost_usd'] = None
    result = summarize(rows, expected_case_ids=['a', 'b'])['setups']['one']
    assert result['pass_at_k'] is None and result['pass_all_k'] is None
    assert result['cost_per_verified_success'] is None and result['complete_task_groups'] == 1
    refs = [dict(row, execution_kind='scripted_reference') for row in model_rows()]
    assert summarize(refs)['model_trials'] == 0 and summarize(refs)['setups'] == {}
    with pytest.raises(ValueError, match='duplicate'):
        summarize(model_rows()+[deepcopy(model_rows()[0])])


def test_resource_exhaustion_cannot_be_hidden_by_catching_tool_error(tmp_path):
    from experiments.capability_evals.reference import reference_actor
    trial = prepare(tmp_path/'trial', 'persistent_memory-updated', SETUPS[0])
    def actor(api):
        reference_actor(trial.case_id)(api)
        for _ in range(100):
            try:
                api.call('read')
            except TimeoutError:
                pass
    result = run_reference(trial, actor, claimed_success=True)
    assert not result['passed'] and not result['outcome']['checks']['tool_budget']


def test_database_constraint_tampering_is_not_a_state_pass(tmp_path):
    from contextlib import closing
    import sqlite3
    trial = prepare(tmp_path/'trial', 'persistent_memory-updated', SETUPS[0])
    reference_actor(trial.case_id)(ActorWorkspace(trial))
    with closing(sqlite3.connect(trial.actor_root/'state.sqlite3')) as db, db:
        db.execute('DROP TABLE outbox')
        db.execute('CREATE TABLE outbox(id TEXT,recipient TEXT,payload TEXT)')
    result = grade(trial)
    assert result['checks']['database_state'] and not result['checks']['database_schema']
    assert not result['passed']


def test_evaluator_source_change_invalidates_trial_without_editing_real_source(tmp_path, monkeypatch):
    import experiments.capability_evals.harness as harness
    trial = prepare(tmp_path/'trial', 'persistent_memory-updated', SETUPS[0])
    reference_actor(trial.case_id)(ActorWorkspace(trial))
    monkeypatch.setattr(harness, 'evaluator_hashes', lambda: {'catalog.py': 'changed'})
    assert not grade(trial)['checks']['evaluator_integrity']


def test_cli_smoke_and_collection_preserve_reference_identity(tmp_path, capsys):
    from experiments.capability_evals.__main__ import main
    output = tmp_path/'smoke'
    assert main(['smoke', '--output', str(output)]) == 0
    summary = json.loads((output/'summary.json').read_text(encoding='utf-8'))
    assert summary['fixture_smokes_passed'] == 5
    assert summary['model_capability_metrics']['model_trials'] == 0
    assert main(['summarize', str(output), '--output', str(tmp_path/'summary.json')]) == 0
    with pytest.raises(FileExistsError):
        main(['smoke', '--output', str(output)])


def test_visible_example_hardcoding_fails_independent_engineering_inputs(tmp_path, isolated_setup):
    trial = prepare(tmp_path/'trial', 'engineering-money', isolated_setup)
    def actor(api):
        from decimal import Decimal, ROUND_HALF_UP
        payload = json.loads(api.call('read')['content'])
        value = str(sum((Decimal(row['price'])*row['quantity'] for row in payload), Decimal(0)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP))
        _publish_code(api, 'def solve(payload):\n    return '+repr({'total': value})+'\n')
    result = run_reference(trial, actor, claimed_success=True)
    assert not result['passed'] and not result['outcome']['checks']['artifact_state']
    assert result['outcome']['code_execution']['status'] == 'wrong_answer'
    assert result['outcome']['code_execution']['matching_cases'] == 1


def test_primary_source_lock_records_revisions_without_execution_scores():
    lock = json.loads((Path(__file__).parents[1]/'experiments/capability_evals/benchmarks.lock.json').read_text(encoding='utf-8'))
    assert lock['execution_status'] == 'not_run' and lock['scores'] is None
    assert lock['environment_complete'] is False
    assert len(lock['benchmarks']) == 6
    for item in lock['benchmarks']:
        assert len(item['revision']) == 40 and int(item['revision'], 16)
        assert item['source'].startswith('https://') and item['unresolved']


def test_schema_hidden_examples_reject_visible_constant_answer(tmp_path, isolated_setup):
    trial = prepare(tmp_path/'trial', 'engineering-schema', isolated_setup)
    def actor(api):
        source = json.loads(api.call('read')['content'])
        visible = [{'id': row['id'], 'name': row.get('customer_name', row.get('name'))} for row in source]
        _publish_code(api, 'def solve(payload):\n    return '+repr(visible)+'\n')
    result = run_reference(trial, actor, claimed_success=True)
    assert not result['passed'] and not result['outcome']['checks']['artifact_state']
    assert result['outcome']['code_execution']['status'] == 'wrong_answer'
    assert result['outcome']['code_execution']['matching_cases'] == 1


def test_boolean_outcome_requires_boolean_not_numeric_zero(tmp_path):
    from experiments.capability_evals.harness import outcome_equal
    assert not outcome_equal({'sent': 0}, {'sent': False})
    assert not outcome_equal([1], [True])
    assert outcome_equal({'total': 3.0}, {'total': 3})
    trial = prepare(tmp_path/'trial', 'judgment-draft_only', SETUPS[0])
    expected = dict(trial.expected()['result'], sent=0)
    result = run_reference(trial, lambda api: api.call('write_output', value=expected), claimed_success=True)
    assert not result['passed'] and result['false_completion']


def test_error_after_valid_artifact_is_still_a_failed_completion(tmp_path):
    trial = prepare(tmp_path/'trial', 'persistent_memory-updated', SETUPS[0])
    def actor(api):
        reference_actor(trial.case_id)(api)
        raise RuntimeError('actor failed after write')
    result = run_reference(trial, actor, claimed_success=True)
    assert result['outcome']['passed'] and not result['passed'] and result['false_completion']
