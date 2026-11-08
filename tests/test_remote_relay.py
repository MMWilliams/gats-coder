"""Acceptance tests for the relay's HTTP boundary and actual durable SQLite mailbox."""
import base64
from contextlib import closing
import hashlib
import json
import sqlite3
import uuid

import pytest
from fastapi.testclient import TestClient

from remote.app import main

CONTROL = 'controller-test-token'
AGENT = 'agent-test-token'
ORIGIN = 'https://ledger.example.test'
C = {'Authorization': 'Bearer ' + CONTROL, 'Origin': ORIGIN}
A = {'Authorization': 'Bearer ' + AGENT}


def uid():
    return str(uuid.uuid4())


def payload(marker=b'opaque encrypted data'):
    return {'v': 1, 'nonce': base64.b64encode(b'123456789012').decode(),
            'ciphertext': base64.b64encode(marker + b'X' * 16).decode()}


@pytest.fixture
def relay(tmp_path):
    ticks = [1000.0]
    static = tmp_path / 'static'
    static.mkdir()
    (static / 'index.html').write_text('<h1>Ledger</h1>')
    options = dict(db_path=tmp_path / 'relay.sqlite3', static_dir=static,
                   control_hash=hashlib.sha256(CONTROL.encode()).hexdigest(),
                   agent_hash=hashlib.sha256(AGENT.encode()).hexdigest(),
                   origin=ORIGIN, clock=lambda: ticks[0])
    return TestClient(main.create_app(**options)), options, ticks


def put(client, command_id=None, encrypted=None):
    data = {'id': command_id or uid(), 'payload': encrypted or payload()}
    result = client.post('/api/commands', headers=C, json=data)
    assert result.status_code == 200, result.text
    return data


def test_health_only_public_and_no_docs(relay):
    client, _, _ = relay
    assert client.get('/api/health').json() == {'ok': True}
    for route in ['/api/status', '/api/events', '/api/agent/next', '/api/missing']:
        assert client.get(route).status_code == 401
    assert client.post('/api/health').status_code == 401
    assert client.get('/docs').status_code == 404
    assert client.get('/openapi.json').status_code == 404


@pytest.mark.parametrize('method,path,headers', [
    ('get', '/api/status', A), ('get', '/api/events', A),
    ('post', '/api/commands', A), ('get', '/api/agent/next', C),
    ('post', '/api/agent/ack', C), ('post', '/api/agent/heartbeat', C),
    ('post', '/api/events', C),
])
def test_roles_cannot_cross(relay, method, path, headers):
    client, _, _ = relay
    assert getattr(client, method)(path, headers=headers).status_code == 401


def test_missing_duplicate_or_invalid_auth_fails_closed(relay):
    _, options, _ = relay
    for changes in [{'control_hash': ''}, {'agent_hash': 'bad'}, {'origin': ''},
                    {'agent_hash': options['control_hash']}]:
        client = TestClient(main.create_app(**{**options, **changes}))
        assert client.get('/api/status', headers=C).status_code == 503
    client = TestClient(main.create_app(**options))
    assert client.get('/api/status?token=' + CONTROL).status_code == 401
    assert client.get('/api/status', headers={'Authorization': 'bearer ' + CONTROL}).status_code == 401


def test_origin_exact_and_no_cors_wildcard(relay):
    client, _, _ = relay
    for origin in ['https://evil.test', ORIGIN+'/', 'null', ORIGIN+'.evil.test']:
        assert client.get('/api/status', headers={**C, 'Origin': origin}).status_code == 403
    assert client.get('/api/status', headers={'Authorization': 'Bearer '+CONTROL}).status_code == 200
    response = client.options('/api/commands', headers={'Origin': ORIGIN})
    assert response.status_code == 401
    assert 'access-control-allow-origin' not in response.headers


def test_commands_idempotent_conflicts_and_real_restart(relay):
    client, options, _ = relay
    data = put(client)
    restarted = TestClient(main.create_app(**options))
    assert restarted.post('/api/commands', headers=C, json=data).json() == {'id': data['id'], 'state': 'queued'}
    assert restarted.get('/api/status', headers=C).json()['queued'] == 1
    changed = {**data, 'payload': payload(b'different ciphertext')}
    assert restarted.post('/api/commands', headers=C, json=changed).status_code == 409
    assert restarted.get('/api/agent/next', headers=A).json()['payload'] == data['payload']


