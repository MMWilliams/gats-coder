"""Contracts reproduced from small05, independently of model inference."""
from copy import deepcopy
from contextlib import closing
import hashlib
import json
import re
import sqlite3
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, function_tool
from ledger.browser_context import compact_native_observations
from ledger.browser_work import WORK_TOOLS, WorkNotebook


ORIGIN = 'https://example.test'
RAW = ('### Page\n- Page URL: https://example.test/one\n### Snapshot\n'
       '- generic [ref=e35]: 16 listings\n'
       '- paragraph [ref=e36]: First [ref=literal]  exact  spacing\n'
       '- generic [ref=e37]: avery@example.test\n')


def record(source, *, quote='16 listings', literal='16'):
    field = {'name': 'observed', 'value': literal, 'source_id': source}
    if quote is not None:
        field['quote'] = quote
    return {'key': 'model-chosen-key', 'note': 'Model-written note.', 'status': 'pending',
            'fields': [field], 'evidence': []}


def bare_browser(tmp_path):
    browser = Browser.__new__(Browser)
    browser.logins = None
    browser._credential_mode = False
    browser.data = SimpleNamespace(output=tmp_path)
    browser._work = None
    browser._work_scope = 'evidence-recovery'
    browser._work_observations = 0
    browser._work_observation_chars = 0
    browser.tools = deepcopy(WORK_TOOLS)
    return browser


def test_historical_quote_uses_identified_view_and_preserves_original_bytes(tmp_path):
    browser = bare_browser(tmp_path)
    try:
        observed = browser._observe_for_work('browser_snapshot', {'text': RAW})['text']
        source = re.search(r'^source_id: (\S+)$', observed, re.MULTILINE).group(1)
        messages = [{'role': 'tool', 'tool_name': 'browser_snapshot', 'content': observed}]
        for index in range(2):
            messages.append({'role': 'tool', 'tool_name': 'browser_snapshot',
                             'content': RAW.replace('16 listings', f'Other {index}')})
        historical = compact_native_observations(messages)[0]['content']
        quote = 'generic: 16 listings'
        assert quote in historical and quote not in RAW
        proposed = record(source)
        proposed['evidence'] = [{'source_id': source, 'quote': quote}]
        saved = json.loads(browser.call('work_store', {'records': [proposed]})['text'])['records'][0]
        citation = saved['evidence'][0]
        assert citation['view'] == 'canonical'
        assert citation['canonical_version'] == 'native-v1'
        assert citation['source_sha256'] == hashlib.sha256(RAW.encode()).hexdigest()
        assert saved['verified'] is False
        assert browser.work.source(source)['text'] == RAW
        scope = browser.work.scope
    finally:
        browser.work.close()
    with WorkNotebook(tmp_path/'browser-work.sqlite3', scope) as reopened:
        assert reopened.read()['records'] == [saved]
        canonical = reopened.source(source, view='canonical')
        assert quote in canonical['text']
        assert canonical['view_sha256'] == citation['view_sha256']
        assert canonical['sha256'] == hashlib.sha256(RAW.encode()).hexdigest()
        assert '[ref=e35]' not in canonical['text']
        assert '[ref=literal]  exact  spacing' in canonical['text']


def test_optional_quote_is_only_model_supplied_literal_and_schema_agrees(tmp_path):
    field_schema = next(t for t in WORK_TOOLS if t['function']['name'] == 'work_store')[
        'function']['parameters']['properties']['records']['items']['properties']['fields']['items']
    assert 'quote' not in field_schema['required']
    with WorkNotebook(tmp_path/'notes.sqlite3', 'task') as work:
        source = work.observe(RAW, 'browser_snapshot', ORIGIN)
        item = record(source, quote=None, literal='avery@example.test')
        saved = work.store([item])['records'][0]
        assert saved['fields'] == {'observed': 'avery@example.test'}
        assert saved['field_evidence']['observed']['quote'] == 'avery@example.test'
        item['fields'][0]['value'] = 'AVERY@example.test'
        with pytest.raises(ValueError, match='exact'):
            work.store([item])
        assert work.read()['records'] == [saved]


@pytest.mark.parametrize('quote,literal', [
    ('5 articles', '5'),
    ('avery@example.test, second@example.test', 'avery@example.test'),
    ('generic:  16 listings', '16'),
    ('generic: 16 LISTINGS', '16'),
])
def test_canonical_view_does_not_repair_invented_quotes(tmp_path, quote, literal):
    path = tmp_path/'not-created'/'notes.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = work.observe(RAW, 'browser_snapshot', ORIGIN)
        invalid = record(source, quote=quote, literal=literal)
        invalid['key'] = 'other-model-key'
        with pytest.raises(ValueError, match='exact'):
            work.store([record(source), invalid])
        assert not path.exists()
        assert work.read()['records'] == []


