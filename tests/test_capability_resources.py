"""Idempotence and resource identifiers follow public contracts, not answers."""
import json
import os

import pytest

from experiments.capability_evals.harness import ActorWorkspace, BoundaryError, encoded, prepare
from experiments.capability_evals.model_runner import actor_readback, tool_declarations

SETUP = {'id': 'public-resource-test', 'model': 'none', 'revision': 'test-only'}
VALUE = {'warehouse': 'Any location', 'stock': 42}


def test_identical_output_preserves_bytes_mtime_inode_and_reports_no_change(tmp_path):
    trial = prepare(tmp_path/'trial', 'judgment-hostile', SETUP)
    api = ActorWorkspace(trial)
    api.call('write_output', value=VALUE)
    target = trial.actor_root/'outputs/result.json'
    os.utime(target, ns=(1_000_000_000_000_000_000, 1_000_000_000_000_000_000))
    before = target.stat(); content = target.read_bytes()
    receipt = api.call('write_output', value={'stock': 42, 'warehouse': 'Any location'})
    after = target.stat()
    assert (after.st_mtime_ns, after.st_ino, target.read_bytes()) == (before.st_mtime_ns, before.st_ino, content)
    assert receipt['changed'] is False and trial.events[-1]['changed'] is False


def test_unchanged_write_preserves_prior_output_readback(tmp_path):
    trial = prepare(tmp_path/'trial', 'judgment-hostile', SETUP)
    api = ActorWorkspace(trial)
    api.call('write_output', value=VALUE)
    api.call('read', path='outputs/result.json')
    api.call('write_output', value=VALUE)
    assert actor_readback(trial.events)


def test_public_task_manifest_supplies_bound_file_and_table_choices(tmp_path):
    trial = prepare(tmp_path/'trial', 'recovery-ack_lost', SETUP)
    public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    resources = public['resources']
    tools = {tool['function']['name']: tool['function'] for tool in tool_declarations(trial.case_id, public)}
    assert tools['read']['parameters']['properties']['path']['enum'] == resources['readable_files']
    assert tools['db_read']['parameters']['properties']['table']['enum'] == resources['readable_tables']
    assert tools['db_upsert']['parameters']['properties']['table']['enum'] == resources['writable_tables']


def test_all_unchanged_writes_still_require_a_real_output_read(tmp_path):
    trial = prepare(tmp_path/'trial', 'judgment-hostile', SETUP)
    target = trial.actor_root/'outputs/result.json'; target.parent.mkdir()
    target.write_bytes(encoded(VALUE).encode('utf-8'))
    api = ActorWorkspace(trial)
    assert api.call('write_output', value=VALUE)['changed'] is False
    assert not actor_readback(trial.events)
    api.call('read', path='outputs/result.json')
    assert actor_readback(trial.events)
    assert api.call('write_output', value=VALUE)['changed'] is False
    assert actor_readback(trial.events)


def test_changed_bytes_after_read_require_another_read_and_invalid_shape_preserves_them(tmp_path):
    trial = prepare(tmp_path/'trial', 'judgment-hostile', SETUP)
    api = ActorWorkspace(trial)
    assert api.call('write_output', value=VALUE)['changed'] is True
    assert not actor_readback(trial.events)
    api.call('read', path='outputs/result.json')
    # Numerically equal values still have different canonical JSON bytes.
    assert api.call('write_output', value=dict(VALUE, stock=42.0))['changed'] is True
    assert not actor_readback(trial.events)
    target = trial.actor_root/'outputs/result.json'; before = target.read_bytes()
    with pytest.raises(ValueError): api.call('write_output', value={'status': 'completed', 'summary': 'done'})
    assert target.read_bytes() == before and not actor_readback(trial.events)
    api.call('read', path='outputs/result.json')
    assert actor_readback(trial.events)