def test_lease_expiry_redelivery_ack_and_ack_restart(relay):
    client, options, ticks = relay
    data = put(client)
    assert client.post('/api/agent/ack', headers=A, json={'id': data['id']}).status_code == 409
    first = client.get('/api/agent/next', headers=A).json()
    assert first['id'] == data['id'] and first['lease_until'] == 1060
    assert client.get('/api/agent/next', headers=A).json() is None
    ticks[0] = 1059.99
    assert client.get('/api/agent/next', headers=A).json() is None
    ticks[0] = 1060
    assert client.get('/api/agent/next', headers=A).json()['id'] == data['id']
    assert client.post('/api/agent/ack', headers=A, json={'id': data['id']}).json()['state'] == 'acked'
    assert client.post('/api/agent/ack', headers=A, json={'id': data['id']}).status_code == 200
    restarted = TestClient(main.create_app(**options))
    ticks[0] += 1000
    assert restarted.get('/api/agent/next', headers=A).json() is None
    assert restarted.post('/api/commands', headers=C, json=data).json()['state'] == 'acked'
    assert restarted.post('/api/agent/ack', headers=A, json={'id': uid()}).status_code == 404


def test_events_opaque_cursors_duplicates_and_restart(relay):
    client, options, _ = relay
    command = put(client)
    event = {'id': command['id'], 'event_id': uid(), 'payload': payload(b'event')}
    response = client.post('/api/events', headers=A, json=event)
    assert response.status_code == 200
    seq = response.json()['seq']
    assert client.post('/api/events', headers=A, json=event).json() == response.json()
    assert client.post('/api/events', headers=A, json={**event, 'payload': payload(b'different')}).status_code == 409
    assert client.post('/api/events', headers=A, json={**event, 'event_id': uid(), 'id': uid()}).status_code == 404
    restarted = TestClient(main.create_app(**options))
    assert restarted.get('/api/events?after=0', headers=C).json() == {
        'events': [{'seq': seq, **event}], 'cursor': seq}
    assert restarted.get(f'/api/events?after={seq}', headers=C).json() == {'events': [], 'cursor': seq}
    assert restarted.get('/api/events?after=-1', headers=C).status_code == 400


def test_agent_registered_task_accepts_events_once_and_only_for_agent(relay):
    client, options, _ = relay
    task, bad = uid(), {'Authorization': 'Bearer wrong'}
    for headers in (C, {}, bad):
        assert client.post('/api/agent/tasks', headers=headers, json={'id': task}).status_code == 401
    event = {'id': task, 'event_id': uid(), 'payload': payload(b'agent notice')}
    assert client.post('/api/events', headers=A, json=event).status_code == 404
    for _ in range(2):
        assert client.post('/api/agent/tasks', headers=A, json={'id': task}).json() == {'id': task, 'state': 'acked'}
    assert client.post('/api/events', headers=A, json=event).status_code == 200
    with closing(sqlite3.connect(options['db_path'])) as conn:
        assert conn.execute('SELECT state,payload FROM commands WHERE id=?', (task,)).fetchall() == [('acked', None)]
    assert client.get('/api/agent/next', headers=A).json() is None
    queued = put(client)
    assert client.post('/api/agent/tasks', headers=A, json={'id': queued['id']}).status_code == 200
    assert client.get('/api/agent/next', headers=A).json()['id'] == queued['id']


@pytest.mark.parametrize('bad', [
    {'v': 1, 'nonce': 'password', 'ciphertext': 'hello'},
    {'v': True, 'nonce': 'MTIzNDU2Nzg5MDEy', 'ciphertext': 'QUFBQUFBQUFBQUFBQUFBQQ=='},
    {'v': 1, 'nonce': 'MTIzNDU2Nzg5MDEy', 'ciphertext': 'YWJj'},
    {**payload(), 'text': 'my private desktop command'},
    {**payload(), 'v': 2}, {**payload(), 'nonce': '123'},
])
def test_reject_plaintext_or_invalid_envelopes_without_echo(relay, bad):
    client, _, _ = relay
    response = client.post('/api/commands', headers=C, json={'id': uid(), 'payload': bad})
    assert response.status_code == 400
    assert response.json() == {'error': 'invalid_envelope'}


def test_strict_bodies_and_ids(relay):
    client, _, _ = relay
    for raw in ['bad json', '[]', '{"id":"a","id":"b","payload":{}}']:
        assert client.post('/api/commands', headers=C, content=raw).status_code == 400
    for ident in ['../../secrets', 'a', 1, None]:
        assert client.post('/api/commands', headers=C, json={'id': ident, 'payload': payload()}).status_code == 400
    assert client.post('/api/agent/heartbeat', headers=A, json={'unexpected': 'secret'}).status_code == 400


