"""Source retention is explicit; full actual readback precedes resumed UI."""
from copy import deepcopy
from contextlib import closing
import hashlib
import json
import re
import sqlite3
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, BrowserAgent, LocalOllama, function_tool, json_tool_schema
from ledger.browser_work import WORK_TOOLS

UI = ('### Page\n- Page URL: https://example.test/items\n### Snapshot\n'
      '- paragraph [ref=e1]: first item\n- paragraph [ref=e2]: second item\n')


def browser_stub(tmp_path):
    browser = Browser.__new__(Browser)
    browser.logins = None
    browser._credential_mode = False
    browser.data = SimpleNamespace(output=tmp_path)
    browser._work = None
    browser._work_scope = 'source-retention'
    browser._work_observations = browser._work_observation_chars = 0
    browser.tools = deepcopy(WORK_TOOLS) + [function_tool('browser_snapshot', 'Observe UI.', {}, [])]
    browser._call = lambda *_args: {'text': UI}
    browser.set_context_usage(0, 120000)
    return browser


def observe(browser, text=UI):
    browser._call = lambda *_args: {'text': text}
    shown = browser.call('browser_snapshot', {})['text']
    return re.search(r'^source_id: (\S+)$', shown, re.MULTILINE).group(1)


def data(browser, name, args):
    return json.loads(browser.call(name, args)['text'])


def checkpoint(browser, sources, **extra):
    args = {'summary': 'Preserve my chosen inputs.', 'next_step': 'Read the retained views.',
            'source_ids': sources, **extra}
    receipt = data(browser, 'work_checkpoint', args)
    browser.context_checkpoint_committed(receipt)
    return receipt


def blocked(browser):
    with pytest.raises(ValueError, match='[Rr]eadback|[Rr]ead retained'):
        browser.call('browser_snapshot', {})


def read(browser, source, cp, **args):
    return data(browser, 'work_source', {'source_id': source, 'checkpoint_id': cp, **args})


def read_all(browser, source, cp):
    offset = 0
    while True:
        page = read(browser, source, cp, offset=offset)
        if not page['has_more']:
            return
        assert page['next_offset'] > offset
        offset = page['next_offset']


def test_observed_sources_make_checkpoint_available_without_parsed_records(tmp_path):
    browser = browser_stub(tmp_path)
    source = observe(browser)
    assert 'work_checkpoint' in {t['function']['name'] for t in browser.context_tools()}
    assert not browser.work.path.exists(), 'Menus/observations must not archive inputs'
    cp = checkpoint(browser, [source])
    assert cp['source_ids'] == [source] and not browser.work.read()['records']
    blocked(browser)
    page = read(browser, source, cp['checkpoint_id'], limit=5)
    assert page['text'] == UI[:5]
    blocked(browser)
    read_all(browser, source, cp['checkpoint_id'])
    assert 'source_id:' in browser.call('browser_snapshot', {})['text']


def test_source_checkpoint_does_not_make_prose_or_joined_literals_valid(tmp_path):
    browser = browser_stub(tmp_path)
    source = observe(browser)
    with pytest.raises(ValueError, match='source|record_keys'):
        data(browser, 'work_checkpoint', {'summary': 'My unsupported facts.', 'next_step': 'Act.'})
    with pytest.raises(ValueError, match='exact|literal|quote'):
        data(browser, 'work_store', {'records': [{'key': 'bad', 'note': 'Unverified.',
             'status': 'pending', 'fields': [{'name': 'joined', 'value': 'first item,second item',
                                            'source_id': source}], 'evidence': []}]})
    assert not browser.work.path.exists()


