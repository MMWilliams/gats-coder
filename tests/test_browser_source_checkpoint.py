"""Explicit input preservation without model fact extraction, from failed SMALL10."""
from contextlib import closing
import hashlib
import json
import sqlite3

import pytest

from ledger.browser_work import WorkNotebook, WORK_TOOLS, record_digest


ORIGIN = 'https://example.test'
UI = ('### Page\n- Page URL: https://example.test/directory\n### Snapshot\n'
      '- cell [ref=e1]: alpha@example.test\n- cell [ref=e2]: beta@example.test\n')


def chosen_source(work, text=UI):
    return work.observe(text, 'browser_snapshot', ORIGIN)


def checkpoint(work, source_ids, **extra):
    return work.call('work_checkpoint', {'summary': 'Preserve my selected input.',
        'next_step': 'Read the exact saved source before continuing.',
        'source_ids': source_ids, **extra})


def table_counts(path):
    if not path.exists():
        return None
    with closing(sqlite3.connect(path)) as db:
        return {table: db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
                for table in ('work_scopes', 'work_sources', 'work_records',
                              'work_revisions', 'work_checkpoints')}


def test_source_only_checkpoint_preserves_selected_input_without_relaxing_literal_fields(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'source-task') as work:
        selected = chosen_source(work)
        unselected = chosen_source(work, UI+'- text: do not retain this observation\n')
        assert not path.exists()
        with pytest.raises(ValueError, match='exact'):
            work.store([{'key': 'joined', 'note': 'Model tried joining cells.', 'status': 'pending',
                'fields': [{'name': 'emails', 'value': 'alpha@example.test,beta@example.test',
                            'source_id': selected}], 'evidence': []}])
        assert not path.exists()
        receipt = checkpoint(work, [selected])
        assert receipt['source_ids'] == [selected] and 'record_keys' not in receipt
        assert len(receipt['retained_sources']) == 1
        pin = receipt['retained_sources'][0]
        assert {key: pin[key] for key in ('source_id','view','view_version','sha256','source_chars')} == {
            'source_id': selected, 'view': 'raw', 'view_version': 'raw-v1',
            'sha256': hashlib.sha256(UI.encode()).hexdigest(), 'source_chars': len(UI)}
        assert work.validate_checkpoint(receipt)
        assert work.read()['records'] == []
        assert work.checkpoint_references()['checkpoint_ids'] == [receipt['checkpoint_id']]
    with WorkNotebook(path, 'source-task') as reopened:
        page = reopened.call('work_source', {'source_id': selected,
                                             'checkpoint_id': receipt['checkpoint_id']})
        assert page['text'] == UI and page['checkpoint_id'] == receipt['checkpoint_id']
        assert page['checkpoint_source'] == pin
        assert page['view'] == 'raw' and page['view_sha256'] == pin['sha256']
        assert page['offset'] == 0 and page['next_offset'] == len(UI) and not page['has_more']
        assert reopened.read_checkpoint(receipt['checkpoint_id']) == receipt
        with pytest.raises(ValueError):
            reopened.source(unselected)
    assert table_counts(path) == {'work_scopes':1,'work_sources':1,'work_records':0,
                                  'work_revisions':0,'work_checkpoints':1}


@pytest.mark.parametrize('selection', [None, 'ui-invented', [True], [''], ['unknown'], ['x']*21])
def test_invalid_source_selection_never_initializes_archive(tmp_path, selection):
    path = tmp_path/'absent'/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        with pytest.raises(ValueError):
            checkpoint(work, selection)
    assert not path.parent.exists()


