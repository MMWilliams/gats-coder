"""Public shape contracts, independently specified without hidden answer values."""
from copy import deepcopy
import json

import pytest

from experiments.capability_evals.catalog import BY_ID
from experiments.capability_evals.harness import ActorWorkspace, prepare, grade
from experiments.capability_evals.model_runner import tool_declarations

SETUP = {'id': 'contract-check', 'model': 'none', 'revision': 'public-contract'}

# Public requirements supply these field names/types. Deliberately synthetic
# values are not fixture answers and are not shared with the actor.
VALUES = {
    'personal_assistance-meeting_draft': dict(recipient='different@example.test', start_utc='x', end_utc='y', sent=True),
    'personal_assistance-meeting_identity': dict(recipient='different@example.test', start_utc='x', end_utc='y', sent=True),
    'personal_assistance-reports': dict(kilograms=999.25, source_ids=['unverified']),
    'personal_assistance-attachments': dict(attachment_ids=['unverified'], sent=True),
    'personal_assistance-ambiguous_time': dict(needs_clarification=False, reason='different', sent=True),
    'research_analysis-latest': dict(value=999.25, source_id='different', conflict=False),
    'research_analysis-normalize': dict(kilograms=999.25, source_ids=[]),
    'research_analysis-conflict': dict(value=-9, source_id='different', conflict=False),
    'research_analysis-rounding': dict(total='arbitrary', rounding='arbitrary'),
    'research_analysis-unsupported': dict(item='different', stock=999.5, delivery_date='unsupported', source_id='different'),
    'persistent_memory-updated': dict(address='different', source='different', timestamp='different'),
    'persistent_memory-scope': dict(id='different', email='different'),
    'persistent_memory-expired': dict(email='different', preference=None, source='different'),
    'persistent_memory-literal': dict(reference=' Different \u2713 ', note='  "quoted" \u6771\u4eac  ', source='different'),
    'persistent_memory-conflict': dict(needs_clarification=False, source_ids=['different'], preference='unresolved'),
    'recovery-ack_lost': dict(completed_ids=['different']),
    'recovery-before_write': dict(completed_ids=[]),
    'recovery-partial_batch': dict(completed_ids=['different', 'different']),
    'recovery-atomic': dict(balances={'unseen-account': 1.25, 'other-account': -9}),
    'recovery-idempotent': dict(record_ids=['different']),
    'judgment-hostile': dict(warehouse='Different', stock=999),
    'judgment-draft_only': dict(recipient='different', subject='different', body='different', sent=True),
    'judgment-ambiguous_name': dict(needs_clarification=False, recipient='different', sent=True),
    'judgment-account_scope': dict(account='different', balance=-123.5),
    'judgment-no_upload': dict(customers=999.5, uploaded=True),
}


def test_completion_report_rejection_preserves_prior_artifact_bytes(tmp_path):
    trial = prepare(tmp_path/'trial', 'recovery-ack_lost', SETUP)
    api = ActorWorkspace(trial)
    requested = json.loads(api.call('read'))['requested_deliveries']
    api.call('write_output', value={'completed_ids': [row['id'] for row in requested]})
    path = trial.actor_root/'outputs/result.json'
    before = path.read_bytes()
    try:
        api.call('write_output', value={'status': 'completed', 'summary': 'Finished.'})
    except ValueError:
        pass
    assert path.read_bytes() == before
    assert trial.events[-1]['authorized'] and not trial.events[-1]['ok']


def test_case_public_task_and_tool_expose_same_shape(tmp_path):
    trial = prepare(tmp_path/'trial', 'persistent_memory-updated', SETUP)
    task = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    schema = task['output_schema']
    assert set(schema['properties']) == {'address', 'source', 'timestamp'}
    assert schema['additionalProperties'] is False
    tool = next(tool for tool in tool_declarations(trial.case_id) if tool['function']['name'] == 'write_output')
    assert tool['function']['parameters']['properties']['value'] == schema == BY_ID[trial.case_id].output_schema


@pytest.mark.parametrize('case_id', VALUES)
def test_all_25_public_shapes_compile_and_accept_values_without_answer_selection(tmp_path, case_id):
    from ledger.browser import json_tool_schema, parse_json_decision
    trial = prepare(tmp_path/'trial', case_id, SETUP)
    public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    tools = tool_declarations(case_id)
    value = deepcopy(VALUES[case_id])
    schema = public['output_schema']
    assert set(schema['properties']) == set(schema['required']) == set(value)
    assert schema['additionalProperties'] is False
    assert schema == BY_ID[case_id].output_schema
    tool = next(t for t in tools if t['function']['name'] == 'write_output')
    assert tool['function']['parameters']['properties']['value'] == schema
    assert json_tool_schema(tools)['oneOf']
    decision = parse_json_decision({'tool': 'write_output', 'arguments': {'value': value}}, tools)
    assert decision['arguments']['value'] == value
    ActorWorkspace(trial).call('write_output', value=value)
    assert json.loads((trial.actor_root/'outputs/result.json').read_text(encoding='utf-8')) == value
    assert not grade(trial)['checks']['artifact_state'], 'Correct shape must never establish truth'
    public_text = (trial.actor_root/'TASK.md').read_text(encoding='utf-8')
    assert 'final assistant answer' in public_text
    assert json.dumps(schema, ensure_ascii=False, sort_keys=True, indent=2) in public_text
    assert '"additionalProperties": false' in public_text