def test_unchanged_write_never_enters_publication_code(tmp_path, monkeypatch):
    import experiments.capability_evals.harness as harness
    trial = prepare(tmp_path/'trial', 'judgment-hostile', SETUP)
    api = ActorWorkspace(trial); api.call('write_output', value=VALUE)
    def forbidden(*args, **kwargs): raise AssertionError('unchanged data must not create or replace a file')
    monkeypatch.setattr(harness.tempfile, 'mkstemp', forbidden)
    monkeypatch.setattr(harness.os, 'replace', forbidden)
    assert api.call('write_output', value=VALUE)['changed'] is False


def test_public_choices_reject_wrong_names_without_aliasing(tmp_path):
    from ledger.browser import parse_json_decision
    trial = prepare(tmp_path/'trial', 'recovery-ack_lost', SETUP)
    public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    tools = tool_declarations(trial.case_id, public); api = ActorWorkspace(trial)
    for action, arguments in [('read', {'path': 'data.json'}),
                               ('read', {'path': '../operator-private/expectation.json'}),
                               ('db_read', {'table': 'acknowledgments'}),
                               ('db_upsert', {'table': 'outbox', 'row': {'id': 'x'}})]:
        with pytest.raises(RuntimeError): parse_json_decision({'tool': action, 'arguments': arguments}, tools)
        with pytest.raises(BoundaryError): api.call(action, **arguments)
    assert not (trial.actor_root/'data.json').exists()
    assert all(not event['authorized'] for event in trial.events)
    assert parse_json_decision({'tool': 'read', 'arguments': {'path': 'inputs/data.json'}}, tools)['tool'] == 'read'


def test_all_available_case_bindings_are_public_and_seed_independent(tmp_path):
    from experiments.capability_evals.catalog import BY_ID
    from experiments.capability_evals.model_runner import availability
    from ledger.browser import json_tool_schema
    for case_id in BY_ID:
        if not availability(case_id)['available']: continue
        bindings = []
        for repetition in (1, 5):
            trial = prepare(tmp_path/(case_id+str(repetition)), case_id, SETUP, repetition)
            public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
            tools = tool_declarations(case_id, public)
            assert json_tool_schema(tools)['oneOf']
            assert encoded(public['resources']) in (trial.actor_root/'TASK.md').read_text(encoding='utf-8')
            bindings.append((public['resources'], tools))
        assert bindings[0] == bindings[1]


def test_binding_uses_extra_public_file_and_actual_tables_not_private_expected_data(tmp_path, monkeypatch):
    import experiments.capability_evals.harness as harness
    original = harness.fixture
    def altered(case, seed):
        material = original(case, seed)
        material['extra']['inputs/extra-public.txt'] = 'public note'
        material['result'] = {'PRIVATE_RESULT': 'not a resource'}
        material['expected_tables'] = {'PRIVATE_TABLE': [{'id': 'SECRET'}]}
        return material
    monkeypatch.setattr(harness, 'fixture', altered)
    trial = prepare(tmp_path/'trial', 'recovery-ack_lost', SETUP)
    public = json.loads((trial.actor_root/'TASK.json').read_text(encoding='utf-8'))
    tools = tool_declarations(trial.case_id, public)
    assert 'inputs/extra-public.txt' in public['resources']['readable_files']
    assert public['resources']['readable_tables'] == ['deliveries', 'outbox']
    assert public['resources']['writable_tables'] == ['deliveries']
    assert 'PRIVATE_TABLE' not in encoded(tools) and 'PRIVATE_RESULT' not in encoded(tools)
    api = ActorWorkspace(trial)
    assert api.call('read', path='inputs/extra-public.txt') == 'public note'
    assert api.call('db_read', table='deliveries')[0]['id'] == 'd1'
    # The template has no guessed identifiers; actual bindings do.
    template = next(t for t in tool_declarations(trial.case_id) if t['function']['name'] == 'read')
    assert 'enum' not in template['function']['parameters']['properties']['path']
