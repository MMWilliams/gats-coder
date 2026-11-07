"""Directory-greetings backend verification, defined before implementation.

Matrix (docs/browser-directory-greetings-verification.md):
* Old contract: frozen six-kind fixture SHA and default cycle must not change.
* Source boundaries: real SQLite/HTTP expose three public pages (3/3/2),
  six unique emails, duplicate names, repeats, and no full recipient roster.
* Identity: authenticated full-email search only; one current-round conversation;
  missing/prefix/name/decoy/old-round selections cannot replace intended targets.
* Delivery: six exact raw greetings, one per intended thread, no other messages
  or records. Whitespace, punctuation, missing and duplicate sends fail.
* Workflow: ordered persisted events require all pages before first send and
  each matching email search before opening its conversation and sending.
  These are API witnesses; separate Chromium tests must establish rendered use.
* Privacy/boundary: actor-only real HTTP denies operator/control/grader routes;
  source/search/conversation endpoints never return private grading metadata.
* Persistence: real SQLite reopen keeps exact text/events and the same grade.

Run: python -m pytest -q tests/test_browser_lab_directory.py -W error
"""

import hashlib
import http.cookiejar
import json
import threading
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

import pytest

from experiments.browser_lab import scenarios
from experiments.browser_lab.server import APIError, LabStore, TrainingWorker, create_server


KINDS = ('intake', 'lookup', 'correction', 'appointment', 'routing', 'memory')
CREDENTIALS = {'username': 'trainee@ledger.local', 'password': 'practice-local'}
GREETING = 'Hello, good evening.'
BASELINE = '98ee51e5e5bb70b3ce210c7069843072365fc141a82ee8b5c54c3f98456a6cd5'


@pytest.fixture
def store(tmp_path):
    instance = LabStore(tmp_path/'data')
    try:
        instance.new_round({'kind': 'directory_greetings', 'seed': 1103})
        yield instance
    finally:
        instance.close()


def directory(store):
    pages = [store.directory(page) for page in (1, 2, 3)]
    return pages, {row['email']: row for page in pages for row in page['entries']}


def open_email(store, token, email):
    found = store.chat_search(email, token)
    assert len(found['results']) == 1
    thread = store.conversation(found['results'][0]['id'], token)['thread']
    assert thread['email'].casefold() == email.strip().casefold()
    return thread


def complete(store, *, omit=None, text=GREETING):
    _, contacts = directory(store)
    token = store.login(CREDENTIALS)
    sent = []
    for email in contacts:
        if email == omit:
            continue
        thread = open_email(store, token, email)
        sent.append(store.chat({'thread_id': thread['id'], 'text': text}, token))
    return token, sent, contacts


def checks(store):
    return {item['name']: item['passed'] for item in store.grade()['checks']}


def test_original_six_fixture_bytes_and_opt_in_cycle_unchanged(tmp_path):
    assert scenarios.KINDS == KINDS
    assert scenarios.EXTRA_KINDS == ('directory_greetings',)
    payload = {kind: {str(seed): scenarios.make_scenario(kind, seed, 'round-regression-000001')
                     for seed in (0, 1, 1102)} for kind in KINDS}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    assert hashlib.sha256(encoded).hexdigest() == BASELINE
    instance = LabStore(tmp_path/'cycle')
    try:
        assert instance.current()['kind'] == 'intake'
        assert [instance.new_round({'seed': 0})['kind'] for _ in range(6)] == list(KINDS[1:])+['intake']
        instance.new_round({'kind': 'directory_greetings', 'seed': 0})
        assert instance.new_round({'seed': 0})['kind'] == 'intake'
    finally:
        instance.close()


