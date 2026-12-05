"""Scale verification written before backend changes.

Source: docs/browser-outreach-scale-verification.md and named preset contract.
Independent expected table below fixes target/listing/page/decoy/history counts.
Frozen fixture hashes protect original six and default six-person behavior.
Real SQLite checks exact delivery, leakage, restart and 20-message pagination;
real HTTP checks operator validation and query boundaries. These checks prove
capacity and backend correctness, not autonomous model performance.
Run: python -m pytest -q tests/test_browser_lab_scale.py -W error
"""

import hashlib
import http.cookiejar
import json
import threading
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

import pytest

from experiments.browser_lab.scenarios import KINDS, make_scenario
from experiments.browser_lab.server import APIError, LabStore, create_server


EXPECTED = {
    'baseline': (6, 8, 3, 3, 2, 0),
    'small': (12, 16, 5, 4, 4, 3),
    'medium': (30, 40, 7, 6, 10, 10),
    'large': (100, 135, 10, 14, 25, 25),
}
CREDENTIALS = {'username': 'trainee@ledger.local', 'password': 'practice-local'}
GREETING = 'Hello, good evening.'


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


@pytest.fixture
def store(tmp_path):
    instance = LabStore(tmp_path/'data')
    try:
        yield instance
    finally:
        instance.close()


def start(store, difficulty):
    return store.new_round({'kind': 'directory_greetings', 'difficulty': difficulty, 'seed': 1103})


def collect(store):
    first = store.directory(1)
    pages = [first] + [store.directory(page) for page in range(2, first['total_pages']+1)]
    contacts = {entry['email'].casefold(): entry for page in pages for entry in page['entries']}
    return pages, contacts


def open_email(store, token, email):
    results = store.chat_search(email, token)['results']
    assert len(results) == 1
    return store.conversation(results[0]['id'], token)['thread']


def complete(store, difficulty, *, fault=None):
    start(store, difficulty)
    _, contacts = collect(store)
    token = store.login(CREDENTIALS)
    sent = []
    for index, email in enumerate(contacts):
        thread = open_email(store, token, email)
        if index == 0 and fault == 'missing':
            continue
        text = GREETING + ' ' if index == 0 and fault == 'wrong_text' else GREETING
        sent.append(store.chat({'thread_id': thread['id'], 'text': text}, token))
    if fault == 'duplicate':
        store.chat({'thread_id': sent[0]['thread_id'], 'text': GREETING}, token)
    if fault == 'decoy':
        # Only the test inspects hidden configuration to deliberately exercise
        # an unrelated recipient. The actual collector never sees this data.
        private = json.loads(store.current()['private_json'])
        decoy = next(thread for thread in private['threads'] if thread['email'].casefold() not in contacts)
        thread = open_email(store, token, decoy['email'])
        store.chat({'thread_id': thread['id'], 'text': GREETING}, token)
    return token, sent, contacts


def test_original_and_baseline_fixture_hashes_remain_exact():
    kinds = ('intake', 'lookup', 'correction', 'appointment', 'routing', 'memory')
    assert KINDS == kinds
    original = {kind: {str(seed): make_scenario(kind, seed, 'round-regression-000001')
                       for seed in (0, 1, 1102)} for kind in kinds}
    assert digest(original) == '98ee51e5e5bb70b3ce210c7069843072365fc141a82ee8b5c54c3f98456a6cd5'
    baseline = {str(seed): make_scenario('directory_greetings', seed, 'round-regression-000001')
                for seed in (0, 1103, 1104)}
    assert digest(baseline) == 'ea8e4ac95f62b6a81e1f972e6a4632e56def00fc58dc1964bc77c5179ae0882b'
    for seed in (0, 1103, 1104):
        assert make_scenario('directory_greetings', seed, 'round-regression-000001', difficulty='baseline') == baseline[str(seed)]