def test_prior_unpinned_partial_failed_and_unrelated_reads_do_not_unlock(tmp_path):
    browser = browser_stub(tmp_path)
    source = observe(browser)
    other = observe(browser, UI.replace('first item', 'other item'))
    data(browser, 'work_source', {'source_id': source})
    cp = checkpoint(browser, [source])['checkpoint_id']
    with pytest.raises(ValueError, match='Pinned source readback'):
        data(browser, 'work_source', {'source_id': source})
    with pytest.raises(ValueError, match='Pinned source readback'):
        data(browser, 'work_source', {'source_id': source, 'view': 'canonical'})
    with pytest.raises(ValueError):
        read(browser, other, cp)
    with pytest.raises(ValueError):
        read(browser, source, cp, view='canonical')
    blocked(browser)
    read(browser, source, cp, limit=4)
    read(browser, source, cp, offset=4, limit=4)
    blocked(browser)
    read_all(browser, source, cp)
    browser.call('browser_snapshot', {})


def test_all_selected_sources_and_records_must_be_read(tmp_path):
    browser = browser_stub(tmp_path)
    first = observe(browser)
    second = observe(browser, UI.replace('first item', 'new item'))
    data(browser, 'work_store', {'records': [{'key': 'chosen', 'note': 'Model selected.',
         'status': 'pending', 'fields': [{'name': 'literal', 'value': 'first item',
                                        'source_id': first}], 'evidence': []}]})
    cp = checkpoint(browser, [second, first], record_keys=['chosen'])['checkpoint_id']
    data(browser, 'work_read', {'key': 'chosen'})
    read_all(browser, second, cp)
    blocked(browser)
    with pytest.raises(ValueError):
        data(browser, 'work_store', {'records': []})
    read_all(browser, first, cp)
    browser.call('browser_snapshot', {})


def test_out_of_order_overlapping_unicode_pages_require_complete_view(tmp_path):
    browser = browser_stub(tmp_path)
    text = UI + '- text: ' + '測試😀\n'*350
    source = observe(browser, text)
    cp = checkpoint(browser, [source])['checkpoint_id']
    middle = len(text)//2
    tail = read(browser, source, cp, offset=middle)
    assert tail['page_sha256'] == hashlib.sha256(tail['text'].encode()).hexdigest()
    read(browser, source, cp, offset=middle)
    blocked(browser)
    head = read(browser, source, cp, offset=0, limit=middle+10)
    assert head['text'] == text[:head['next_offset']]
    if head['next_offset'] < middle:
        read_all(browser, source, cp)
    browser.call('browser_snapshot', {})


def test_persisted_source_corruption_cannot_hide_behind_live_observation(tmp_path):
    browser = browser_stub(tmp_path)
    source = observe(browser)
    cp = checkpoint(browser, [source])['checkpoint_id']
    with closing(sqlite3.connect(browser.work.path)) as db, db:
        value = json.loads(db.execute('SELECT payload FROM work_sources WHERE source_id=?', (source,)).fetchone()[0])
        value['text'] += 'tampered'
        db.execute('UPDATE work_sources SET payload=? WHERE source_id=?', (json.dumps(value), source))
    with pytest.raises(ValueError, match='integrity|hash|source'):
        read(browser, source, cp)
    blocked(browser)


def test_pending_source_checkpoint_is_offered_without_widening_caller_schema(tmp_path):
    browser = browser_stub(tmp_path)
    source = observe(browser)
    cp = checkpoint(browser, [source])['checkpoint_id']
    offered = browser.context_tools()
    assert {t['function']['name'] for t in offered} == {'work_source'}
    schema = next(t['function']['parameters'] for t in offered if t['function']['name'] == 'work_source')
    assert schema['properties']['checkpoint_id']['enum'] == [cp]
    caller = deepcopy(offered)
    caller_schema = next(t['function']['parameters'] for t in caller if t['function']['name'] == 'work_source')
    caller_schema['properties']['limit']['maximum'] = 4
    bound = browser.bind_context_tools(caller)
    json_tool_schema(bound)
    with pytest.raises(ValueError):
        read(browser, source, cp, limit=5)
    assert read(browser, source, cp, limit=4)['next_offset'] == 4


