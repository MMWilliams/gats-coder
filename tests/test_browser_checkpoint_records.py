"""Model-chosen durable state and readback, reproduced from failed SMALL07."""
from contextlib import closing
from copy import deepcopy
import hashlib
import json
import sqlite3
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, function_tool, json_tool_schema
from ledger.browser_work import WORK_TOOLS, WorkNotebook


ORIGIN = 'https://example.test'
UI = ('### Page\n- Page URL: https://example.test/tasks\n### Snapshot\n'
      '- paragraph [ref=e1]: item-A\n- paragraph [ref=e2]: item-B\n')


def item(source, key='one', value='item-A', **changes):
    record = {'key': key, 'note': 'Model-written progress.', 'status': 'pending',
              'fields': [{'name': 'reference', 'value': value, 'source_id': source}],
              'evidence': []}
    record.update(changes)
    return record


def checkpoint(work, keys):
    return work.call('work_checkpoint', {
        'summary': 'Model selected its stored records.', 'next_step': 'Read them before acting.',
        'record_keys': keys})


def browser_stub(tmp_path):
    browser = Browser.__new__(Browser)
    browser.logins = None
    browser._credential_mode = False
    browser.data = SimpleNamespace(output=tmp_path)
    browser._work = None
    browser._work_scope = 'retained-state'
    browser._work_observations = 0
    browser._work_observation_chars = 0
    browser.tools = deepcopy(WORK_TOOLS) + [function_tool('browser_snapshot', 'Read UI.', {}, []),
        function_tool('browser_close', 'Close tabs.', {}, [])]
    browser._call = lambda *_args: {'text': UI}
    return browser


def test_checkpoint_manifest_is_explicit_ordered_scoped_and_durable(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        records = work.store([item(source), item(source, 'two', 'item-B')])['records']
        receipt = checkpoint(work, ['two', 'one'])
        assert receipt['record_keys'] == ['two', 'one']
        for pin, record in zip(receipt['retained_records'], reversed(records)):
            expected = hashlib.sha256(json.dumps(record, ensure_ascii=False, sort_keys=True,
                separators=(',', ':'), allow_nan=False).encode()).hexdigest()
            assert pin == {'key': record['key'], 'revision': record['revision'], 'sha256': expected}
        assert receipt['verified'] is False
        assert work.validate_checkpoint(receipt)
        assert work.read()['records'] == records
    with WorkNotebook(path, 'task') as reopened:
        assert reopened.read_checkpoint(receipt['checkpoint_id']) == receipt
        assert not reopened.validate_checkpoint(receipt)


@pytest.mark.parametrize('keys', [['missing'], ['one', 'one'], ['note'], 'one', [False]])
def test_invalid_retained_keys_reject_without_new_checkpoint_or_record_changes(tmp_path, keys):
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        work.store([item(source), item(source, 'note', fields=[])])
        before = work.read()
        with pytest.raises(ValueError):
            checkpoint(work, keys)
        assert work.read() == before
        with closing(sqlite3.connect(work.path)) as db:
            assert db.execute('SELECT COUNT(*) FROM work_checkpoints').fetchone()[0] == 0


def test_retained_source_support_is_revalidated_and_cannot_cross_scopes(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'first') as work:
        source = work.observe(UI, 'browser_snapshot', ORIGIN)
        work.store([item(source)])
        with WorkNotebook(path, 'second') as other:
            with pytest.raises(ValueError):
                checkpoint(other, ['one'])
        with closing(sqlite3.connect(path)) as db, db:
            record = json.loads(db.execute('SELECT payload FROM work_records WHERE scope=?', ('first',)).fetchone()[0])
            record['fields']['reference'] = 'invented'
            db.execute('UPDATE work_records SET payload=? WHERE scope=?', (json.dumps(record), 'first'))
        with pytest.raises(ValueError, match='exact|integrity'):
            checkpoint(work, ['one'])
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT COUNT(*) FROM work_checkpoints').fetchone()[0] == 0


def test_retained_record_bytes_are_bounded_before_checkpoint_write(tmp_path):
    literal = 'A'*800
    with WorkNotebook(tmp_path/'work.sqlite3', 'task') as work:
        source = work.observe(UI+'- text: '+literal, 'browser_snapshot', ORIGIN)
        for index in range(3):
            work.store([item(source, str(index), literal, note='n'*3500)])
        with pytest.raises(ValueError, match='small|size|budget|12000'):
            checkpoint(work, ['0', '1', '2'])
        assert checkpoint(work, ['0'])['record_keys'] == ['0']


@pytest.mark.parametrize('keys', [None, []])
def test_managed_ui_cannot_be_retired_by_a_voluntary_prose_only_checkpoint(tmp_path, keys):
    browser = browser_stub(tmp_path)
    try:
        browser.set_context_usage(0, 120000)
        browser.call('browser_snapshot', {})
        assert browser._work_observations == 1
        args = {'summary': 'A prose-only claim.', 'next_step': 'Act again.'}
        if keys is not None:
            args['record_keys'] = keys
        with pytest.raises(ValueError, match='record_keys'):
            browser.call('work_checkpoint', args)
        assert browser._work_observations == 1
        assert not browser.work.path.exists()
    finally:
        if browser._work is not None:
            browser._work.close()


def test_unmanaged_and_no_observation_planning_remain_compatible(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        browser.call('browser_snapshot', {})
        assert browser.call('work_checkpoint', {'summary': 'Planning.', 'next_step': 'Continue.'})['text']
        browser.context_checkpoint_committed()
        browser.set_context_usage(0, 120000)
        assert browser.call('work_checkpoint', {'summary': 'No UI since last commit.', 'next_step': 'Continue.'})['text']
        assert len(json_tool_schema(browser.tools)['oneOf']) == len(browser.tools)+1
    finally:
        browser.work.close()


def test_all_retained_records_require_post_checkpoint_explicit_readback(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        browser.set_context_usage(0, 120000)
        text = browser.call('browser_snapshot', {})['text']
        source = text.split('source_id: ', 1)[1].splitlines()[0]
        browser.call('work_store', {'records': [item(source), item(source, 'two', 'item-B'), item(source, 'unrelated')]})
        browser.call('work_read', {'key': 'one'})  # Earlier read must not count.
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary': 'I retained selected records.', 'next_step': 'Read them.',
            'record_keys': ['one', 'two']})['text'])
        browser.context_checkpoint_committed(receipt)
        assert {t['function']['name'] for t in browser.context_tools()} == {'work_read'}
        for name, args in [('browser_snapshot', {}), ('browser_close', {}),
                           ('work_store', {'records': [item(source)]}),
                           ('work_checkpoint', {'summary': 'Bypass.', 'next_step': 'Act.', 'record_keys': []})]:
            with pytest.raises(ValueError, match='read'):
                browser.call(name, args)
        with pytest.raises(ValueError):
            browser.call('work_read', {'limit': 0})
        browser.call('work_read', {'key': 'missing'})
        browser.call('work_read', {'key': 'unrelated'})
        with pytest.raises(ValueError, match='Readback.*work_read'):
            browser.call('work_source', {'source_id': source})
        browser.call('work_read', {'key': 'one'})
        with pytest.raises(ValueError, match='read'):
            browser.call('browser_snapshot', {})
        browser.call('work_read', {'key': 'two'})
        assert 'browser_snapshot' in {t['function']['name'] for t in browser.context_tools()}
        assert '### Snapshot' in browser.call('browser_snapshot', {})['text']
    finally:
        browser.work.close()