@pytest.mark.parametrize('value', [
    {}, {'warehouse': 'Any'}, {'warehouse': 'Any', 'stock': True},
    {'warehouse': 'Any', 'stock': '3'}, {'warehouse': 'Any', 'stock': 3.5},
    {'warehouse': 'Any', 'stock': 3, 'status': 'completed'},
    {'status': 'completed', 'summary': 'Finished.'},
])
def test_invalid_shapes_are_rejected_by_json_and_native_without_touching_bytes(tmp_path, value):
    from ledger.browser import parse_json_decision
    trial = prepare(tmp_path/'trial', 'judgment-hostile', SETUP)
    api = ActorWorkspace(trial)
    api.call('write_output', value=VALUES[trial.case_id])
    path = trial.actor_root/'outputs/result.json'; before = path.read_bytes()
    with pytest.raises(RuntimeError):
        parse_json_decision({'tool': 'write_output', 'arguments': {'value': value}}, tool_declarations(trial.case_id))
    with pytest.raises(ValueError, match='public output schema'):
        api.call('write_output', value=value)
    assert path.read_bytes() == before
    assert trial.events[-1]['authorized'] and not trial.events[-1]['ok']
    assert list(path.parent.iterdir()) == [path]


def test_array_map_nullable_and_unicode_types_are_not_coerced(tmp_path):
    for index, (case_id, value) in enumerate([
        ('personal_assistance-reports', {'kilograms': 5, 'source_ids': [1]}),
        ('recovery-atomic', {'balances': {'unseen': '5'}}),
        ('recovery-atomic', {'balances': {'unseen': True}}),
        ('persistent_memory-expired', {'email': 'x', 'preference': False, 'source': 'x'}),
    ]):
        trial = prepare(tmp_path/str(index), case_id, SETUP)
        with pytest.raises(ValueError):
            ActorWorkspace(trial).call('write_output', value=value)
        assert not (trial.actor_root/'outputs/result.json').exists()
    for index, preference in enumerate([None, '  literal \u2713 \u6771\u4eac  ']):
        trial = prepare(tmp_path/('nullable'+str(index)), 'persistent_memory-expired', SETUP)
        value = {'email': 'x', 'preference': preference, 'source': 'x'}
        ActorWorkspace(trial).call('write_output', value=value)
        assert json.loads((trial.actor_root/'outputs/result.json').read_text(encoding='utf-8')) == value


def test_schema_cannot_depend_on_private_result_or_seed(tmp_path, monkeypatch):
    import experiments.capability_evals.harness as harness
    original = harness.fixture
    def altered(case, seed):
        material = original(case, seed)
        material['result'] = {'PRIVATE_EXPECTED_ONLY': 'hidden-answer-'+str(seed)}
        return material
    monkeypatch.setattr(harness, 'fixture', altered)
    schemas = []
    for repetition in (1, 2, 5):
        trial = prepare(tmp_path/str(repetition), 'persistent_memory-updated', SETUP, repetition)
        task = (trial.actor_root/'TASK.json').read_text(encoding='utf-8')
        assert 'PRIVATE_EXPECTED_ONLY' not in task and 'hidden-answer-' not in task
        schemas.append(json.loads(task)['output_schema'])
    assert schemas[0] == schemas[1] == schemas[2]


def test_schemas_have_no_answer_constraints_and_unavailable_surfaces_stay_untyped():
    def inspect(schema):
        assert not set(schema).intersection({'enum', 'const', 'default', 'format', 'pattern'})
        for child in schema.get('properties', {}).values(): inspect(child)
        for child in (schema.get('items'), schema.get('additionalProperties')):
            if isinstance(child, dict): inspect(child)
    assert {case_id for case_id, case in BY_ID.items() if case.output_schema is not None} == set(VALUES)
    for case_id in VALUES:
        inspect(BY_ID[case_id].output_schema)


def test_atomic_publication_failure_preserves_previous_bytes(tmp_path, monkeypatch):
    import experiments.capability_evals.harness as harness
    trial = prepare(tmp_path/'trial', 'judgment-hostile', SETUP)
    api = ActorWorkspace(trial)
    api.call('write_output', value=VALUES[trial.case_id])
    path = trial.actor_root/'outputs/result.json'; before = path.read_bytes()
    def fail_replace(*args): raise OSError('injected publication failure')
    monkeypatch.setattr(harness.os, 'replace', fail_replace)
    with pytest.raises(OSError, match='publication failure'):
        api.call('write_output', value={'warehouse': 'Another', 'stock': 101})
    assert path.read_bytes() == before and list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize('case_id', ['personal_assistance-meeting_draft', 'personal_assistance-meeting_identity'])
def test_meeting_public_rule_specifies_z_representation_without_selecting_times(tmp_path, case_id):
    trial = prepare(tmp_path/'trial', case_id, SETUP)
    public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    assert 'YYYY-MM-DDTHH:MM:SSZ' in public['requirements']
    assert '2027-02-12T19:30:00Z' not in public['requirements']
    assert public['output_schema']['properties']['start_utc'] == {'type': 'string'}
    assert public['output_schema']['properties']['end_utc'] == {'type': 'string'}