def test_same_quote_cannot_select_a_different_source_or_normalize_values(tmp_path):
    with WorkNotebook(tmp_path/'notes.sqlite3', 'task') as work:
        source = work.observe(RAW, 'browser_snapshot', ORIGIN)
        other = work.observe(RAW.replace('16 listings', '23 listings'), 'browser_snapshot', ORIGIN)
        item = record(other, quote='generic: 16 listings')
        with pytest.raises(ValueError, match='exact'):
            work.store([item])
        item = record(source, quote='First [ref=literal]  exact  spacing',
                      literal='First [ref=literal] exact spacing')
        with pytest.raises(ValueError, match='exact'):
            work.store([item])


def test_error_identifies_citation_location_without_suggesting_source_facts(tmp_path):
    with WorkNotebook(tmp_path/'notes.sqlite3', 'task') as work:
        source = work.observe(RAW, 'browser_snapshot', ORIGIN)
        item = record(source, quote='invented', literal='invented')
        with pytest.raises(ValueError) as caught:
            work.store([item])
        detail = json.loads(str(caught.value))
        assert detail['kind'] == 'work_validation_error'
        assert detail['location'] == 'records[0].fields[0]'
        assert detail['record_key'] == item['key']
        assert detail['field_name'] == 'observed'
        assert detail['source_id'] == source
        assert 'exact' in detail['message'] and 'work_source' in detail['recovery']
        assert 'avery@example.test' not in str(caught.value)
        assert not work.path.exists()


@pytest.mark.parametrize('tamper', ['text', 'version', 'hash'])
def test_canonical_persisted_view_is_checked_against_raw_not_trusted(tmp_path, tamper):
    path = tmp_path/'notes.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = work.observe(RAW, 'browser_snapshot', ORIGIN)
        work.store([record(source)])
    with closing(sqlite3.connect(path)) as db, db:
        payload = json.loads(db.execute('SELECT payload FROM work_sources').fetchone()[0])
        canonical = payload['canonical']
        if tamper == 'text':
            canonical['text'] += '\nINVENTED'
            canonical['sha256'] = hashlib.sha256(canonical['text'].encode()).hexdigest()
        elif tamper == 'version':
            canonical['version'] = 'untrusted-v999'
        else:
            canonical['sha256'] = '0'*64
        db.execute('UPDATE work_sources SET payload=?', (json.dumps(payload),))
    with WorkNotebook(path, 'task') as work:
        with pytest.raises(ValueError, match='integrity'):
            work.source(source, view='canonical')


def test_paged_source_does_not_embed_alternate_full_text_in_metadata(tmp_path):
    with WorkNotebook(tmp_path/'notes.sqlite3', 'task') as work:
        source = work.observe(RAW+'- text: '+('Ω'*4500)+'TAIL_SENTINEL', 'browser_snapshot', ORIGIN)
        raw = work.source(source, limit=20)
        canonical = work.source(source, view='canonical', limit=20)
        for page in (raw, canonical):
            assert page['has_more'] and page['next_offset'] == 20
            assert len(page['text']) == 20
            assert 'TAIL_SENTINEL' not in json.dumps(page)
            assert len(json.dumps(page, ensure_ascii=True)) <= 16000


def test_managed_repeated_errors_require_exact_source_read_not_more_writes(tmp_path):
    browser = bare_browser(tmp_path)
    browser.set_context_usage(100000, 120000)
    try:
        source = browser.work.observe(RAW, 'browser_snapshot', ORIGIN)
        invalid = {'records': [record(source, quote='invented', literal='invented')]}
        for _ in range(2):
            with pytest.raises(ValueError):
                browser.call('work_store', invalid)
        assert 'work_store' not in {t['function']['name'] for t in browser.context_tools()}
        with pytest.raises(ValueError, match='recovery'):
            browser.call('work_store', {'records': [record(source)]})
        with pytest.raises(ValueError):
            browser.call('work_source', {'source_id': 'not-a-source'})
        assert 'work_store' not in {t['function']['name'] for t in browser.context_tools()}
        before = (browser._work_observations, browser._work_observation_chars)
        browser.call('work_source', {'source_id': source, 'limit': 30})
        assert 'work_store' in {t['function']['name'] for t in browser.context_tools()}
        assert before == (browser._work_observations, browser._work_observation_chars)
        with pytest.raises(ValueError, match='checkpoint'):
            browser.call('browser_snapshot', {})
        browser.call('work_store', {'records': [record(source, quote=None)]})
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary': 'Model saved its selected field.', 'next_step': 'Read fresh UI.'})['text'])
        assert browser.work.validate_checkpoint(receipt)
        with pytest.raises(ValueError, match='checkpoint'):
            browser.call('browser_snapshot', {})
        browser.context_checkpoint_committed()
        assert browser._work_observations == browser._work_observation_chars == 0
    finally:
        browser.work.close()


