"""Opaque remote mailbox. Decryption keys and desktop execution never live here."""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

MAX_BODY = 2 * 1024 * 1024
MAX_CIPHERTEXT = 1500 * 1024
LEASE_SECONDS = 60
EVENT_TTL = 24 * 60 * 60
COMMAND_TTL = 7 * EVENT_TTL
MAX_EVENT_PAYLOADS = 10_000
MAX_TOMBSTONES = 100_000
MAX_QUEUED = 1000
MAX_STORED_BYTES = 128 * 1024 * 1024
HEADERS = {
    'Cache-Control': 'no-store',
    'Referrer-Policy': 'no-referrer',
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
    'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
}
SCHEMA = '''
CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY, digest TEXT NOT NULL, payload TEXT,
    state TEXT NOT NULL DEFAULT 'queued', created REAL NOT NULL,
    lease_until REAL, acknowledged REAL
);
CREATE INDEX IF NOT EXISTS commands_pending ON commands(state, created);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE NOT NULL,
    command_id TEXT NOT NULL REFERENCES commands(id), digest TEXT NOT NULL,
    payload TEXT, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value REAL NOT NULL);
'''


class Rejected(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


def canonical_json(value):
    return json.dumps(value, separators=(',', ':'), sort_keys=True, ensure_ascii=True)


def envelope(value):
    if not isinstance(value, dict) or set(value) != {'v', 'nonce', 'ciphertext'}:
        raise Rejected(400, 'invalid_envelope')
    if type(value['v']) is not int or value['v'] != 1:
        raise Rejected(400, 'invalid_envelope')
    for field, minimum, maximum in [('nonce', 12, 12), ('ciphertext', 16, MAX_CIPHERTEXT)]:
        encoded = value[field]
        if not isinstance(encoded, str) or len(encoded) > (maximum + 2) // 3 * 4:
            raise Rejected(400, 'invalid_envelope')
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            raise Rejected(400, 'invalid_envelope') from None
        if not minimum <= len(raw) <= maximum or base64.b64encode(raw).decode() != encoded:
            raise Rejected(400, 'invalid_envelope')
    return canonical_json(value)


def identifier(value):
    try:
        valid = isinstance(value, str) and str(uuid.UUID(value)) == value
    except (ValueError, AttributeError):
        valid = False
    if not valid:
        raise Rejected(400, 'invalid_id')
    return value


async def body(request, keys):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate field')
            result[key] = value
        return result
    try:
        value = json.loads(await request.body(), object_pairs_hook=pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, UnicodeError):
        raise Rejected(400, 'invalid_json') from None
    if not isinstance(value, dict) or set(value) != set(keys):
        raise Rejected(400, 'invalid_fields')
    return value


class Boundary:
    """Authenticate before buffering; bound chunked bodies as well as Content-Length."""
    def __init__(self, app, control_hash, agent_hash, origin):
        self.app, self.control_hash, self.agent_hash, self.origin = app, control_hash, agent_hash, origin

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        async def secured_send(message):
            if message['type'] == 'http.response.start':
                original = [(k, v) for k, v in message.get('headers', [])
                            if k.decode().lower() not in {key.lower() for key in HEADERS}]
                message['headers'] = original + [(k.lower().encode(), v.encode()) for k, v in HEADERS.items()]
            await send(message)
        async def reject(status, code):
            await JSONResponse({'error': code}, status_code=status)(scope, receive, secured_send)
        path, method = scope['path'], scope['method']
        headers = {k.lower(): v for k, v in scope['headers']}
        for name in (b'authorization', b'origin', b'content-length'):
            if sum(k.lower() == name for k, _ in scope['headers']) > 1:
                return await reject(400, 'duplicate_header')
        if path.startswith('/api') and not (path == '/api/health' and method == 'GET'):
            if (not re.fullmatch('[a-f0-9]{64}', self.control_hash)
                    or not re.fullmatch('[a-f0-9]{64}', self.agent_hash)
                    or self.control_hash == self.agent_hash or not self.origin):
                return await reject(503, 'not_configured')
            agent_route = path.startswith('/api/agent/') or (path == '/api/events' and method == 'POST')
            want = self.agent_hash if agent_route else self.control_hash
            auth = headers.get(b'authorization', b'')
            if not auth.startswith(b'Bearer ') or len(auth) > 1024:
                return await reject(401, 'unauthorized')
            digest = hashlib.sha256(auth[7:]).hexdigest()
            if not hmac.compare_digest(want, digest):
                return await reject(401, 'unauthorized')
            if b'origin' in headers and headers[b'origin'].decode('latin1') != self.origin:
                return await reject(403, 'origin_rejected')
        try:
            if int(headers.get(b'content-length', b'0')) > MAX_BODY:
                return await reject(413, 'body_too_large')
        except ValueError:
            return await reject(400, 'invalid_content_length')
        chunks, count = [], 0
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            data = message.get('body', b'')
            count += len(data)
            if count > MAX_BODY:
                return await reject(413, 'body_too_large')
            chunks.append(data)
            if not message.get('more_body', False):
                break
        sent = False
        async def buffered_receive():
            nonlocal sent
            if not sent:
                sent = True
                return {'type': 'http.request', 'body': b''.join(chunks), 'more_body': False}
            return await receive()
        await self.app(scope, buffered_receive, secured_send)


def create_app(db_path=None, *, control_hash=None, agent_hash=None, origin=None, clock=time.time,
               static_dir=None):
    """Factory allows real independent databases and an explicit clock in acceptance tests."""
    db_path = Path(db_path or os.environ.get('LEDGER_REMOTE_DB', 'remote.sqlite3'))
    static = Path(static_dir or Path(__file__).parent / 'static').resolve()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(Boundary,
        control_hash=control_hash if control_hash is not None else os.environ.get('LEDGER_CONTROL_TOKEN_SHA256', ''),
        agent_hash=agent_hash if agent_hash is not None else os.environ.get('LEDGER_AGENT_TOKEN_SHA256', ''),
        origin=origin if origin is not None else os.environ.get('LEDGER_PUBLIC_ORIGIN', ''))

    @contextmanager
    def database():
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('PRAGMA journal_mode=WAL')
            conn.executescript(SCHEMA)
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('UPDATE events SET payload=NULL WHERE payload IS NOT NULL AND created<?', (clock()-EVENT_TTL,))
            conn.execute('UPDATE events SET payload=NULL WHERE seq IN '
                         '(SELECT seq FROM events WHERE payload IS NOT NULL ORDER BY seq DESC LIMIT -1 OFFSET ?)',
                         (MAX_EVENT_PAYLOADS,))
            conn.execute("UPDATE commands SET payload=NULL WHERE state='acked' AND acknowledged<?", (clock()-COMMAND_TTL,))
            yield conn
            conn.execute('UPDATE events SET payload=NULL WHERE seq IN '
                         '(SELECT seq FROM events WHERE payload IS NOT NULL ORDER BY seq DESC LIMIT -1 OFFSET ?)',
                         (MAX_EVENT_PAYLOADS,))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def capacity(conn, incoming, table):
        if conn.execute(f'SELECT count(*) FROM {table}').fetchone()[0] >= MAX_TOMBSTONES:
            raise Rejected(429, 'mailbox_capacity')
        total = conn.execute('SELECT coalesce(sum(length(payload)),0) FROM commands').fetchone()[0]
        total += conn.execute('SELECT coalesce(sum(length(payload)),0) FROM events').fetchone()[0]
        if total + len(incoming) > MAX_STORED_BYTES:
            raise Rejected(429, 'mailbox_capacity')

    @app.exception_handler(Rejected)
    async def rejected_handler(request, exc):
        return JSONResponse({'error': exc.code}, status_code=exc.status)

    @app.exception_handler(Exception)
    async def unexpected_handler(request, exc):
        return JSONResponse({'error': 'internal_error'}, status_code=500, headers=HEADERS)

    @app.get('/api/health')
    def health():
        return {'ok': True}

    @app.post('/api/commands')
    async def command(request: Request):
        value = await body(request, {'id', 'payload'})
        command_id, payload = identifier(value['id']), envelope(value['payload'])
        digest = hashlib.sha256(payload.encode()).hexdigest()
        with database() as conn:
            old = conn.execute('SELECT digest,state FROM commands WHERE id=?', (command_id,)).fetchone()
            if old:
                if old['digest'] != digest:
                    raise Rejected(409, 'id_conflict')
                return {'id': command_id, 'state': old['state']}
            if conn.execute("SELECT count(*) FROM commands WHERE state!='acked'").fetchone()[0] >= MAX_QUEUED:
                raise Rejected(429, 'mailbox_capacity')
            capacity(conn, payload, 'commands')
            conn.execute('INSERT INTO commands(id,digest,payload,created) VALUES(?,?,?,?)',
                         (command_id, digest, payload, clock()))
        return {'id': command_id, 'state': 'queued'}

    @app.get('/api/agent/next')
    def next_command():
        with database() as conn:
            row = conn.execute("SELECT * FROM commands WHERE state='queued' OR "
                               "(state='leased' AND lease_until<=?) ORDER BY created,id LIMIT 1", (clock(),)).fetchone()
            if row is None:
                return None
            conn.execute("UPDATE commands SET state='leased',lease_until=? WHERE id=?", (clock()+LEASE_SECONDS, row['id']))
            return {'id': row['id'], 'payload': json.loads(row['payload']), 'lease_until': clock()+LEASE_SECONDS}

    @app.post('/api/agent/ack')
    async def acknowledge(request: Request):
        command_id = identifier((await body(request, {'id'}))['id'])
        with database() as conn:
            row = conn.execute('SELECT state FROM commands WHERE id=?', (command_id,)).fetchone()
            if row is None:
                raise Rejected(404, 'unknown_command')
            if row['state'] == 'queued':
                raise Rejected(409, 'not_leased')
            conn.execute("UPDATE commands SET state='acked',acknowledged=coalesce(acknowledged,?),lease_until=NULL WHERE id=?",
                         (clock(), command_id))
        return {'id': command_id, 'state': 'acked'}

    @app.post('/api/agent/tasks')
    async def agent_task(request: Request):
        # Work the desktop starts itself (scheduled jobs, drafts) needs a
        # mailbox row so its encrypted events can be delivered. No payload.
        command_id = identifier((await body(request, {'id'}))['id'])
        with database() as conn:
            if not conn.execute('SELECT 1 FROM commands WHERE id=?', (command_id,)).fetchone():
                capacity(conn, '', 'commands')
                conn.execute("INSERT INTO commands(id,digest,state,created,acknowledged) VALUES(?,?,'acked',?,?)",
                             (command_id, 'agent', clock(), clock()))
        return {'id': command_id, 'state': 'acked'}

    @app.post('/api/agent/heartbeat')
    async def heartbeat(request: Request):
        await body(request, set())
        with database() as conn:
            conn.execute("INSERT INTO metadata(key,value) VALUES('last_seen',?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (clock(),))
        return {'ok': True}

    @app.get('/api/status')
    def status():
        with database() as conn:
            row = conn.execute("SELECT value FROM metadata WHERE key='last_seen'").fetchone()
            queued = conn.execute("SELECT count(*) FROM commands WHERE state!='acked'").fetchone()[0]
        seen = row['value'] if row else None
        return {'agent_online': seen is not None and 0 <= clock()-seen <= 45,
                'last_seen': seen, 'queued': queued}

    @app.post('/api/events')
    async def add_event(request: Request):
        value = await body(request, {'id', 'event_id', 'payload'})
        command_id, event_id = identifier(value['id']), identifier(value['event_id'])
        payload = envelope(value['payload'])
        digest = hashlib.sha256(payload.encode()).hexdigest()
        with database() as conn:
            old = conn.execute('SELECT seq,command_id,digest FROM events WHERE event_id=?', (event_id,)).fetchone()
            if old:
                if old['command_id'] != command_id or old['digest'] != digest:
                    raise Rejected(409, 'event_id_conflict')
                return {'seq': old['seq'], 'event_id': event_id}
            if not conn.execute('SELECT 1 FROM commands WHERE id=?', (command_id,)).fetchone():
                raise Rejected(404, 'unknown_command')
            capacity(conn, payload, 'events')
            cursor = conn.execute('INSERT INTO events(event_id,command_id,digest,payload,created) VALUES(?,?,?,?,?)',
                                  (event_id, command_id, digest, payload, clock()))
            seq = cursor.lastrowid
        return {'seq': seq, 'event_id': event_id}

    @app.get('/api/events')
    def events(request: Request):
        raw = request.query_params.get('after', '0')
        if not re.fullmatch(r'[0-9]{1,18}', raw):
            raise Rejected(400, 'invalid_cursor')
        after = int(raw)
        with database() as conn:
            rows = conn.execute('SELECT * FROM events WHERE seq>? AND payload IS NOT NULL ORDER BY seq LIMIT 100', (after,)).fetchall()
            high = conn.execute('SELECT coalesce(max(seq),0) FROM events').fetchone()[0]
        return {'events': [{'seq': row['seq'], 'id': row['command_id'], 'event_id': row['event_id'],
                            'payload': json.loads(row['payload'])} for row in rows],
                'cursor': rows[-1]['seq'] if rows else max(after, high)}

    @app.get('/{path:path}')
    def files(path: str):
        if path == 'api' or path.startswith('api/'):
            return JSONResponse({'error': 'not_found'}, status_code=404)
        target = (static / (path or 'index.html')).resolve()
        if not target.is_relative_to(static) or not target.is_file():
            return JSONResponse({'error': 'not_found'}, status_code=404)
        return FileResponse(target)

    return app


app = create_app()
