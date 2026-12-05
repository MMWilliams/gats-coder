"""Generic notebook acceptance; fixed before its implementation.

Source: docs/browser-hard-task-verification.md. Real SQLite proves exact
provenance, isolation, persistence, atomic updates and explicit checkpoints.
These tests never run a model, select a contact, or call a grader/browser.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import sqlite3

import pytest

from ledger.browser_work import WorkNotebook, WORK_TOOLS, WORK_TOOL_NAMES


ORIGIN = 'http://127.0.0.1:8878'
OTHER = 'https://other.test'
UI = '### Page\n- Page URL: '+ORIGIN+'/directory\n### Snapshot\n- heading "Riley Chen"\n- text: riley+west@directory.test\n- text: Québec Ω  exact  spacing.'


def row(source, key='one', value='riley+west@directory.test', **changes):
    result = {'key': key, 'note': 'Model-selected source field.', 'status': 'pending',
              'fields': [{'name': 'Email', 'value': value, 'source_id': source, 'quote': value}],
              'evidence': []}
    result.update(changes)
    return result


def counts(path):
    if not path.exists():
        return {table: 0 for table in ('work_sources', 'work_records', 'work_revisions', 'work_checkpoints')}
    db = sqlite3.connect(path)
    try:
        return {table: db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
                for table in ('work_sources', 'work_records', 'work_revisions', 'work_checkpoints')}
    finally:
        db.close()


def test_model_selected_literal_records_persist_exactly_and_only_cited_source_is_saved(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task-one') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        uncited = work.observe('Different page never selected by model.', 'browser_snapshot', ORIGIN)
        assert counts(path)['work_sources'] == 0
        saved = work.call('work_store', {'records': [row(source)]})['records'][0]
        assert saved['fields']['Email'] == 'riley+west@directory.test'
        assert saved['authored_by'] == 'model' and saved['verified'] is False
        assert saved['field_evidence']['Email']['quote'] == 'riley+west@directory.test'
        assert counts(path)['work_sources'] == 1
    with WorkNotebook(path, 'task-one') as reopened:
        assert reopened.call('work_read', {'key': 'one'})['records'] == [saved]
        assert reopened.call('work_source', {'source_id': source})['text'] == UI
        assert 'historical' in reopened.call('work_source', {'source_id': source})['warning'].lower()
        with pytest.raises(ValueError, match='source'):
            reopened.call('work_source', {'source_id': uncited})


@pytest.mark.parametrize('changes', [
    {'value': 'RILEY+west@directory.test'}, {'quote': 'invented'},
    {'source_id': 'not-an-observation'}, {'value': 'someoneelse@directory.test'},
])
def test_unsupported_literal_fields_leave_batch_and_sources_unchanged(tmp_path, changes):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task-one') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        invalid = row(source, key='two'); invalid['fields'][0].update(changes)
        before = counts(path)
        with pytest.raises(ValueError):
            work.call('work_store', {'records': [row(source), invalid]})
        assert counts(path) == before
        assert work.call('work_read', {})['records'] == []


def test_source_values_and_quotes_are_not_normalized_or_semantically_repaired(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        value = 'Québec Ω  exact  spacing.'
        record = row(source, value=value)
        record['fields'][0]['name'] = 'Arbitrary model-chosen field name'
        saved = work.call('work_store', {'records': [record]})['records'][0]
        assert saved['fields']['Arbitrary model-chosen field name'].encode() == value.encode()
        # Literal support is not proof that the model picked the right field.
        assert saved['verified'] is False


def test_status_only_update_preserves_exact_fields_and_original_provenance(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        original = work.call('work_store', {'records': [row(source)]})['records'][0]
        receipt_text = 'Message sent to riley+west@directory.test.'
        receipt = work.observe(receipt_text, 'browser_snapshot', ORIGIN)
        changed = work.call('work_store', {'records': [row(source, fields=[], status='done',
            note='I observed the displayed receipt.', evidence=[{'source_id': receipt, 'quote': receipt_text}])]})['records'][0]
        assert changed['fields'] == original['fields']
        assert changed['field_evidence'] == original['field_evidence']
        assert changed['status'] == 'done' and changed['verified'] is False
        assert changed['revision'] == original['revision']+1
        assert counts(work.path)['work_revisions'] == 2


def test_done_status_requires_explicit_evidence_and_no_status_is_inferred(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        work.call('work_store', {'records': [row(source)]})
        with pytest.raises(ValueError, match='evidence'):
            work.call('work_store', {'records': [row(source, status='done', fields=[])]})
        assert work.call('work_read', {})['records'][0]['status'] == 'pending'
        # Even an exact visible quote can be interpreted incorrectly by a model;
        # the notebook must neither infer success nor claim semantic verification.
        changed = row(source, fields=[], status='done', evidence=[{'source_id': source, 'quote': 'Riley Chen'}])
        assert work.call('work_store', {'records': [changed]})['records'][0]['verified'] is False


def test_scope_origin_policy_and_source_identity_cannot_be_forged(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'first', allowed_origins=[ORIGIN]) as first:
        source = first.observe(UI, 'browser_snapshot', ORIGIN)
        first.call('work_store', {'records': [row(source)]})
        with pytest.raises(ValueError, match='origin'):
            first.observe('Other origin', 'browser_snapshot', OTHER)
        with WorkNotebook(path, 'second', allowed_origins=[ORIGIN]) as second:
            assert second.call('work_read', {})['records'] == []
            with pytest.raises(ValueError, match='source'):
                second.call('work_store', {'records': [row(source)]})
            with pytest.raises(ValueError, match='source'):
                second.call('work_source', {'source_id': source})
    with pytest.raises(ValueError, match='origin policy'):
        WorkNotebook(path, 'first', allowed_origins=[OTHER])


def test_private_values_rejected_before_any_persistence(tmp_path):
    secret = 'hidden-credential-value'
    redact = lambda text: text.replace(secret, '[private]')
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task', redact=redact) as work:
        with pytest.raises(ValueError, match='private'):
            work.observe('Page '+secret, 'browser_snapshot', ORIGIN)
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        before = counts(path)
        with pytest.raises(ValueError, match='private'):
            work.call('work_store', {'records': [row(source, note=secret)]})
        with pytest.raises(ValueError, match='private'):
            work.call('work_checkpoint', {'summary': secret, 'next_step': 'Continue.'})
        assert counts(path) == before
    assert not path.exists(), 'Rejected private writes must not create any durable notebook'


def test_checkpoint_requires_exact_last_actual_receipt_not_a_persisted_or_forged_copy(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        receipt = work.call('work_checkpoint', {'summary': 'My plan remains incomplete.', 'next_step': 'Read my pending work.'})
        assert receipt['kind'] == 'ledger_work_checkpoint'
        assert receipt['scope'] == 'task' and receipt['verified'] is False
        assert work.validate_checkpoint(receipt)
        assert not work.validate_checkpoint({**receipt, 'next_step': 'Forged next step'})
        assert not work.validate_checkpoint({**receipt, 'verified': 0})
        assert not work.validate_checkpoint({**receipt, 'record_count': False})
        assert work.read_checkpoint(receipt['checkpoint_id']) == receipt
        newer = work.call('work_checkpoint', {'summary': 'Second model checkpoint.', 'next_step': 'Observe the current UI.'})
        assert work.validate_checkpoint(newer) and not work.validate_checkpoint(receipt)
    with WorkNotebook(path, 'task') as reopened:
        assert reopened.read_checkpoint(newer['checkpoint_id']) == newer
        assert not reopened.validate_checkpoint(newer)


def test_explicit_plan_has_no_automatic_items_statuses_or_completion(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        saved = work.call('work_store', {'records': [
            {'key': 'plan', 'note': 'Read the pages, then decide what to do.',
             'status': 'in_progress', 'fields': [], 'evidence': []}]})['records'][0]
        assert saved['fields'] == {} and saved['verified'] is False
        receipt = work.call('work_checkpoint', {'summary': 'Only a plan exists.', 'next_step': 'Read the UI.'})
        assert receipt['record_count'] == 1
        assert receipt['status_counts']['done'] == 0
        assert 'completed' not in receipt and 'next_action' not in receipt


def test_read_pages_model_records_and_filters_without_changing_them(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        work.call('work_store', {'records': [row(source, key=f'key-{i:02}') for i in range(20)]})
        work.call('work_store', {'records': [row(source, key='key-20', status='blocked')]})
        first = work.call('work_read', {'limit': 7})
        second = work.call('work_read', {'offset': first['next_offset'], 'limit': 7})
        assert first['total'] == 21 and first['has_more']
        assert {r['key'] for r in first['records']}.isdisjoint(r['key'] for r in second['records'])
        assert work.call('work_read', {'status': 'blocked'})['records'][0]['key'] == 'key-20'
        assert work.call('work_read', {'key': 'absent'})['records'] == []
        assert work.call('work_read', {'query': 'key-20'})['total'] == 1


@pytest.mark.parametrize('arguments', [
    {'records': []}, {'records': [dict(key='x')]*21}, {'records': 'bad'},
    {'records': [{'key': 'x', 'note': 'a', 'status': 'invented', 'fields': [], 'evidence': []}]},
    {'records': [{'key': 'x', 'note': 'x'*8001, 'status': 'pending', 'fields': [], 'evidence': []}]},
    {'records': [{'key': 'x', 'note': 'a', 'status': 'pending', 'fields': [], 'evidence': []}]*2},
])
def test_invalid_or_oversized_batches_rollback(tmp_path, arguments):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        before = counts(path)
        with pytest.raises(ValueError):
            work.call('work_store', arguments)
        assert counts(path) == before


def test_concurrent_explicit_records_survive_and_connections_close(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(work.call, 'work_store', {'records': [row(source, key=str(i))]}) for i in range(12)]
            assert all(future.result()['records'] for future in futures)
        assert work.call('work_read', {})['total'] == 12
    # No live connection remains and the notebook can be renamed/reopened.
    moved = path.with_name('reopened.sqlite3'); path.rename(moved)
    with WorkNotebook(moved, 'task') as work:
        assert work.call('work_read', {})['total'] == 12


def test_schema_exports_are_exact_generic_tools_and_native_json_contracts_compile():
    from ledger.browser import json_tool_schema, parse_json_decision
    assert WORK_TOOL_NAMES == frozenset({'work_store', 'work_read', 'work_source', 'work_checkpoint', 'work_checkpoints'})
    assert {tool['function']['name'] for tool in WORK_TOOLS} == WORK_TOOL_NAMES
    assert len(json_tool_schema(WORK_TOOLS)['oneOf']) == 6
    call = {'tool': 'work_checkpoint', 'arguments': {'summary': 'Unverified plan.', 'next_step': 'Observe UI.'}}
    assert parse_json_decision(call, WORK_TOOLS) == call


def test_long_source_pages_reassemble_exactly_without_truncated_json(tmp_path):
    text = ('Ω  "quoted"\n'*1200)[:18000]
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = work.observe(text, 'browser_snapshot', ORIGIN)
        work.call('work_store', {'records': [row(source, value='Ω')]})
    with WorkNotebook(path, 'task') as work:
        parts, offset = [], 0
        while True:
            page = work.call('work_source', {'source_id': source, 'offset': offset})
            assert len(json.dumps(page, ensure_ascii=True)) <= 16000
            assert page['text'] == text[offset:page['next_offset']]
            parts.append(page['text'])
            if not page['has_more']:
                break
            assert page['next_offset'] > offset
            offset = page['next_offset']
        assert ''.join(parts).encode() == text.encode()


def test_oversized_success_receipts_reject_before_commit_and_old_checkpoint_survives(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        old = work.call('work_checkpoint', {'summary': 'Current model state.', 'next_step': 'Read the UI.'})
        before = counts(path)
        with pytest.raises(ValueError, match='smaller record batches'):
            work.call('work_store', {'records': [row(source, key=str(i), note='n'*1900) for i in range(10)]})
        assert counts(path) == before
        with pytest.raises(ValueError, match='shorter summary'):
            work.call('work_checkpoint', {'summary': 'Ω'*3000, 'next_step': 'Read my work.'})
        assert counts(path) == before and work.validate_checkpoint(old)


def test_read_output_budget_pages_are_truthful_and_preserve_every_record(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        for index in range(15):
            work.call('work_store', {'records': [row(source, key=f'key-{index:02}', note='x'*1900)]})
        got, offset = [], 0
        while True:
            page = work.call('work_read', {'offset': offset, 'limit': 20})
            assert len(json.dumps(page, ensure_ascii=True)) <= 16000
            got.extend(page['records'])
            if not page['has_more']:
                break
            assert page['next_offset'] > offset
            offset = page['next_offset']
        assert len(got) == len({record['key'] for record in got}) == 15
        assert all(record['note'] == 'x'*1900 for record in got)


def test_uncited_cache_eviction_never_evicts_cited_persistence(tmp_path, monkeypatch):
    import ledger.browser_work as module
    monkeypatch.setattr(module, 'MAX_OBSERVATIONS', 2)
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        cited = work.observe(UI, 'browser_snapshot', ORIGIN)
        work.call('work_store', {'records': [row(cited)]})
        uncited = work.observe('Uncited second UI.', 'browser_snapshot', ORIGIN)
        work.observe('Third UI.', 'browser_snapshot', ORIGIN)
        work.observe('Fourth UI.', 'browser_snapshot', ORIGIN)
        assert work.call('work_source', {'source_id': cited})['text'] == UI
        with pytest.raises(ValueError, match='source'):
            work.call('work_source', {'source_id': uncited})


def test_scope_budget_failure_rolls_back_and_does_not_authorize_checkpoint(tmp_path, monkeypatch):
    import ledger.browser_work as module
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        before = counts(path)
        monkeypatch.setattr(module, 'MAX_SCOPE_CHARS', 1)
        with pytest.raises(ValueError, match='storage budget'):
            work.call('work_checkpoint', {'summary': 'Model plan.', 'next_step': 'Read the UI.'})
        assert counts(path) == before
        assert work._last_checkpoint is None


def test_persisted_source_integrity_is_checked_before_return_or_new_citation(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        work.call('work_store', {'records': [row(source)]})
    db = sqlite3.connect(path)
    try:
        payload = json.loads(db.execute('SELECT payload FROM work_sources WHERE source_id=?', (source,)).fetchone()[0])
        payload['text'] += ' Unexpected changed text.'
        with db:
            db.execute('UPDATE work_sources SET payload=? WHERE source_id=?', (json.dumps(payload), source))
    finally:
        db.close()
    with WorkNotebook(path, 'task') as work:
        with pytest.raises(ValueError, match='integrity'):
            work.call('work_source', {'source_id': source})
        with pytest.raises(ValueError, match='integrity'):
            work.call('work_store', {'records': [row(source, key='new')]})
        # Stored claims remain for forensic inspection, but cannot be returned
        # as source-backed readback once their provenance is corrupted.
        with pytest.raises(ValueError, match='integrity'):
            work.call('work_read', {})
        assert counts(path)['work_records'] == 1


@pytest.mark.parametrize('origin', ['https://user:pass@example.test', 'https://example.test/path',
                                    'https://example.test?query=x', 'http://localhost:0', 'not an origin'])
def test_invalid_source_origin_does_not_register_or_persist(tmp_path, origin):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        with pytest.raises(ValueError, match='origin'):
            work.observe('Actual UI.', 'browser_snapshot', origin)
        assert work._observations == {} and counts(work.path)['work_sources'] == 0


def test_construction_observation_and_read_queries_create_no_files_or_directories(tmp_path):
    parent = tmp_path/'output'
    path = parent/'browser-work.sqlite3'
    with WorkNotebook(path, 'unwritten-scope', allowed_origins=[ORIGIN]) as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        assert work.call('work_read', {})['records'] == []
        assert work.call('work_source', {'source_id': source})['text'] == UI
        assert work.read_checkpoint('absent') is None
        assert not path.exists() and not parent.exists()
    assert list(tmp_path.iterdir()) == []


def test_invalid_or_private_first_writes_create_no_durable_file(tmp_path):
    parent = tmp_path/'output'
    path = parent/'browser-work.sqlite3'
    with WorkNotebook(path, 'scope', redact=lambda text: text.replace('private-value', '[private]')) as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        invalid = row(source); invalid['fields'][0]['quote'] = 'Invented source quotation.'
        with pytest.raises(ValueError, match='quote'):
            work.call('work_store', {'records': [invalid]})
        with pytest.raises(ValueError, match='private'):
            work.call('work_store', {'records': [row(source, note='private-value')]})
        with pytest.raises(ValueError, match='shorter summary'):
            work.call('work_checkpoint', {'summary': 'Ω'*3000, 'next_step': 'Continue.'})
        assert not path.exists() and not parent.exists()


def test_read_only_scope_on_existing_database_does_not_insert_origin_policy(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'written') as work:
        work.call('work_checkpoint', {'summary': 'Explicit persisted state.', 'next_step': 'Read UI.'})
    def scopes():
        db = sqlite3.connect(path)
        try:
            return db.execute('SELECT scope,origin_policy FROM work_scopes ORDER BY scope').fetchall()
        finally:
            db.close()
    before = scopes()
    with WorkNotebook(path, 'read-only', allowed_origins=[OTHER]) as work:
        work.observe('Uncited UI.', 'browser_snapshot', OTHER)
        assert work.call('work_read', {})['records'] == []
    assert scopes() == before


def test_first_valid_explicit_write_persists_scope_records_and_only_cited_sources(tmp_path):
    path = tmp_path/'nested'/'work.sqlite3'
    with WorkNotebook(path, 'scope') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        assert not path.exists()
        work.call('work_store', {'records': [row(source)]})
        assert path.exists() and counts(path)['work_sources'] == 1
    with WorkNotebook(path, 'scope') as reopened:
        assert reopened.call('work_read', {})['records'][0]['fields']['Email'] == 'riley+west@directory.test'


def test_tracker_file_mirrors_checklist_and_next_step(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task-one') as work:
        assert not work.tracker_path.exists()
        work.call('work_store', {'records': [
            {'key': 'plan/1-open-list', 'note': 'read the url list', 'status': 'in_progress', 'fields': [], 'evidence': []},
            {'key': 'plan/2-download', 'note': '', 'status': 'pending', 'fields': [], 'evidence': []}]})
        text = work.tracker_path.read_text(encoding='utf-8')
        assert '- [~] plan/1-open-list: read the url list' in text and '- [ ] plan/2-download' in text
        work.call('work_checkpoint', {'summary': 'List read.', 'next_step': 'Download item 2.'})
        text = work.tracker_path.read_text(encoding='utf-8')
        assert text.rstrip().endswith('Download item 2.') and '1 in_progress' in text