def test_duplicate_or_partly_invalid_source_selection_is_atomic(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        selected = chosen_source(work)
        existing = work.checkpoint('Existing planning receipt.', 'Observe.')
        before = table_counts(path)
        for ids in ([selected, selected], [selected, 'unknown']):
            with pytest.raises(ValueError):
                checkpoint(work, ids)
            assert table_counts(path) == before
            assert work.validate_checkpoint(existing)


def test_foreign_and_origin_restricted_sources_cannot_be_selected(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'first') as first:
        selected = chosen_source(first)
        checkpoint(first, [selected])
        before = table_counts(path)
        with WorkNotebook(path, 'second', allowed_origins=[ORIGIN]) as second:
            with pytest.raises(ValueError, match='scope'):
                checkpoint(second, [selected])
        assert table_counts(path) == before
    with WorkNotebook(tmp_path/'restricted.sqlite3', 'restricted', allowed_origins=[ORIGIN]) as work:
        selected = chosen_source(work)
        work._observations[selected]['origin'] = 'https://other.test'
        with pytest.raises(ValueError, match='origin'):
            checkpoint(work, [selected])
        assert not work.path.exists()


def test_private_source_or_selection_fails_before_persistence(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        selected = chosen_source(work)
        work.redact = lambda text: text.replace('alpha@example.test', '[private]')
        with pytest.raises(ValueError, match='private'):
            checkpoint(work, [selected])
        assert not path.exists()
        with pytest.raises(ValueError, match='private'):
            checkpoint(work, ['alpha@example.test'])
        assert not path.exists()


@pytest.mark.parametrize('damage', ['raw', 'canonical', 'source_id', 'sha256'])
def test_corrupt_registered_source_fails_atomically(tmp_path, damage):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        selected = chosen_source(work)
        source = work._observations[selected]
        if damage == 'raw':
            source['text'] += 'invented'
        elif damage == 'canonical':
            source['canonical']['text'] += 'invented'
        elif damage == 'source_id':
            source['source_id'] = 'different'
        else:
            source.pop('sha256')
        with pytest.raises(ValueError):
            checkpoint(work, [selected])
        assert not work.path.exists()


def alter_source(path, source_id, change):
    with closing(sqlite3.connect(path)) as db, db:
        source = json.loads(db.execute('SELECT payload FROM work_sources WHERE source_id=?', (source_id,)).fetchone()[0])
        change(source)
        db.execute('UPDATE work_sources SET payload=? WHERE source_id=?', (json.dumps(source), source_id))


@pytest.mark.parametrize('field,value', [('origin','https://changed.test'),
    ('tool_name','browser_click'), ('observed_at','changed-time'), ('text','changed raw text')])
def test_archive_tampering_cannot_hide_behind_cached_source_or_valid_receipt(tmp_path, field, value):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        selected = chosen_source(work)
        receipt = checkpoint(work, [selected])
        old_source = dict(work._observations[selected])
        alter_source(path, selected, lambda source: source.update({field:value}))
        assert work._observations[selected] == old_source
        assert not work.validate_checkpoint(receipt)
        with pytest.raises(ValueError, match='integrity'):
            work.source(selected, checkpoint_id=receipt['checkpoint_id'])
        before = table_counts(path)
        with pytest.raises(ValueError, match='integrity'):
            checkpoint(work, [selected])
        assert table_counts(path) == before


def test_rewritten_raw_hash_and_canonical_still_cannot_match_original_pin(tmp_path):
    from ledger.browser_work import _canonical_view
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        selected = chosen_source(work)
        receipt = checkpoint(work, [selected])
        def rewrite(source):
            source['text'] = source['text'].replace('alpha', 'other')
            source['sha256'] = hashlib.sha256(source['text'].encode()).hexdigest()
            source['canonical'] = _canonical_view(source['text'])
        alter_source(path, selected, rewrite)
        with pytest.raises(ValueError, match='integrity'):
            work.source(selected, checkpoint_id=receipt['checkpoint_id'])
        assert not work.validate_checkpoint(receipt)


def test_paged_pinned_raw_view_reports_exact_actual_coverage_and_hashes(tmp_path):
    text = UI + '- text: ' + ('Ω "quoted" \\ end\n'*350)
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        selected = chosen_source(work, text)
        receipt = checkpoint(work, [selected])
        pin = receipt['retained_sources'][0]
        parts, offset = [], 0
        while True:
            page = work.call('work_source', {'source_id':selected, 'checkpoint_id':receipt['checkpoint_id'],
                                             'offset':offset, 'limit':1200})
            assert page['checkpoint_source'] == pin
            assert page['source_chars'] == len(text) and page['offset'] == offset
            assert page['next_offset'] == offset+len(page['text'])
            assert page['text'] == text[offset:page['next_offset']]
            assert page['page_sha256'] == hashlib.sha256(page['text'].encode()).hexdigest()
            assert page['view_sha256'] == page['sha256'] == pin['sha256']
            assert len(json.dumps(page, ensure_ascii=True)) <= 16000
            parts.append(page['text']); offset = page['next_offset']
            if not page['has_more']:
                break
        assert len(parts) > 1 and ''.join(parts) == text
        last = work.source(selected, offset=len(text), checkpoint_id=receipt['checkpoint_id'])
        assert last['text'] == '' and last['offset'] == last['next_offset'] == len(text)
        with pytest.raises(ValueError, match='offset'):
            work.source(selected, offset=len(text)+1, checkpoint_id=receipt['checkpoint_id'])


def test_unrelated_source_or_view_cannot_satisfy_explicit_pin(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        selected = chosen_source(work)
        unrelated = chosen_source(work, UI+'- text: separate observation\n')
        receipt = checkpoint(work, [selected])
        with pytest.raises(ValueError, match='selected'):
            work.source(unrelated, checkpoint_id=receipt['checkpoint_id'])
        with pytest.raises(ValueError, match='raw'):
            work.source(selected, view='canonical', checkpoint_id=receipt['checkpoint_id'])
        assert work.source(selected, view='canonical')['view'] == 'canonical'
        assert 'checkpoint_source' not in work.source(selected)


def test_unknown_checkpoint_read_does_not_initialize_archive(tmp_path):
    path = tmp_path/'absent'/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        with pytest.raises(ValueError):
            work.call('work_source', {'source_id':'unknown', 'checkpoint_id':'unknown'})
    assert not path.parent.exists()


def test_order_and_omission_are_exact_for_sources_records_and_legacy_receipts(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        first = chosen_source(work)
        second = chosen_source(work, UI+'- text: second\n')
        work.store([{'key':'record','note':'selected fact','status':'pending',
                     'fields':[{'name':'email','value':'alpha@example.test','source_id':first}], 'evidence':[]}])
        legacy = work.checkpoint('Legacy.', 'Continue.')
        assert not {'record_keys','retained_records','source_ids','retained_sources'} & legacy.keys()
        record_only = work.checkpoint('Record.', 'Read.', ['record'])
        assert 'source_ids' not in record_only and 'retained_sources' not in record_only
        empty = checkpoint(work, [])
        assert empty['source_ids'] == [] and empty['retained_sources'] == [] and 'record_keys' not in empty
        mixed = checkpoint(work, [second,first], record_keys=['record'])
        assert mixed['source_ids'] == [second,first]
        assert [pin['source_id'] for pin in mixed['retained_sources']] == [second,first]
        assert mixed['record_keys'] == ['record'] and mixed['retained_records'][0]['key'] == 'record'
        assert work.validate_checkpoint(mixed)
        assert work.read(checkpoint_id=mixed['checkpoint_id'])['records'][0]['key'] == 'record'


def test_legacy_canonical_derivation_is_pinned_without_read_side_archive_update(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        selected = chosen_source(work)
        work.store([{'key':'record','note':'legacy source','status':'pending',
            'fields':[{'name':'email','value':'alpha@example.test','source_id':selected}], 'evidence':[]}])
    alter_source(path, selected, lambda source: source.pop('canonical'))
    with closing(sqlite3.connect(path)) as db:
        archived_before = db.execute('SELECT payload FROM work_sources').fetchone()[0]
    with WorkNotebook(path, 'task') as work:
        receipt = checkpoint(work, [selected])
        page = work.source(selected, checkpoint_id=receipt['checkpoint_id'])
        assert page['text'] == UI and page['canonical_view']['version'] == 'native-v1'
        assert work.validate_checkpoint(receipt)
        with work._db() as db:
            normalized = work._source(selected, db, persisted=True)
        assert receipt['retained_sources'][0]['source_record_sha256'] == record_digest(normalized)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute('SELECT payload FROM work_sources').fetchone()[0] == archived_before


@pytest.mark.parametrize('bad', [True,0,-1,1999,120000.0,'120000'])
def test_host_budget_rejects_invalid_input_without_archive(tmp_path, bad):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        with pytest.raises(ValueError):
            work.set_checkpoint_budget(bad)
        assert not work.path.exists()


def test_source_and_escaped_unicode_caps_reject_without_truncating_or_selecting(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        selected = [chosen_source(work, 'A'*19000) for _ in range(3)]
        with pytest.raises(ValueError, match='48000'):
            checkpoint(work, selected)
        assert not work.path.exists()
        unicode_source = chosen_source(work, 'Ω'*9000)
        with pytest.raises(ValueError, match='48000'):
            checkpoint(work, [unicode_source])
        assert not work.path.exists()
        receipt = checkpoint(work, selected[:2])
        assert receipt['source_ids'] == selected[:2]
        assert table_counts(work.path)['work_sources'] == 2


def test_host_budget_limits_combined_records_and_sources_and_cannot_be_model_overridden(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        first = chosen_source(work)
        second = chosen_source(work, 'B'*5000)
        work.store([{'key':'record','note':'n'*3500,'status':'pending',
            'fields':[{'name':'email','value':'alpha@example.test','source_id':first}], 'evidence':[]}])
        # Raw source5000 + record note3500 already exceed half16000 before
        # metadata, while either component alone remains below that cap.
        work.set_checkpoint_budget(16000)
        before = table_counts(work.path)
        with pytest.raises(ValueError, match='host context'):
            checkpoint(work, [second], record_keys=['record'])
        assert table_counts(work.path) == before
        with pytest.raises(ValueError):
            checkpoint(work, [second], context_chars=120000)
        work.set_checkpoint_budget(120000)
        receipt = checkpoint(work, [second], record_keys=['record'])
        work.set_checkpoint_budget(2000)
        # A later smaller host context does not corrupt an already saved view.
        assert work.source(second, checkpoint_id=receipt['checkpoint_id'])['text'] == 'B'*5000


def test_oversized_receipt_rejects_sources_and_checkpoint_atomically(tmp_path):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        selected = [chosen_source(work, 'small source '+str(i)) for i in range(20)]
        with pytest.raises(ValueError, match='receipt'):
            work.checkpoint('s'*10000, 'n'*2000, source_ids=selected)
        assert not work.path.exists()


@pytest.mark.parametrize('field,value', [('view','canonical'),('view_version','invented'),
    ('source_chars',True),('sha256','0'*64),('source_record_sha256','0'*64)])
def test_saved_pin_mutation_rejects_without_returning_source(tmp_path, field, value):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        selected = chosen_source(work)
        receipt = checkpoint(work, [selected])
        with closing(sqlite3.connect(work.path)) as db, db:
            changed = json.loads(db.execute('SELECT payload FROM work_checkpoints').fetchone()[0])
            changed['retained_sources'][0][field] = value
            db.execute('UPDATE work_checkpoints SET payload=?', (json.dumps(changed),))
        assert not work.validate_checkpoint(receipt)
        with pytest.raises(ValueError, match='integrity'):
            work.source(selected, checkpoint_id=receipt['checkpoint_id'])


def test_source_checkpoint_public_schemas_allow_only_declared_arguments():
    from ledger.browser import json_tool_schema, parse_json_decision
    json_tool_schema(WORK_TOOLS)
    decision = {'tool':'work_checkpoint', 'arguments':{
        'summary':'Preserve.', 'next_step':'Read.', 'source_ids':['ui-selected']}}
    assert parse_json_decision(decision, WORK_TOOLS) == decision
    read = {'tool':'work_source', 'arguments':{'source_id':'ui-selected','checkpoint_id':'checkpoint-selected'}}
    assert parse_json_decision(read, WORK_TOOLS) == read
    decision['arguments']['context_chars'] = 120000
    with pytest.raises(RuntimeError):
        parse_json_decision(decision, WORK_TOOLS)


def test_missing_persisted_source_and_foreign_checkpoint_do_not_use_cache(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'first') as work:
        selected = chosen_source(work)
        receipt = checkpoint(work, [selected])
        with WorkNotebook(path, 'second') as other:
            with pytest.raises(ValueError, match='scope'):
                other.source(selected, checkpoint_id=receipt['checkpoint_id'])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('DELETE FROM work_sources WHERE source_id=?', (selected,))
        assert selected in work._observations
        assert not work.validate_checkpoint(receipt)
        with pytest.raises(ValueError, match='unavailable'):
            work.source(selected, checkpoint_id=receipt['checkpoint_id'])


@pytest.mark.parametrize('mixed', [False, True])
@pytest.mark.parametrize('citation_kind', ['field', 'evidence'])
def test_selected_record_provenance_uses_archive_even_when_other_source_is_pinned(tmp_path, mixed, citation_kind):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source_a = chosen_source(work, 'Explicitly retained source A.')
        source_b = chosen_source(work, 'Record source beta@example.test.')
        work.store([{'key':'selected-record', 'note':'Chosen claim.', 'status':'pending',
            'fields':[{'name':'email','value':'beta@example.test','source_id':source_b}]
                     if citation_kind == 'field' else [],
            'evidence':[{'source_id':source_b,'quote':'beta@example.test'}]
                       if citation_kind == 'evidence' else []}])
        receipt = work.checkpoint('Retain.', 'Read.', record_keys=['selected-record'],
                                  **({'source_ids':[source_a]} if mixed else {}))
        assert work.validate_checkpoint(receipt)
        assert len(work.read(checkpoint_id=receipt['checkpoint_id'])['records']) == 1
        alter_source(path, source_b, lambda source: source.update(text=source['text']+' archive corruption'))
        assert work._observations[source_b]['text'] == 'Record source beta@example.test.'
        assert not work.validate_checkpoint(receipt)
        with pytest.raises(ValueError, match='integrity'):
            work.read(checkpoint_id=receipt['checkpoint_id'])
        with pytest.raises(ValueError, match='integrity'):
            work.read(key='selected-record')
        before = table_counts(path)
        with pytest.raises(ValueError, match='integrity'):
            work.checkpoint('Retain again.', 'Read.', record_keys=['selected-record'])
        assert table_counts(path) == before


@pytest.mark.parametrize('kind,damage', [('field','text'),('field','tool_name'),
    ('evidence','text'),('evidence','tool_name'),('inherited','text')])
def test_store_cannot_publish_against_corrupt_archive_hidden_by_live_cache(tmp_path, kind, damage):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = chosen_source(work, 'Saved source beta@example.test.')
        fields = [{'name':'email','value':'beta@example.test','source_id':source}]
        evidence = [{'source_id':source,'quote':'beta@example.test'}]
        work.store([{'key':'existing','note':'First valid claim.','status':'pending',
                     'fields':[] if kind == 'evidence' else fields,
                     'evidence':evidence if kind == 'evidence' else []}])
        alter_source(path, source, lambda row: row.update({damage:
            row['text']+' corruption' if damage == 'text' else 'browser_click'}))
        with closing(sqlite3.connect(path)) as db:
            corrupt_bytes = db.execute('SELECT payload FROM work_sources').fetchone()[0]
            old_record = db.execute('SELECT payload FROM work_records').fetchone()[0]
        before = table_counts(path)
        candidate = {'key':'existing' if kind == 'inherited' else 'new',
                     'note':'A new unverified note.','status':'pending',
                     'fields':fields if kind == 'field' else [],
                     'evidence':evidence if kind == 'evidence' else []}
        with pytest.raises(ValueError, match='integrity'):
            work.store([candidate])
        assert table_counts(path) == before
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT payload FROM work_sources').fetchone()[0] == corrupt_bytes
            assert db.execute('SELECT payload FROM work_records').fetchone()[0] == old_record