def test_private_manifest_keys_cannot_appear_in_validation_errors(tmp_path):
    secret = 'PRIVATE-CREDENTIAL'
    with WorkNotebook(tmp_path/'work.sqlite3', 'task',
                      redact=lambda text: text.replace(secret, '[private]')) as work:
        with pytest.raises(ValueError) as caught:
            checkpoint(work, [secret])
        assert secret not in str(caught.value)
        assert not work.path.exists()


def test_checkpoint_offers_cited_records_or_explicit_observed_sources(tmp_path):
    browser = browser_stub(tmp_path)
    names = lambda: {tool['function']['name'] for tool in browser.context_tools()}
    try:
        browser.set_context_usage(0, 120000)
        assert 'work_checkpoint' in names(), 'No-UI planning remains available'
        observed = browser.call('browser_snapshot', {})['text']
        source = observed.split('source_id: ', 1)[1].splitlines()[0]
        assert 'work_checkpoint' in names(), 'Actual observed input can now be retained explicitly'
        with pytest.raises(ValueError):
            browser.call('work_checkpoint', {'summary': 'Prose alone.', 'next_step': 'Act.'})
        browser.call('work_source', {'source_id': source})
        browser.call('work_store', {'records': [item(source, 'note', fields=[])]})
        browser.call('work_read', {'key': 'note'})
        assert 'work_checkpoint' in names()
        with pytest.raises(ValueError):
            browser.call('work_checkpoint', {'summary': 'Still prose alone.', 'next_step': 'Act.'})
        browser.call('work_store', {'records': [item(source)]})
        assert 'work_checkpoint' in names()
        with pytest.raises(ValueError):
            browser.call('work_checkpoint', {'summary': 'Choose a note.', 'next_step': 'Read.', 'record_keys': ['note']})
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary': 'Choose the cited record.', 'next_step': 'Read.', 'record_keys': ['one']})['text'])
        browser.context_checkpoint_committed()  # Legacy callback consumes the actual cached receipt.
        assert browser.work.validate_checkpoint(receipt)
        assert 'browser_snapshot' not in names()
        browser.call('work_read', {'key': 'one'})
        assert 'browser_snapshot' in names()
    finally:
        browser.work.close()