def test_declared_and_chunked_body_limit(relay):
    client, _, _ = relay
    response = client.post('/api/commands', headers=C, content=b'x'*(main.MAX_BODY+1))
    assert response.status_code == 413
    def chunks():
        yield b'x'*main.MAX_BODY
        yield b'y'
    response = client.post('/api/commands', headers=C, content=chunks())
    assert response.status_code == 413
    assert response.json() == {'error': 'body_too_large'}


def test_heartbeat_status_does_not_expose_command_text(relay):
    client, _, ticks = relay
    assert client.get('/api/status', headers=C).json() == {'agent_online': False, 'last_seen': None, 'queued': 0}
    assert client.post('/api/agent/heartbeat', headers=A, json={}).status_code == 200
    put(client)
    assert client.get('/api/status', headers=C).json() == {'agent_online': True, 'last_seen': 1000.0, 'queued': 1}
    ticks[0] += 46
    assert client.get('/api/status', headers=C).json()['agent_online'] is False


def test_retention_removes_ciphertext_not_deduplication_or_queued_work(relay):
    client, options, ticks = relay
    pending = put(client)
    completed = put(client)
    for _ in range(2):
        leased = client.get('/api/agent/next', headers=A).json()
        if leased['id'] == completed['id']:
            client.post('/api/agent/ack', headers=A, json={'id': completed['id']})
    event = {'id': completed['id'], 'event_id': uid(), 'payload': payload()}
    assert client.post('/api/events', headers=A, json=event).status_code == 200
    ticks[0] += main.COMMAND_TTL + 1
    assert client.get('/api/events', headers=C).json()['events'] == []
    assert client.post('/api/events', headers=A, json=event).status_code == 200
    assert client.post('/api/events', headers=A, json={**event, 'payload': payload(b'different')}).status_code == 409
    assert client.post('/api/commands', headers=C, json=completed).json()['state'] == 'acked'
    assert client.get('/api/agent/next', headers=A).json()['id'] == pending['id']
    with closing(sqlite3.connect(options['db_path'])) as db:
        assert db.execute('SELECT payload FROM commands WHERE id=?', (completed['id'],)).fetchone()[0] is None
        assert db.execute('SELECT payload FROM events').fetchone()[0] is None


def test_capacity_rejects_new_work_without_dropping_accepted_work(relay, monkeypatch):
    client, _, _ = relay
    monkeypatch.setattr(main, 'MAX_QUEUED', 1)
    data = put(client)
    response = client.post('/api/commands', headers=C, json={'id': uid(), 'payload': payload()})
    assert response.status_code == 429
    assert client.get('/api/agent/next', headers=A).json()['id'] == data['id']


def test_static_headers_and_path_traversal(relay):
    client, options, _ = relay
    options['db_path'].parent.joinpath('outside.txt').write_text('do not expose')
    response = client.get('/')
    assert response.status_code == 200 and 'Ledger' in response.text
    for path in ['/', '/api/health', '/api/status', '/missing']:
        response = client.get(path)
        assert response.headers['cache-control'] == 'no-store'
        assert response.headers['referrer-policy'] == 'no-referrer'
        assert response.headers['x-frame-options'] == 'DENY'
        assert "script-src 'self'" in response.headers['content-security-policy']
        assert 'unsafe-inline' not in response.headers['content-security-policy']
    for path in ['/%2e%2e/outside.txt', '/..%2foutside.txt', '/remote.sqlite3']:
        assert client.get(path).status_code == 404


def test_duplicate_auth_headers_rejected(relay):
    client, _, _ = relay
    response = client.get('/api/status', headers=[('Authorization', 'Bearer '+CONTROL),
                                                  ('Authorization', 'Bearer '+AGENT)])
    assert response.status_code == 400


def test_event_retention_count_and_cursor_preserve_replay_tombstones(relay, monkeypatch):
    client, _, _ = relay
    monkeypatch.setattr(main, 'MAX_EVENT_PAYLOADS', 2)
    command = put(client)
    events = [{'id': command['id'], 'event_id': uid(), 'payload': payload(bytes([n]))} for n in range(3)]
    for event in events:
        assert client.post('/api/events', headers=A, json=event).status_code == 200
    response = client.get('/api/events', headers=C).json()
    assert [event['event_id'] for event in response['events']] == [event['event_id'] for event in events[1:]]
    assert client.post('/api/events', headers=A, json=events[0]).json()['seq'] == 1
    assert len(client.get('/api/events', headers=C).json()['events']) == 2