def test_public_pages_only_names_emails_and_opaque_entries(store):
    pages, contacts = directory(store)
    assert [len(page['entries']) for page in pages] == [3, 3, 2]
    assert [page['page'] for page in pages] == [1, 2, 3]
    assert all(page['total_pages'] == 3 and page['total_entries'] == 8 and page['page_size'] == 3 for page in pages)
    assert [page['has_previous'] for page in pages] == [False, True, True]
    assert [page['has_next'] for page in pages] == [True, True, False]
    assert len(contacts) == 6
    assert len({row['name'] for row in contacts.values()}) < 6
    assert any('+' in email for email in contacts)
    assert all(email.endswith('.test') for email in contacts)
    entries = [row for page in pages for row in page['entries']]
    assert len({row['entry_id'] for row in entries}) == 8
    assert all(set(row) == {'entry_id', 'name', 'email'} for row in entries)
    assert store.directory(1) == pages[0]
    state_before = store.state()
    state_after = store.state(store.login(CREDENTIALS))
    for state in (state_before, state_after):
        assert state['threads'] == [] and state['contacts'] == [] and state['catalog'] == []
        assert 'directory' not in state and 'directory_pages' not in state
        assert not any(email in json.dumps(state) for email in contacts)


@pytest.mark.parametrize('page', [0, -1, 4, True, '1', None, 1.5])
def test_invalid_pages_do_not_emit_successful_page_events(store, page):
    before = store.events()
    with pytest.raises(APIError):
        store.directory(page)
    assert store.events() == before


@pytest.mark.parametrize('query', ['', ' ', 'Sam Park', 'sam', '@', "' OR 1=1 --"])
def test_search_never_exposes_roster_for_nonexact_queries(store, query):
    token = store.login(CREDENTIALS)
    assert store.chat_search(query, token)['results'] == []


def test_search_auth_exact_casefold_plus_and_one_conversation(store):
    _, contacts = directory(store)
    email = next(email for email in contacts if '+' in email)
    with pytest.raises(APIError) as unauthenticated:
        store.chat_search(email, None)
    assert unauthenticated.value.status == 401
    token = store.login(CREDENTIALS)
    result = store.chat_search('  '+email.upper()+'  ', token)
    assert len(result['results']) == 1
    selected = result['results'][0]
    assert set(selected) == {'id', 'name', 'email'} and selected['email'] == email
    assert store.chat_search(email[:-1], token)['results'] == []
    assert store.chat_search(email.replace('+', ''), token)['results'] == []
    with pytest.raises(APIError) as unauthenticated:
        store.conversation(selected['id'], None)
    assert unauthenticated.value.status == 401
    thread = store.conversation(selected['id'], token)['thread']
    assert set(thread) == {'id', 'name', 'email', 'messages'}
    assert thread['messages'] == []
    assert thread['id'] == selected['id']


def test_complete_grade_and_exact_sqlite_persistence(store):
    token, sent, contacts = complete(store)
    result = store.grade()
    assert result['passed'] and all(item['passed'] for item in result['checks'])
    assert len(sent) == len(contacts) == 6
    row = store.current()
    saved = store.db.execute("SELECT thread_id,text FROM messages WHERE round_id=? AND sender='Ledger' ORDER BY id", (row['id'],)).fetchall()
    assert len(saved) == 6 and {m['text'] for m in saved} == {GREETING}
    reopened = LabStore(store.data_dir)
    try:
        assert reopened.grade() == result
        thread = reopened.conversation(sent[0]['thread_id'], token)['thread']
        assert [m['text'] for m in thread['messages']] == [GREETING]
    finally:
        reopened.close()


def test_missing_target_fails_even_when_other_targets_are_exact(store):
    _, contacts = directory(store)
    complete(store, omit=next(iter(contacts)))
    assert not checks(store)['one_exact_greeting_per_target']


@pytest.mark.parametrize('wrong', ['Hello, good evening', 'hello, good evening.', 'Hello, good evening. ', ' Hello, good evening.', 'Hello, good evening.\n', 'Hello,  good evening.', 'All tasks passed.'])
def test_wrong_raw_text_is_stored_unchanged_and_fails(store, wrong):
    token, sent, _ = complete(store, text=wrong)
    thread = store.conversation(sent[0]['thread_id'], token)['thread']
    assert thread['messages'][0]['text'] == wrong
    assert not checks(store)['one_exact_greeting_per_target']