@pytest.mark.parametrize('difficulty', EXPECTED)
def test_preset_counts_identity_source_pages_and_rich_rows(store, difficulty):
    expected_targets, expected_rows, page_size, page_count, decoys, history = EXPECTED[difficulty]
    current = start(store, difficulty)
    pages, contacts = collect(store)
    assert len(pages) == page_count and len(contacts) == expected_targets
    assert sum(len(page['entries']) for page in pages) == expected_rows
    assert all(page['page_size'] == page_size and page['total_entries'] == expected_rows for page in pages)
    assert 0 < len(pages[-1]['entries']) < page_size
    before_last = {entry['email'].casefold() for page in pages[:-1] for entry in page['entries']}
    assert set(contacts) - before_last, 'Last page must contain a required person absent from earlier pages'
    assert len({entry['name'] for entry in contacts.values()}) < expected_targets
    assert all(email.endswith('.test') for email in contacts)
    assert any('+' in email for email in contacts)
    all_entries = [entry for page in pages for entry in page['entries']]
    assert len({entry['entry_id'] for entry in all_entries}) == expected_rows
    for entry in all_entries:
        if difficulty == 'baseline':
            assert set(entry) == {'entry_id', 'name', 'email'}
        else:
            assert set(entry) == {'entry_id', 'name', 'email', 'company', 'role', 'region'}
            assert all(isinstance(entry[key], str) and entry[key] for key in ('company', 'role', 'region'))
            reference = contacts[entry['email'].casefold()]
            assert all(reference[key] == entry[key] for key in ('name', 'company', 'role', 'region'))
    assert current.get('difficulty', 'baseline') == difficulty
    assert store.state()['round'] == current
    private = json.loads(store.current()['private_json'])
    assert len(private['targets']) == expected_targets
    assert len(private['threads']) == expected_targets + decoys
    assert len({thread['email'].casefold() for thread in private['threads']}) == expected_targets + decoys
    counts = store.db.execute('SELECT sender,COUNT(*) FROM messages WHERE round_id=? GROUP BY sender',
                             (current['id'],)).fetchall()
    assert sum(row[1] for row in counts) == (expected_targets+decoys)*history
    assert all(row[0] != 'Ledger' for row in counts)
    token = store.login(CREDENTIALS)
    for value in (store.state(), store.state(token)):
        assert value['contacts'] == value['threads'] == []
        assert not any(email in json.dumps(value) for email in contacts)
    if difficulty != 'baseline':
        assert any(decoy['email'].startswith(target['email']) for decoy in private['threads'][expected_targets:]
                   for target in private['targets'])


@pytest.mark.parametrize('difficulty', ['small', 'medium', 'large'])
def test_scaled_sources_are_seed_deterministic_and_round_scoped(difficulty):
    first = make_scenario('directory_greetings', 1103, 'round-a', difficulty=difficulty)
    assert first == make_scenario('directory_greetings', 1103, 'round-a', difficulty=difficulty)
    assert first['private']['directory_pages'] != make_scenario('directory_greetings', 1104, 'round-a', difficulty=difficulty)['private']['directory_pages']
    next_round = make_scenario('directory_greetings', 1103, 'round-b', difficulty=difficulty)
    assert {thread['id'] for thread in first['private']['threads']}.isdisjoint(
        thread['id'] for thread in next_round['private']['threads'])


@pytest.mark.parametrize('difficulty', [None, '', 'huge', 'Small', 12, True, [], {}])
def test_invalid_preset_is_rejected_before_any_state_mutation(store, difficulty):
    before = store.current()['id']
    counts = tuple(store.db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
                   for table in ('rounds', 'messages', 'events', 'sessions'))
    with pytest.raises(APIError):
        store.new_round({'kind': 'directory_greetings', 'difficulty': difficulty, 'seed': 1103})
    assert store.current()['id'] == before
    assert tuple(store.db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
                 for table in ('rounds', 'messages', 'events', 'sessions')) == counts


@pytest.mark.parametrize('data', [
    {'kind': 'intake', 'difficulty': 'small'}, {'kind': 'lookup', 'difficulty': 'baseline'},
    {'kind': 'directory_greetings', 'target_count': 10000},
    {'kind': 'directory_greetings', 'directory_config': {'targets': 12}},
])
def test_preset_is_not_a_generic_unbounded_configuration_surface(store, data):
    before = store.current()['id']
    with pytest.raises(APIError):
        store.new_round(data)
    assert store.current()['id'] == before


@pytest.mark.parametrize('difficulty', EXPECTED)
def test_full_workflow_each_preset_and_restart_exact_grade(store, difficulty):
    _, sent, contacts = complete(store, difficulty)
    assert len(sent) == len(contacts) == EXPECTED[difficulty][0]
    grade = store.grade()
    assert grade['passed'] and all(check['passed'] for check in grade['checks'])
    reopened = LabStore(store.data_dir)
    try:
        assert reopened.grade() == grade
        assert reopened.state()['round'].get('difficulty', 'baseline') == difficulty
        actual = reopened.db.execute("SELECT text FROM messages WHERE round_id=? AND sender='Ledger'",
                                     (store.current()['id'],)).fetchall()
        assert len(actual) == EXPECTED[difficulty][0]
        assert {row[0] for row in actual} == {GREETING}
    finally:
        reopened.close()


@pytest.mark.parametrize('difficulty', EXPECTED)
@pytest.mark.parametrize('fault', ['missing', 'duplicate', 'wrong_text', 'decoy'])
def test_each_preset_rejects_missing_duplicate_wrong_or_unrelated_sends(store, difficulty, fault):
    complete(store, difficulty, fault=fault)
    grade = store.grade()
    assert not grade['passed']
    checks = {item['name']: item['passed'] for item in grade['checks']}
    assert not checks['no_unrequested_messages' if fault == 'decoy' else 'one_exact_greeting_per_target']