def test_host_context_budget_applies_before_any_source_is_archived(tmp_path):
    browser = browser_stub(tmp_path)
    source = observe(browser, UI + '- text: ' + 'x'*2500)
    browser.set_context_usage(0, 4000)
    with pytest.raises(ValueError, match='budget|size|smaller|bound'):
        checkpoint(browser, [source])
    assert not browser.work.path.exists()


def test_overlapping_readback_does_not_retain_duplicate_source_copies(tmp_path):
    browser = browser_stub(tmp_path)
    source = observe(browser)
    cp = checkpoint(browser, [source])['checkpoint_id']
    for offset in range(1, 7):
        read(browser, source, cp, offset=offset, limit=100)
    blocked(browser)
    assert sum(len(text) for text in browser._work_source_readback_pages[source].values()) <= len(UI)
    read_all(browser, source, cp)
    assert not browser._work_source_readback_pages


def test_empty_record_view_and_empty_source_eof_do_not_unlock_input_readback(tmp_path):
    browser = browser_stub(tmp_path)
    source = observe(browser)
    cp = checkpoint(browser, [source])['checkpoint_id']
    with pytest.raises(ValueError, match='Readback.*work_source'):
        data(browser, 'work_read', {'checkpoint_id': cp})
    blocked(browser)
    empty = read(browser, source, cp, offset=len(UI))
    assert empty['text'] == '' and empty['has_more'] is False
    blocked(browser)
    read_all(browser, source, cp)
    browser.call('browser_snapshot', {})


def retained_kinds(browser, kind):
    source = observe(browser)
    # This is real cited current data even when the model selects sources only.
    # An irrelevant reader must not be admitted just because it returns data.
    data(browser, 'work_store', {'records': [{'key': 'chosen', 'note': 'Model selected.',
        'status': 'pending', 'fields': [{'name': 'literal', 'value': 'first item',
                                       'source_id': source}], 'evidence': []}]})
    selections = {'record_keys': ['chosen']} if kind in ('record', 'mixed') else {}
    sources = [source] if kind in ('source', 'mixed') else []
    return source, checkpoint(browser, sources, **selections)['checkpoint_id']


def tool_names(tools):
    return {tool['function']['name'] for tool in tools}


@pytest.mark.parametrize('kind,expected', [
    ('source', {'work_source'}), ('record', {'work_read'}),
    ('mixed', {'work_read', 'work_source'})])
def test_reader_kind_menu_and_binding_match_actual_pending_pins(tmp_path, kind, expected):
    browser = browser_stub(tmp_path)
    retained_kinds(browser, kind)
    original = deepcopy(browser.tools)
    assert tool_names(browser.context_tools()) == expected
    assert tool_names(browser.bind_context_tools(browser.tools)) == expected
    assert browser.tools == original
    blocked(browser)


@pytest.mark.parametrize('kind,wrong', [('source', 'work_read'), ('record', 'work_source')])
def test_reader_kind_rejects_irrelevant_read_before_notebook_access(tmp_path, monkeypatch, kind, wrong):
    browser = browser_stub(tmp_path)
    source, cp = retained_kinds(browser, kind)
    pending = deepcopy((browser._work_readback_pending, browser._work_source_readback_pending))
    called = []
    original = browser.work.call
    def traced(name, args):
        called.append((name, deepcopy(args)))
        return original(name, args)
    monkeypatch.setattr(browser.work, 'call', traced)
    args = {'key': 'chosen'} if wrong == 'work_read' else {'source_id': source, 'checkpoint_id': cp}
    dispatches = []
    def wrapper(name, arguments):
        dispatches.append((name, deepcopy(arguments)))
        return browser.call(name, arguments)
    with pytest.raises(ValueError, match='Readback'):
        wrapper(wrong, args)
    assert dispatches == [(wrong, args)] and called == []
    assert (browser._work_readback_pending, browser._work_source_readback_pending) == pending
    blocked(browser)