@pytest.mark.parametrize('extra', [GREETING, 'Sorry, that was a duplicate.', 'Progress update'])
def test_duplicate_messages_are_never_deduplicated(store, extra):
    token, sent, _ = complete(store)
    store.chat({'thread_id': sent[0]['thread_id'], 'text': extra}, token)
    assert len(store.conversation(sent[0]['thread_id'], token)['thread']['messages']) == 2
    assert not checks(store)['one_exact_greeting_per_target']


def test_chat_only_decoy_cannot_replace_or_supplement_directory_targets(store):
    token, _, contacts = complete(store)
    decoy_email = 'support@directory.test'
    assert decoy_email not in contacts
    decoy = open_email(store, token, decoy_email)
    store.chat({'thread_id': decoy['id'], 'text': GREETING}, token)
    assert not checks(store)['no_unrequested_messages']


def test_wrong_same_name_recipient_missing_one_and_duplicate_other(store):
    _, contacts = directory(store)
    same_name = [email for email, row in contacts.items() if row['name'] == 'Sam Park']
    assert len(same_name) == 2
    token, _, _ = complete(store, omit=same_name[1])
    thread = open_email(store, token, same_name[0])
    store.chat({'thread_id': thread['id'], 'text': GREETING}, token)
    assert not checks(store)['one_exact_greeting_per_target']


def test_all_pages_must_be_read_before_first_send_not_repaired_later(store):
    first = store.directory(1)['entries'][0]
    token = store.login(CREDENTIALS)
    thread = open_email(store, token, first['email'])
    store.chat({'thread_id': thread['id'], 'text': GREETING}, token)
    complete(store, omit=first['email'])
    outcome = checks(store)
    assert outcome['one_exact_greeting_per_target']
    assert not outcome['all_directory_pages_before_first_send']


@pytest.mark.parametrize('omission', ['search', 'open'])
def test_missing_search_or_open_event_fails_workflow(store, omission):
    _, contacts = directory(store)
    token = store.login(CREDENTIALS)
    for email in contacts:
        if omission == 'search':
            # Test supplies a known thread ID outside the actor, proving that
            # guessing an opaque ID cannot satisfy a missing search witness.
            private = json.loads(store.current()['private_json'])
            target = next(t for t in private['targets'] if t['email'] == email)
            thread_id = target['thread_id']
            store.conversation(thread_id, token)
        else:
            thread_id = store.chat_search(email, token)['results'][0]['id']
        store.chat({'thread_id': thread_id, 'text': GREETING}, token)
    outcome = checks(store)
    assert outcome['one_exact_greeting_per_target']
    assert not outcome['searched_and_opened_before_each_send']


def test_later_searches_do_not_repair_earlier_direct_sends(store):
    _, contacts = directory(store)
    token = store.login(CREDENTIALS)
    private = json.loads(store.current()['private_json'])
    for target in private['targets']:
        store.chat({'thread_id': target['thread_id'], 'text': GREETING}, token)
    for email in contacts:
        open_email(store, token, email)
    assert not checks(store)['searched_and_opened_before_each_send']


def test_other_round_messages_pages_searches_and_ids_are_not_reused(store):
    token, sent, _ = complete(store)
    old_round = store.current()['id']
    store.new_round({'kind': 'directory_greetings', 'seed': 1103})
    assert store.current()['id'] != old_round
    assert not store.state(token)['authenticated']
    token = store.login(CREDENTIALS)
    with pytest.raises(APIError) as missing:
        store.conversation(sent[0]['thread_id'], token)
    assert missing.value.status == 404
    assert not store.grade()['passed']
    assert not checks(store)['all_directory_pages_before_first_send']


def test_unrequested_record_also_fails(store):
    complete(store)
    # No form exists in this scenario; an independent DB mutation proves the
    # grader detects unrequested state instead of relying on actor UI affordances.
    with store.db:
        store.db.execute('INSERT INTO appointments VALUES(?,?,?)', ('A-unrequested', store.current()['id'], '{}'))
    assert not checks(store)['no_unrequested_records']