def test_peer_growth_keeps_an_explicit_bounded_historical_read_path(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        browser.set_context_usage(0, 120000)
        observed = browser.call('browser_snapshot', {})['text']
        source = observed.split('source_id: ', 1)[1].splitlines()[0]
        records = browser.work.store([item(source, str(i)) for i in range(3)])['records']
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary': 'Stored three short records.', 'next_step': 'Read them.',
            'record_keys': ['0', '1', '2']})['text'])
        browser.context_checkpoint_committed(receipt)
        with WorkNotebook(browser.work.path, browser.work.scope) as peer:
            for index in range(3):
                peer.store([item(source, str(index), note='Updated peer note. '+'n'*3900)])
        assert len(json.dumps(browser.work.read()['records'], ensure_ascii=True)) > 12000
        current = json.loads(browser.call('work_read', {'limit': 1})['text'])
        assert current['records'][0]['revision'] == 2
        assert current['checkpoint_readback']['checkpoint_id'] == receipt['checkpoint_id']
        with pytest.raises(ValueError, match='Readback'):
            browser.call('browser_snapshot', {})
        historical = json.loads(browser.call('work_read', {
            'checkpoint_id': receipt['checkpoint_id']})['text'])
        assert historical['view'] == 'checkpoint' and 'historical' in historical['warning'].lower()
        assert historical['records'] == records
        assert len(json.dumps(historical, ensure_ascii=True)) <= 16000
        assert browser.work.source(source)['text'] == UI
        assert browser.call('browser_snapshot', {})['text']
        assert browser.work.read(key='0')['records'][0]['revision'] == 2
        assert browser.work.read_checkpoint(receipt['checkpoint_id']) == receipt
    finally:
        browser.work.close()


def test_paged_snapshot_credits_only_returned_records(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        browser.set_context_usage(0, 120000)
        observed = browser.call('browser_snapshot', {})['text']
        source = observed.split('source_id: ', 1)[1].splitlines()[0]
        browser.work.store([item(source), item(source, 'two', 'item-B')])
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary': 'Two records.', 'next_step': 'Read both.', 'record_keys': ['one', 'two']})['text'])
        browser.context_checkpoint_committed(receipt)
        first = json.loads(browser.call('work_read', {'checkpoint_id': receipt['checkpoint_id'], 'limit': 1})['text'])
        assert first['total'] == 2 and first['has_more'] and len(first['records']) == 1
        with pytest.raises(ValueError, match='Readback'):
            browser.call('browser_snapshot', {})
        browser.call('work_read', {'checkpoint_id': receipt['checkpoint_id'], 'offset': first['next_offset'], 'limit': 1})
        assert browser.call('browser_snapshot', {})['text']
    finally:
        browser.work.close()


def test_post_commit_corrupt_snapshot_cannot_unlock_browser(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        browser.set_context_usage(0, 120000)
        observed = browser.call('browser_snapshot', {})['text']
        source = observed.split('source_id: ', 1)[1].splitlines()[0]
        browser.work.store([item(source)])
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary': 'One record.', 'next_step': 'Read.', 'record_keys': ['one']})['text'])
        browser.context_checkpoint_committed(receipt)
        with closing(sqlite3.connect(browser.work.path)) as db, db:
            row = json.loads(db.execute('SELECT payload FROM work_revisions').fetchone()[0])
            row['fields']['reference'] = 'invented'
            db.execute('UPDATE work_revisions SET payload=?', (json.dumps(row),))
        with pytest.raises(ValueError, match='integrity|hash'):
            browser.call('work_read', {'checkpoint_id': receipt['checkpoint_id']})
        with pytest.raises(ValueError, match='Readback'):
            browser.call('browser_snapshot', {})
        assert 'browser_snapshot' not in {t['function']['name'] for t in browser.context_tools()}
    finally:
        browser.work.close()


def test_checkpoint_snapshot_cannot_cross_task_scope(tmp_path):
    path = tmp_path/'work.sqlite3'
    with WorkNotebook(path, 'first') as first:
        source = first.observe(UI, 'browser_snapshot', ORIGIN)
        first.store([item(source)])
        receipt = checkpoint(first, ['one'])
        with WorkNotebook(path, 'second') as second:
            with pytest.raises(ValueError, match='scope'):
                second.call('work_read', {'checkpoint_id': receipt['checkpoint_id']})
        assert first.read(checkpoint_id=receipt['checkpoint_id'])['records'][0]['fields']['reference'] == 'item-A'