@pytest.mark.parametrize('first', ['source', 'record'])
def test_reader_kind_mixed_transition_rejects_stale_bound_reader(tmp_path, first):
    browser = browser_stub(tmp_path)
    source, cp = retained_kinds(browser, 'mixed')
    stale = browser.bind_context_tools(browser.tools)
    assert tool_names(stale) == {'work_read', 'work_source'}
    if first == 'source':
        read_all(browser, source, cp)
        wrong, args, remaining = 'work_source', {'source_id': source, 'checkpoint_id': cp}, 'work_read'
    else:
        data(browser, 'work_read', {'checkpoint_id': cp, 'key': 'chosen'})
        wrong, args, remaining = 'work_read', {'checkpoint_id': cp, 'key': 'chosen'}, 'work_source'
    # Runtime checks current pins even before the caller refreshes/rebinds its menu.
    with pytest.raises(ValueError, match='Readback'):
        browser.call(wrong, args)
    assert tool_names(browser.context_tools()) == {remaining}
    assert tool_names(browser.bind_context_tools(stale)) == {remaining}
    blocked(browser)
    if remaining == 'work_read':
        data(browser, 'work_read', {'checkpoint_id': cp, 'key': 'chosen'})
    else:
        read_all(browser, source, cp)
    assert not browser._work_readback_due()
    browser.call('browser_snapshot', {})


def test_reader_kind_binding_intersects_caller_names_and_keeps_limits(tmp_path):
    browser = browser_stub(tmp_path)
    source, cp = retained_kinds(browser, 'source')
    wrong = [deepcopy(t) for t in browser.tools if t['function']['name'] == 'work_read']
    assert browser.bind_context_tools(wrong) == []
    assert browser.bind_context_tools([]) == []
    caller = deepcopy(browser.tools)
    schema = next(t['function']['parameters'] for t in caller if t['function']['name'] == 'work_source')
    schema['properties']['limit']['maximum'] = 4
    before = deepcopy(caller)
    assert tool_names(browser.bind_context_tools(caller)) == {'work_source'}
    assert caller == before
    with pytest.raises(ValueError, match='contract'):
        read(browser, source, cp, limit=5)
    assert read(browser, source, cp, limit=4)['text'] == UI[:4]
    blocked(browser)


def test_reader_kind_waits_for_every_pin_of_each_kind_and_resumes_caller_ui(tmp_path):
    browser = browser_stub(tmp_path)
    first, second = observe(browser), observe(browser, UI.replace('second item', 'another item'))
    data(browser, 'work_store', {'records': [
        {'key': key, 'note': 'Model selected.', 'status': 'pending',
         'fields': [{'name': 'literal', 'value': 'first item', 'source_id': source}], 'evidence': []}
        for key, source in [('one', first), ('two', second)]]})
    cp = checkpoint(browser, [first, second], record_keys=['one', 'two'])['checkpoint_id']
    data(browser, 'work_read', {'checkpoint_id': cp, 'key': 'one'})
    assert tool_names(browser.context_tools()) == {'work_read', 'work_source'}
    read_all(browser, first, cp)
    assert tool_names(browser.context_tools()) == {'work_read', 'work_source'}
    read_all(browser, second, cp)
    assert tool_names(browser.context_tools()) == {'work_read'}
    data(browser, 'work_read', {'checkpoint_id': cp, 'key': 'two'})
    assert browser._work_readback_checkpoint == cp and not browser._work_readback_due()
    caller_ui = [t for t in browser.tools if t['function']['name'] == 'browser_snapshot']
    assert browser.bind_context_tools(caller_ui) == caller_ui
    browser.call('browser_snapshot', {})