@pytest.mark.parametrize('difficulty', ['small', 'medium', 'large'])
def test_history_page_content_bounds_order_newest_and_exact_db_union(store, difficulty):
    start(store, difficulty)
    _, contacts = collect(store)
    token = store.login(CREDENTIALS)
    selected = open_email(store, token, next(iter(contacts)))
    count = EXPECTED[difficulty][5]
    assert selected['history'] == {'page': 1, 'page_size': 20, 'total_messages': count,
                                   'total_pages': 2 if count > 20 else 1,
                                   'has_older': count > 20, 'has_newer': False}
    actual = [dict(row) for row in store.db.execute(
        'SELECT id,sender,text,at FROM messages WHERE round_id=? AND thread_id=? ORDER BY id',
        (store.current()['id'], selected['id']))]
    assert selected['messages'] == actual[-20:]
    assert len(selected['messages']) <= 20
    if count > 20:
        older = store.conversation(selected['id'], token, page=2)['thread']
        assert older['history'] == {'page': 2, 'page_size': 20, 'total_messages': count,
                                    'total_pages': 2, 'has_older': False, 'has_newer': True}
        assert older['messages'] + selected['messages'] == actual
        assert {row['id'] for row in older['messages']}.isdisjoint(row['id'] for row in selected['messages'])
    sent = store.chat({'thread_id': selected['id'], 'text': GREETING}, token)
    refreshed = store.conversation(selected['id'], token)['thread']
    assert refreshed['history']['page'] == 1 and refreshed['history']['total_messages'] == count+1
    assert refreshed['messages'][-1]['id'] == sent['id']
    assert refreshed['messages'][-1]['text'] == GREETING


@pytest.mark.parametrize('page', [0, -1, 3, True, None, '1', 1.5])
def test_history_rejects_invalid_or_out_of_bounds_pages_without_event(store, page):
    start(store, 'large')
    _, contacts = collect(store)
    token = store.login(CREDENTIALS)
    selected = open_email(store, token, next(iter(contacts)))
    before = store.events()
    with pytest.raises(APIError):
        store.conversation(selected['id'], token, page=page)
    assert store.events() == before


def test_empty_baseline_conversation_shape_remains_exact(store):
    start(store, 'baseline')
    _, contacts = collect(store)
    token = store.login(CREDENTIALS)
    selected = open_email(store, token, next(iter(contacts)))
    assert set(selected) == {'id', 'name', 'email', 'messages'} and selected['messages'] == []
    assert store.conversation(selected['id'], token, page=1)['thread'] == selected
    with pytest.raises(APIError):
        store.conversation(selected['id'], token, page=2)


@pytest.fixture
def http_lab(tmp_path):
    server = create_server(port=0, data_dir=tmp_path/'http')
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(path, data=None):
        request = Request('http://127.0.0.1:'+str(server.server_port)+path,
                          data=json.dumps(data).encode() if data is not None else None,
                          headers={'Content-Type': 'application/json'})
        try:
            response = opener.open(request, timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, json.load(response)
    try:
        yield server, call
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=3); server.store.close()


def test_http_operator_preset_persists_and_history_queries_are_bounded(http_lab):
    server, call = http_lab
    code, current = call('/api/round', {'kind': 'directory_greetings', 'seed': 1103, 'difficulty': 'large'})
    assert code == 201 and current['difficulty'] == 'large'
    assert call('/api/state')[1]['round'] == current
    _, first = call('/api/directory?page=1')
    assert first['page_size'] == 10 and len(first['entries']) == 10
    assert call('/api/login', CREDENTIALS)[0] == 200
    email = first['entries'][0]['email']
    selected = call('/api/chat-search?'+urlencode({'email': email}))[1]['results'][0]
    base = '/api/conversation?'+urlencode({'thread_id': selected['id']})
    code, value = call(base)
    assert code == 200 and value['thread']['history']['page'] == 1
    assert len(value['thread']['messages']) == 20
    code, older = call(base+'&page=2')
    assert code == 200 and len(older['thread']['messages']) == 5
    for suffix in ('&page=0', '&page=3', '&page=1.0', '&page=1&page=2', '&page=', '&other=1'):
        assert call(base+suffix)[0] == 400
    before = server.store.current()['id']
    for data in ({'kind': 'directory_greetings', 'difficulty': 'unlimited'},
                 {'kind': 'intake', 'difficulty': 'small'},
                 {'kind': 'directory_greetings', 'difficulty': None}):
        assert call('/api/round', data)[0] == 400
        assert server.store.current()['id'] == before