def test_unmanaged_clients_keep_notebook_primitive_behavior(tmp_path):
    browser = bare_browser(tmp_path)
    try:
        source = browser.work.observe(RAW, 'browser_snapshot', ORIGIN)
        for _ in range(3):
            with pytest.raises(ValueError):
                browser.call('work_store', {'records': [record(source, quote='invalid')]})
        assert 'work_store' in {t['function']['name'] for t in browser.context_tools()}
        assert browser.call('work_store', {'records': [record(source)]})['text']
    finally:
        browser.work.close()


def test_legacy_raw_source_derives_canonical_without_writing_database(tmp_path):
    path = tmp_path/'notes.sqlite3'
    with WorkNotebook(path, 'task') as work:
        source = work.observe(RAW, 'browser_snapshot', ORIGIN)
        work.store([record(source)])
    with closing(sqlite3.connect(path)) as db, db:
        payload = json.loads(db.execute('SELECT payload FROM work_sources').fetchone()[0])
        del payload['canonical']
        db.execute('UPDATE work_sources SET payload=?', (json.dumps(payload),))
    original = path.read_bytes()
    with WorkNotebook(path, 'task') as work:
        assert work.source(source)['text'] == RAW
        canonical = work.source(source, view='canonical')
        assert 'generic: 16 listings' in canonical['text']
        assert canonical['canonical_view']['version'] == 'native-v1'
    assert path.read_bytes() == original


@pytest.mark.parametrize('location', ['key', 'name', 'source_id'])
def test_private_identifiers_reject_before_diagnostic_formatting(tmp_path, location):
    secret = 'private-credential-value'
    with WorkNotebook(tmp_path/'notes.sqlite3', 'task',
                      redact=lambda text: text.replace(secret, '[private]')) as work:
        source = work.observe(RAW, 'browser_snapshot', ORIGIN)
        item = record(source, quote='invented')
        if location == 'key':
            item['key'] = secret
        else:
            item['fields'][0][location] = secret
        with pytest.raises(ValueError) as caught:
            work.store([item])
        assert secret not in str(caught.value)
        assert 'private credential' in str(caught.value)
        assert not work.path.exists()


@pytest.mark.parametrize('rpc_fails', [False, True])
def test_maintenance_pauses_close_until_checkpoint_and_readback(tmp_path, rpc_fails):
    browser = bare_browser(tmp_path)
    browser.tools.append(function_tool('browser_close', 'Close the browser.', {}, []))
    calls = []

    def dispatch(name, args):
        calls.append((name, args))
        if rpc_fails:
            raise RuntimeError('Backend close failed')
        return {'text': 'No open tabs. Navigate to a URL to create one.'}

    browser._call = dispatch
    browser.set_context_usage(100000, 120000)
    try:
        for _ in range(3):
            with pytest.raises(ValueError, match='checkpoint'):
                browser.call('browser_close', {})
        assert not calls
        assert 'browser_close' not in {t['function']['name'] for t in browser.context_tools()}
        with pytest.raises(ValueError, match='checkpoint'):
            browser.call('browser_close', {})
        assert not calls
        source = browser.work.observe(RAW, 'browser_snapshot', ORIGIN)
        browser.call('work_source', {'source_id': source})
        browser.call('work_store', {'records': [record(source)]})
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary': 'Model-chosen progress.', 'next_step': 'Inspect fresh UI.',
            'record_keys': ['model-chosen-key']})['text'])
        with pytest.raises(ValueError, match='checkpoint'):
            browser.call('browser_close', {})
        assert not calls, 'Reading/saving alone cannot resume paused browser actions'
        browser.context_checkpoint_committed()
        with pytest.raises(ValueError, match='Readback'):
            browser.call('browser_close', {})
        browser.call('work_read', {'checkpoint_id': receipt['checkpoint_id']})
        assert 'browser_close' in {t['function']['name'] for t in browser.context_tools()}
        if rpc_fails:
            with pytest.raises(RuntimeError):
                browser.call('browser_close', {})
        else:
            browser.call('browser_close', {})
        assert len(calls) == 1
    finally:
        browser.work.close()


def test_ordinary_close_and_resource_cleanup_remain_available(tmp_path):
    browser = bare_browser(tmp_path)
    calls = []
    browser._call = lambda name, args: (calls.append(name) or {'text': 'Closed.'})
    browser.set_context_usage(0, 120000)
    for _ in range(3):
        browser.call('browser_close', {})
    assert calls == ['browser_close']*3
    browser.set_context_usage(100000, 120000)
    browser.server = SimpleNamespace(
        _rpc=lambda *args, **kwargs: calls.append('cleanup-rpc'),
        close=lambda: calls.append('server-close'))
    browser.temp = SimpleNamespace(cleanup=lambda: calls.append('temp-cleanup'))
    browser.close()
    assert calls[-3:] == ['cleanup-rpc', 'server-close', 'temp-cleanup']