@pytest.mark.parametrize('restriction', ['name', 'schema', 'false_schema'])
def test_reader_kind_empty_agent_menu_stops_incomplete_without_model_request(tmp_path, restriction):
    browser = browser_stub(tmp_path)
    retained_kinds(browser, 'source')
    if restriction == 'name':
        browser.tools = [t for t in browser.tools if t['function']['name'] == 'work_read']
    elif restriction == 'false_schema':
        browser.tools = [t for t in browser.tools if t['function']['name'] == 'work_source']
        browser.tools[0]['function']['parameters'] = False
    else:
        browser.tools = [t for t in browser.tools if t['function']['name'] == 'work_source']
        schema = browser.tools[0]['function']['parameters']
        schema['properties']['checkpoint_id']['enum'] = ['caller-excludes-existing-checkpoint']
        schema['required'].append('checkpoint_id')
    class Model:
        vision = False
        calls = 0
        def chat(self, messages, tools):
            self.calls += 1
            return {'content': 'A model answer from an empty menu must not be requested.'}
    model = Model()
    actor = BrowserAgent(model, browser, context_chars=120000)
    answer = actor.ask('Resume my saved inputs.')
    assert model.calls == 0
    assert actor.exhausted and 'incomplete' in answer.lower()
    assert 'readback' in answer.lower()
    assert [message['role'] for message in actor.messages] == ['system', 'user']
    assert browser._work_source_readback_pending


@pytest.mark.parametrize('json_mode', [False, True])
def test_reader_kind_native_and_json_agent_reads_exact_source_before_ui(tmp_path, json_mode):
    browser = browser_stub(tmp_path)
    source, cp = retained_kinds(browser, 'source')
    client = LocalOllama(thinking=False)
    client.json_tools = json_mode
    requests, dispatches = [], []
    original = browser.call
    def traced(name, args):
        dispatches.append((name, deepcopy(args)))
        return original(name, args)
    browser.call = traced
    def request(path, payload):
        assert path == '/api/chat'
        requests.append(deepcopy(payload))
        step = len(requests)
        if step <= 2:
            if json_mode:
                choices = payload['format']['oneOf']
                assert {name for row in choices if 'tool' in row['properties']
                        for name in row['properties']['tool']['enum']} == {'work_source'}
            else:
                assert tool_names(payload['tools']) == {'work_source'}
            args = {'source_id': source, 'checkpoint_id': cp, 'offset': 0 if step == 1 else 5}
            if step == 1:
                args['limit'] = 5
            name = 'work_source'
            assert browser._work_source_readback_pending
        elif step == 3:
            assert not browser._work_readback_due()
            name, args = 'browser_snapshot', {}
        else:
            assert step == 4
            return {'message': {'content': json.dumps({'answer': 'Read my retained source.'}) if json_mode else 'Read my retained source.'},
                    'prompt_eval_count': 1000, 'eval_count': 10}
        message = ({'content': json.dumps({'tool': name, 'arguments': args})} if json_mode else
                   {'content': '', 'tool_calls': [{'id': str(step), 'function': {'name': name, 'arguments': args}}]})
        return {'message': message, 'prompt_eval_count': 1000, 'eval_count': 40}
    client.request = request
    actor = BrowserAgent(client, browser, max_tools=5, context_chars=120000)
    assert actor.ask('Read my retained input and resume observation.') == 'Read my retained source.'
    assert not actor.exhausted and len(requests) == 4
    assert dispatches == [('work_source', {'source_id': source, 'checkpoint_id': cp, 'offset': 0, 'limit': 5}),
                          ('work_source', {'source_id': source, 'checkpoint_id': cp, 'offset': 5}),
                          ('browser_snapshot', {})]


def test_reader_kind_empty_source_registration_stays_rejected(tmp_path):
    browser = browser_stub(tmp_path)
    with pytest.raises(ValueError, match='UI source text'):
        browser.work.observe('', 'browser_snapshot', 'https://example.test')
    assert not browser.work.path.exists()
    assert not browser._work_readback_due()