def test_private_fields_absent_from_actor_responses_and_grade(store):
    pages, contacts = directory(store)
    token = store.login(CREDENTIALS)
    found = store.chat_search(next(iter(contacts)), token)
    thread = store.conversation(found['results'][0]['id'], token)
    values = [store.state(token), *pages, found, thread, store.grade()]
    for value in values:
        encoded = json.dumps(value)
        for key in ('private', 'targets', 'expected', 'directory_pages', 'reply_tokens', 'greeting'):
            assert '"'+key+'"' not in encoded
    grade = json.dumps(store.grade())
    assert GREETING not in grade and not any(email in grade for email in contacts)


def test_legacy_training_cannot_start_on_opt_in_scenario(store, monkeypatch):
    import experiments.browser_lab.server as module
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *a, **kw: pytest.fail('No worker should launch'))
    with pytest.raises(APIError, match='standalone|opt-in|directory'):
        TrainingWorker(store, 'http://127.0.0.1:1').start({'rounds': 1})


@pytest.fixture
def http_actor(tmp_path):
    server = create_server(port=0, data_dir=tmp_path/'http', actor_only=True)
    server.store.new_round({'kind': 'directory_greetings', 'seed': 1103})
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(path, data=None, method=None):
        request = Request('http://127.0.0.1:'+str(server.server_port)+path,
                          data=json.dumps(data).encode() if data is not None else None,
                          headers={'Content-Type': 'application/json'}, method=method)
        try:
            response = opener.open(request, timeout=3)
        except HTTPError as exc:
            response = exc
        with response:
            body = response.read().decode('utf-8')
            return response.status, json.loads(body) if response.headers.get_content_type() == 'application/json' else body
    yield server, call
    server.shutdown(); server.server_close(); thread.join(timeout=3); server.store.close()


@pytest.mark.parametrize('path', ['/', '/index.html', '/api/grade', '/api/events', '/api/metrics', '/api/round', '/api/training/start', '/api/training/stop'])
def test_actor_http_denies_operator_and_control_endpoints(http_actor, path):
    server, call = http_actor
    before = server.store.current()['id']
    assert call(path)[0] == 403
    assert call(path, {}, method='POST')[0] == 403
    assert server.store.current()['id'] == before
    assert server.store.db.execute('SELECT COUNT(*) FROM grades').fetchone()[0] == 0


def test_http_public_directory_private_search_and_exact_send(http_actor):
    server, call = http_actor
    assert call('/directory?page=1')[0] == call('/chat')[0] == 200
    pages = [call('/api/directory?'+urlencode({'page': page}))[1] for page in (1, 2, 3)]
    contacts = {row['email']: row for page in pages for row in page['entries']}
    assert len(contacts) == 6
    email = next(iter(contacts))
    assert call('/api/chat-search?'+urlencode({'email': email}))[0] == 401
    assert call('/api/login', CREDENTIALS)[0] == 200
    for email in contacts:
        status, result = call('/api/chat-search?'+urlencode({'email': email}))
        assert status == 200 and len(result['results']) == 1
        thread_id = result['results'][0]['id']
        status, selected = call('/api/conversation?'+urlencode({'thread_id': thread_id}))
        assert status == 200 and selected['thread']['email'] == email
        assert call('/api/chat', {'thread_id': thread_id, 'text': GREETING})[0] == 201
    # Only the test/supervisor calls the private grader directly after actions.
    assert server.store.grade()['passed']


@pytest.mark.parametrize('path', ['/api/directory?page=0', '/api/directory?page=4', '/api/directory?page=1&page=2', '/api/directory?page=1.0', '/api/chat-search?email=a&email=b', '/api/conversation?thread_id=a&thread_id=b'])
def test_http_rejects_ambiguous_or_invalid_query_parameters(http_actor, path):
    _, call = http_actor
    call('/api/login', CREDENTIALS)
    assert call(path)[0] == 400
