"""Private relay envelopes and an encrypted local receipt/outbox store."""
from __future__ import annotations
import base64
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def encode(value):
    return base64.urlsafe_b64encode(value).decode().rstrip('=')

def decode(value):
    return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))

def seal(key, identity, value):
    nonce = os.urandom(12)
    raw = json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    return {'v': 1, 'nonce': base64.b64encode(nonce).decode(),
            'ciphertext': base64.b64encode(AESGCM(key).encrypt(nonce, raw, identity.encode())).decode()}

def unseal(key, identity, envelope):
    if set(envelope) != {'v', 'nonce', 'ciphertext'} or envelope['v'] != 1:
        raise ValueError('Unsupported encrypted envelope')
    nonce = base64.b64decode(envelope['nonce'], validate=True)
    if len(nonce) != 12: raise ValueError('Invalid nonce')
    raw = AESGCM(key).decrypt(nonce, base64.b64decode(envelope['ciphertext'], validate=True), identity.encode())
    value = json.loads(raw)
    if not isinstance(value, dict): raise ValueError('Expected an object')
    return value

def save_config(path, config):
    from .credentials import _dpapi
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_dpapi(json.dumps(config).encode(), True))

def read_config(path):
    from .credentials import _dpapi
    return json.loads(_dpapi(Path(path).read_bytes(), False))

class Store:
    def __init__(self, path, key):
        self.key = key; self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript('''PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
          CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, payload TEXT NOT NULL, state TEXT NOT NULL, updated REAL NOT NULL);
          CREATE TABLE IF NOT EXISTS outbox(event_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, payload TEXT NOT NULL);
        ''')
        with self.db:
            self.db.execute("UPDATE jobs SET state='paused' WHERE state IN ('running','awaiting_approval','queued')")
            self.db.execute("UPDATE jobs SET state='cancelled' WHERE state='cancelling'")

    def accept(self, identity, command):
        payload = json.dumps(seal(self.key, identity, command))
        with self.lock, self.db:
            return bool(self.db.execute('INSERT OR IGNORE INTO jobs VALUES(?,?,?,?)',
                (identity, payload, 'queued', time.time())).rowcount)

    def state(self, identity, state):
        with self.lock, self.db:
            self.db.execute('UPDATE jobs SET state=?,updated=? WHERE id=?', (state,time.time(),identity))

    def update(self, identity, command):
        payload=json.dumps(seal(self.key,identity,command))
        with self.lock,self.db:
            self.db.execute('UPDATE jobs SET payload=?,updated=? WHERE id=?',(payload,time.time(),identity))

    def close(self):
        with self.lock:self.db.close()

    def get(self, identity):
        with self.lock:
            row = self.db.execute('SELECT payload,state FROM jobs WHERE id=?',(identity,)).fetchone()
        return (unseal(self.key, identity, json.loads(row[0])), row[1]) if row else None

    def tasks(self):
        with self.lock:
            rows = self.db.execute('SELECT id FROM jobs ORDER BY updated DESC LIMIT 100').fetchall()
        return [(identity,*self.get(identity)) for (identity,) in rows]

    def event(self, identity, event_id, value):
        envelope = seal(self.key, event_id, value)
        with self.lock, self.db:
            self.db.execute('INSERT INTO outbox VALUES(?,?,?)',(event_id,identity,json.dumps(envelope)))

    def pending(self, held=()):
        # Held tasks are excluded in the query so they can't fill the batch window.
        where = f"WHERE job_id NOT IN ({','.join('?' * len(held))})" if held else ''
        with self.lock:
            rows = self.db.execute(f'SELECT job_id,event_id,payload FROM outbox {where} ORDER BY rowid LIMIT 20',
                                   tuple(held)).fetchall()
        return [dict(id=j,event_id=e,payload=json.loads(p)) for j,e,p in rows]

    def delivered(self, event_id):
        with self.lock, self.db:
            self.db.execute('DELETE FROM outbox WHERE event_id=?',(event_id,))
