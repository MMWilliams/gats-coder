"""Exact, cited local memory for the browser worker.

Sources are immutable observed incoming messages, not model-written summaries.
Facts keep literal values and their source quote. Distinct active values for a
key remain conflicts until an explicitly cited newer correction supersedes an
older fact. This validates provenance and literal support, not natural-language
entailment: the model still chooses the key and interprets the instruction.

All new tables are namespaced so the legacy runner's notes remain untouched.
No model, network, browser, task server or grading API is called here.
"""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3

from .extraction import PUNCTUATION_ROLES, VALUE_KINDS, describe_extraction


SOURCE_PREVIEW = 1600
VALUE_PREVIEW = 2000
QUOTE_PREVIEW = 1600
RESULT_BUDGET = 24000


def _now():
    return datetime.now(timezone.utc).isoformat()


def _text(value, name, maximum=12000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f'{name} must be nonempty text of at most {maximum} characters')
    return value


def _scope(site, task_id, handle=None):
    _text(site, 'site', 2048)
    if task_id is not None:
        _text(task_id, 'task_id', 256)
    if handle is not None:
        _text(handle, 'handle', 256)


def _key(value):
    return ' '.join(value.casefold().split())


def _identifier(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f'{name} must be a positive integer')
    return value


def _tokens(text):
    return set(re.findall(r'\w+', text.casefold(), re.UNICODE))


def _score(text, query):
    if not query.strip():
        return 1
    normalized = text.casefold()
    terms = _tokens(query)
    if not terms:
        return int(query.casefold() in normalized)
    found = terms & _tokens(text)
    return len(found) + (len(terms) if query.casefold().strip() in normalized else 0)


class MemoryStore:
    """SQLite memory with exact scope, provenance, and explicit corrections.

    ``retrieve(task_id=None)`` searches all tasks for the exact site and handle.
    Supplying ``task_id`` restricts returned facts/sources to that task. Its
    status may still identify a later explicit correction in the same site's
    contact history. Query matching is deterministic lexical ranking, not a
    semantic embedding service. Returned previews explicitly mark truncation;
    ``get_source`` returns the exact full source for a targeted reread.
    """

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS browser_memory_tasks (
                    id INTEGER PRIMARY KEY,
                    site TEXT NOT NULL, task_id TEXT NOT NULL,
                    state_json TEXT, at TEXT NOT NULL,
                    UNIQUE(site, task_id));
                CREATE TABLE IF NOT EXISTS browser_memory_sources (
                    id INTEGER PRIMARY KEY,
                    site TEXT NOT NULL, task_id TEXT NOT NULL, handle TEXT NOT NULL,
                    message_id TEXT NOT NULL, revision INTEGER NOT NULL,
                    text TEXT NOT NULL, sender TEXT NOT NULL,
                    position INTEGER NOT NULL, at TEXT NOT NULL,
                    UNIQUE(site, task_id, handle, message_id, text));
                CREATE INDEX IF NOT EXISTS browser_memory_sources_scope
                    ON browser_memory_sources(site, handle, task_id);
                CREATE TABLE IF NOT EXISTS browser_memory_facts (
                    id INTEGER PRIMARY KEY,
                    site TEXT NOT NULL, task_id TEXT NOT NULL, handle TEXT NOT NULL,
                    key TEXT NOT NULL, key_normalized TEXT NOT NULL,
                    value TEXT NOT NULL, source_id INTEGER NOT NULL,
                    source_quote TEXT NOT NULL, supersedes INTEGER,
                    at TEXT NOT NULL,
                    FOREIGN KEY(source_id) REFERENCES browser_memory_sources(id),
                    FOREIGN KEY(supersedes) REFERENCES browser_memory_facts(id));
                CREATE INDEX IF NOT EXISTS browser_memory_facts_scope
                    ON browser_memory_facts(site, handle, task_id);
                CREATE TABLE IF NOT EXISTS browser_memory_candidates (
                    id INTEGER PRIMARY KEY,
                    site TEXT NOT NULL, task_id TEXT NOT NULL, handle TEXT NOT NULL,
                    key TEXT NOT NULL, value TEXT NOT NULL, source_id INTEGER NOT NULL,
                    source_quote TEXT NOT NULL, supersedes INTEGER,
                    status TEXT NOT NULL CHECK(status IN ('pending','committed','cancelled')),
                    fact_id INTEGER, review_json TEXT, at TEXT NOT NULL, reviewed_at TEXT,
                    FOREIGN KEY(source_id) REFERENCES browser_memory_sources(id),
                    FOREIGN KEY(supersedes) REFERENCES browser_memory_facts(id),
                    FOREIGN KEY(fact_id) REFERENCES browser_memory_facts(id));
                CREATE INDEX IF NOT EXISTS browser_memory_candidates_scope
                    ON browser_memory_candidates(site, handle, task_id);
            ''')

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _task(db, site, task_id):
        db.execute('INSERT OR IGNORE INTO browser_memory_tasks(site,task_id,at) VALUES(?,?,?)',
                   (site, task_id, _now()))
        return db.execute('SELECT * FROM browser_memory_tasks WHERE site=? AND task_id=?',
                          (site, task_id)).fetchone()

    def observe_message(self, site, task_id, handle, message_id, text, sender='', position=0, outgoing=False):
        """Archive a rendered incoming message without replacing prior text.

        Re-observing any existing revision returns its original ID, position,
        timestamp and revision number. It cannot promote an old message.
        """
        _scope(site, task_id, handle)
        _text(task_id, 'task_id', 256)
        if isinstance(message_id, int) and not isinstance(message_id, bool):
            message_id = str(message_id)
        _text(message_id, 'message_id', 256)
        _text(text, 'source text')
        if not isinstance(sender, str) or len(sender) > 256:
            raise ValueError('sender must be text of at most 256 characters')
        if outgoing or sender.strip().casefold() in ('you', 'ledger', 'assistant'):
            raise ValueError('Only incoming human messages may be source evidence')
        if isinstance(position, bool) or not isinstance(position, int) or position < 0:
            raise ValueError('position must be a nonnegative message index')
        with self._db() as db:
            # Serialize read/insert so duplicate captures cannot create revisions.
            db.execute('BEGIN IMMEDIATE')
            self._task(db, site, task_id)
            scope = (site, task_id, handle, message_id)
            found = db.execute('SELECT * FROM browser_memory_sources WHERE '
                               'site=? AND task_id=? AND handle=? AND message_id=? AND text=?',
                               (*scope, text)).fetchone()
            if found:
                return dict(found)
            latest = db.execute('SELECT MAX(revision) FROM browser_memory_sources WHERE '
                                'site=? AND task_id=? AND handle=? AND message_id=?', scope).fetchone()[0]
            row = db.execute('INSERT INTO browser_memory_sources '
                             '(site,task_id,handle,message_id,revision,text,sender,position,at) '
                             'VALUES(?,?,?,?,?,?,?,?,?)',
                             (*scope, (latest or 0) + 1, text, sender, position, _now()))
            return dict(db.execute('SELECT * FROM browser_memory_sources WHERE id=?', (row.lastrowid,)).fetchone())

    def get_source(self, source_id, *, site, handle, task_id=None):
        """Return a full exact source only within the caller's requested scope."""
        _identifier(source_id, 'source_id')
        _scope(site, task_id, handle)
        with self._db() as db:
            row = db.execute('SELECT * FROM browser_memory_sources WHERE id=? AND site=? AND handle=?',
                             (source_id, site, handle)).fetchone()
            if row is None or task_id is not None and row['task_id'] != task_id:
                return None
            return dict(row)

    @staticmethod
    def _newer(db, new, old):
        if new['task_id'] != old['task_id']:
            # Explicit corrections across tasks use first-observed task order.
            # Mere rereads never change that order or implicitly supersede facts.
            tasks = {r['task_id']: r['id'] for r in db.execute(
                'SELECT id,task_id FROM browser_memory_tasks WHERE site=? AND task_id IN (?,?)',
                (new['site'], new['task_id'], old['task_id']))}
            return tasks[new['task_id']] > tasks[old['task_id']]
        if new['message_id'] == old['message_id']:
            return new['revision'] > old['revision']
        return new['position'] > old['position']

    @staticmethod
    def _fact_arguments(site, task_id, handle, key, value, source_id, source_quote, supersedes):
        _scope(site, task_id, handle)
        _text(task_id, 'task_id', 256)
        _text(key, 'fact key', 256)
        _text(value, 'fact value', 3000)
        _text(source_quote, 'source quote')
        _identifier(source_id, 'source_id')
        if supersedes is not None:
            _identifier(supersedes, 'supersedes')

    def _fact_source(self, db, site, task_id, handle, key, value, source_id, source_quote, supersedes):
        source = db.execute('SELECT * FROM browser_memory_sources WHERE id=?', (source_id,)).fetchone()
        if source is None or (source['site'], source['task_id'], source['handle']) != (site, task_id, handle):
            raise ValueError('Source citation does not exist in this exact site/task/contact scope')
        describe_extraction(source['text'], source_quote, value)
        if supersedes is not None:
            older = db.execute('SELECT * FROM browser_memory_facts WHERE id=?', (supersedes,)).fetchone()
            if older is None or (older['site'], older['handle'], older['key_normalized']) != (site, handle, _key(key)):
                raise ValueError('Superseded fact must have the same site, handle and key')
            old_source = db.execute('SELECT * FROM browser_memory_sources WHERE id=?', (older['source_id'],)).fetchone()
            if not self._newer(db, source, old_source):
                raise ValueError('A correction needs a newer source message or revision')
        return source

    def _remember_in_db(self, db, site, task_id, handle, key, value, source_id, source_quote, supersedes):
        source = self._fact_source(db, site, task_id, handle, key, value, source_id, source_quote, supersedes)
        found = db.execute('SELECT * FROM browser_memory_facts WHERE '
                           'site=? AND task_id=? AND handle=? AND key_normalized=? AND value=? '
                           'AND source_id=? AND source_quote=? AND supersedes IS ?',
                           (site, task_id, handle, _key(key), value, source_id, source_quote, supersedes)).fetchone()
        if found:
            return self._fact_dict(found, source)
        row = db.execute('INSERT INTO browser_memory_facts '
                         '(site,task_id,handle,key,key_normalized,value,source_id,source_quote,supersedes,at) '
                         'VALUES(?,?,?,?,?,?,?,?,?,?)',
                         (site, task_id, handle, key, _key(key), value, source_id, source_quote, supersedes, _now()))
        return self._fact_dict(db.execute('SELECT * FROM browser_memory_facts WHERE id=?', (row.lastrowid,)).fetchone(), source)

    def remember(self, site, task_id, handle, key, value, source_id, source_quote, supersedes=None):
        """Low-level immediate write retained for fixture and legacy callers.

        Model tools that promise pre-commit review use ``propose_fact`` then
        ``commit_fact`` instead. ``supersedes`` needs an earlier same-key fact
        and newer source; corrections remain model-authored interpretations.
        """
        self._fact_arguments(site, task_id, handle, key, value, source_id, source_quote, supersedes)
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            return self._remember_in_db(db, site, task_id, handle, key, value, source_id, source_quote, supersedes)

    @staticmethod
    def _candidate_scope(site, task_id, handle, candidate_id):
        _scope(site, task_id, handle)
        _text(task_id, 'task_id', 256)
        _identifier(candidate_id, 'candidate_id')

    @staticmethod
    def _candidate_row(db, site, task_id, handle, candidate_id):
        return db.execute('SELECT * FROM browser_memory_candidates WHERE '
                          'id=? AND site=? AND task_id=? AND handle=?',
                          (candidate_id, site, task_id, handle)).fetchone()

    @staticmethod
    def _candidate_dict(row, source):
        result = dict(row)
        result['candidate_id'] = result.pop('id')
        review_json = result.pop('review_json')
        result['review'] = json.loads(review_json) if review_json else None
        result['citation'] = {key: source[key] for key in ('id', 'site', 'task_id', 'handle', 'message_id', 'revision', 'position')}
        result['extraction'] = describe_extraction(source['text'], result['source_quote'], result['value'])
        return result

    def propose_fact(self, site, task_id, handle, key, value, source_id, source_quote, supersedes=None):
        """Persist a literal candidate, never a fact, for model-owned review.

        Identical pending proposals share an ID. The original candidate and
        quote remain immutable even if the model chooses a different final
        literal span at commit. No semantic boundary is chosen by this method.
        """
        self._fact_arguments(site, task_id, handle, key, value, source_id, source_quote, supersedes)
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            source = self._fact_source(db, site, task_id, handle, key, value, source_id, source_quote, supersedes)
            row = db.execute('SELECT * FROM browser_memory_candidates WHERE site=? AND task_id=? AND handle=? '
                             'AND key=? AND value=? AND source_id=? AND source_quote=? AND supersedes IS ? '
                             "AND status='pending' ORDER BY id LIMIT 1",
                             (site, task_id, handle, key, value, source_id, source_quote, supersedes)).fetchone()
            if row is None:
                inserted = db.execute('INSERT INTO browser_memory_candidates '
                    '(site,task_id,handle,key,value,source_id,source_quote,supersedes,status,at) '
                    "VALUES(?,?,?,?,?,?,?,?,'pending',?)",
                    (site, task_id, handle, key, value, source_id, source_quote, supersedes, _now()))
                row = self._candidate_row(db, site, task_id, handle, inserted.lastrowid)
            return self._candidate_dict(row, source)

    def get_candidate(self, site, task_id, handle, candidate_id):
        """Read pending or reviewed candidate history in one exact scope."""
        self._candidate_scope(site, task_id, handle, candidate_id)
        with self._db() as db:
            row = self._candidate_row(db, site, task_id, handle, candidate_id)
            if row is None:
                return None
            source = db.execute('SELECT * FROM browser_memory_sources WHERE id=?', (row['source_id'],)).fetchone()
            return self._candidate_dict(row, source)

    def commit_fact(self, site, task_id, handle, candidate_id, value, value_kind, punctuation_role, reason):
        """Atomically store the model's final exact value and its review.

        Classification/reason are model-authored metadata, not a correctness
        verdict. Both candidate and final value require literal support in the
        same original quote. Nothing trims punctuation or changes the value.
        """
        self._candidate_scope(site, task_id, handle, candidate_id)
        _text(value, 'fact value', 3000)
        _text(reason, 'review reason', 1000)
        if value_kind not in VALUE_KINDS or punctuation_role not in PUNCTUATION_ROLES:
            raise ValueError('Use a supported value_kind and punctuation_role')
        review = {'value': value, 'value_kind': value_kind, 'punctuation_role': punctuation_role,
                  'reason': reason, 'authored_by': 'model'}
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._candidate_row(db, site, task_id, handle, candidate_id)
            if row is None:
                raise ValueError('Candidate does not exist in this exact site/task/contact scope')
            if row['status'] == 'cancelled':
                raise ValueError('Cancelled candidates cannot be committed')
            if row['status'] == 'committed':
                if json.loads(row['review_json']) != review:
                    raise ValueError('A committed candidate cannot be changed')
                source = db.execute('SELECT * FROM browser_memory_sources WHERE id=?', (row['source_id'],)).fetchone()
                fact = self._fact_dict(db.execute('SELECT * FROM browser_memory_facts WHERE id=?', (row['fact_id'],)).fetchone(), source)
            else:
                fact = self._remember_in_db(db, site, task_id, handle, row['key'], value,
                                           row['source_id'], row['source_quote'], row['supersedes'])
                db.execute("UPDATE browser_memory_candidates SET status='committed',fact_id=?,review_json=?,reviewed_at=? WHERE id=?",
                           (fact['id'], json.dumps(review, ensure_ascii=False), _now(), candidate_id))
            fact['review'] = {'candidate_id': candidate_id, **review}
            return fact

    def cancel_fact(self, site, task_id, handle, candidate_id, reason):
        """Preserve an abandoned candidate and reason without storing a fact."""
        self._candidate_scope(site, task_id, handle, candidate_id)
        _text(reason, 'cancellation reason', 1000)
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._candidate_row(db, site, task_id, handle, candidate_id)
            if row is None:
                raise ValueError('Candidate does not exist in this exact site/task/contact scope')
            if row['status'] == 'committed':
                raise ValueError('A committed candidate cannot be cancelled')
            review = {'reason': reason, 'authored_by': 'model'}
            if row['status'] == 'cancelled' and json.loads(row['review_json']) != review:
                raise ValueError('A cancelled candidate cannot be changed')
            if row['status'] == 'pending':
                db.execute("UPDATE browser_memory_candidates SET status='cancelled',review_json=?,reviewed_at=? WHERE id=?",
                           (json.dumps(review, ensure_ascii=False), _now(), candidate_id))
                row = self._candidate_row(db, site, task_id, handle, candidate_id)
            source = db.execute('SELECT * FROM browser_memory_sources WHERE id=?', (row['source_id'],)).fetchone()
            return self._candidate_dict(row, source)

    @staticmethod
    def _fact_dict(fact, source):
        result = dict(fact)
        result.pop('key_normalized', None)
        result['citation'] = {key: source[key] for key in ('id', 'site', 'task_id', 'handle', 'message_id', 'revision', 'position')}
        result['extraction'] = describe_extraction(source['text'], result['source_quote'], result['value'])
        return result

    def retrieve(self, site, handle, query='', task_id=None, limit=10):
        """Rank scoped evidence by lexical relevance, then source order.

        Counts are independent caps for facts and sources; output text is also
        bounded. ``truncated`` and individual preview flags make omitted data
        explicit. All candidate records are searched before result limiting, so
        an older relevant message is not hidden by recent unrelated messages.
        """
        _scope(site, task_id, handle)
        if not isinstance(query, str) or len(query) > 2000:
            raise ValueError('query must be text of at most 2000 characters')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise ValueError('limit must be an integer between 1 and 20')
        with self._db() as db:
            sources = [dict(r) for r in db.execute('SELECT * FROM browser_memory_sources WHERE site=? AND handle=?', (site, handle))]
            facts = [dict(r) for r in db.execute('SELECT * FROM browser_memory_facts WHERE site=? AND handle=?', (site, handle))]
            # Reviews are metadata from explicit model commits, never inferred
            # for legacy facts. A fact may be cited by several reviewed proposals;
            # retain the first review here and all candidates in their own table.
            reviews = {}
            for row in db.execute("SELECT id,fact_id,review_json FROM browser_memory_candidates "
                                  "WHERE site=? AND handle=? AND status='committed' ORDER BY id", (site, handle)):
                reviews.setdefault(row['fact_id'], {'candidate_id': row['id'], **json.loads(row['review_json'])})
            task_order = {r['task_id']: r['id'] for r in db.execute('SELECT id,task_id FROM browser_memory_tasks WHERE site=?', (site,))}
        by_id = {s['id']: s for s in sources}
        latest = {}
        for row in sources:
            identity = (row['task_id'], row['message_id'])
            latest[identity] = max(latest.get(identity, 0), row['revision'])
        superseded = {f['supersedes'] for f in facts if f['supersedes'] is not None}
        active_values = defaultdict(set)
        active_ids = defaultdict(list)
        for row in facts:
            cited = by_id[row['source_id']]
            if row['id'] in superseded:
                row['status'] = 'superseded'
            elif cited['revision'] < latest[(cited['task_id'], cited['message_id'])]:
                row['status'] = 'source_changed'
            else:
                row['status'] = 'active'
                # An explicit task filter is a data boundary, including conflict
                # metadata. Do not leak another task's values through this path.
                if task_id is None or row['task_id'] == task_id:
                    active_values[row['key_normalized']].add(row['value'])
                    active_ids[row['key_normalized']].append(row['id'])
        conflicts = []
        for key in sorted(active_values):
            if len(active_values[key]) > 1:
                conflicts.append({'key': key, 'values': sorted(active_values[key]), 'fact_ids': sorted(active_ids[key]),
                                  'resolution_required': True})
        conflict_keys = {c['key'] for c in conflicts}
        for row in facts:
            if row['status'] == 'active' and row['key_normalized'] in conflict_keys:
                row['status'] = 'conflict'
        def chronology(source):
            return (task_order[source['task_id']], source['position'], source['revision'], source['id'])
        fact_matches = []
        source_matches = []
        for row in facts:
            if task_id is not None and row['task_id'] != task_id:
                continue
            # A shared long source quote may support many independent facts.
            # Matching the requested key/value must outrank incidental words in
            # that common quote; creation order is only a tie breaker.
            score = (4 * _score(row['key'], query) + 2 * _score(row['value'], query)
                     + _score(row['source_quote'], query))
            if score:
                fact_matches.append((score, row))
        for row in sources:
            if task_id is not None and row['task_id'] != task_id:
                continue
            score = _score(row['text'], query)
            if score:
                source_matches.append((score, row))
        fact_matches.sort(key=lambda pair: (pair[0], pair[1]['status'] in ('active', 'conflict'),
                                            chronology(by_id[pair[1]['source_id']]), pair[1]['id']), reverse=True)
        source_matches.sort(key=lambda pair: (pair[0], chronology(pair[1])), reverse=True)
        returned_facts = []
        returned_sources = []
        truncated = len(fact_matches) > limit or len(source_matches) > limit
        remaining = RESULT_BUDGET
        for category, matches in (('facts', fact_matches[:limit]), ('sources', source_matches[:limit])):
            for _, row in matches:
                if category == 'facts':
                    item = self._fact_dict(row, by_id[row['source_id']])
                    if row['id'] in reviews:
                        item['review'] = reviews[row['id']]
                    previews = [('value', VALUE_PREVIEW), ('source_quote', QUOTE_PREVIEW)]
                else:
                    item = dict(row)
                    item['status'] = 'older_revision' if row['revision'] < latest[(row['task_id'], row['message_id'])] else 'current_revision'
                    previews = [('text', SOURCE_PREVIEW)]
                for field, cap in previews:
                    item[field + '_truncated'] = len(item[field]) > cap
                    item[field + '_length'] = len(item[field])
                    if item[field + '_truncated']:
                        item[field] = item[field][:cap]
                        truncated = True
                size = len(json.dumps(item, ensure_ascii=False))
                if size > remaining:
                    truncated = True
                    continue
                remaining -= size
                (returned_facts if category == 'facts' else returned_sources).append(item)
        # Conflict values are exact, potentially long, so report only conflicts
        # represented by returned facts and use the same explicit output budget.
        represented_keys = {_key(f['key']) for f in returned_facts}
        returned_conflicts = []
        for conflict in conflicts:
            if conflict['key'] not in represented_keys:
                continue
            size = len(json.dumps(conflict, ensure_ascii=False))
            if size <= remaining:
                returned_conflicts.append(conflict)
                remaining -= size
            else:
                truncated = True
        return {'site': site, 'handle': handle, 'task_id': task_id, 'query': query,
                'facts': returned_facts, 'sources': returned_sources, 'conflicts': returned_conflicts,
                'truncated': truncated, 'totals': {'facts': len(fact_matches), 'sources': len(source_matches)}}

    @staticmethod
    def _encode_task_state(state):
        if not isinstance(state, dict):
            raise ValueError('Task state must be an object')
        try:
            encoded = json.dumps(state, ensure_ascii=False, allow_nan=False)
        except (ValueError, TypeError) as exc:
            raise ValueError('Task state must be valid JSON') from exc
        if len(encoded) > 100000:
            raise ValueError('Task state is too large')
        return encoded

    def save_task(self, site, task_id, state):
        """Replace checkpoint state while preserving a model-owned task note.

        ``model_task_note`` is reserved for ``write_task_note``. Loading then
        resaving the identical note is supported, but checkpoints cannot forge
        its attribution or silently overwrite it. Notes never become facts.
        """
        _scope(site, task_id)
        _text(task_id, 'task_id', 256)
        self._encode_task_state(state)
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._task(db, site, task_id)
            previous = json.loads(row['state_json']) if row['state_json'] is not None else {}
            note = previous.get('model_task_note')
            if 'model_task_note' in state and (note is None or state['model_task_note'] != note):
                raise ValueError('model_task_note is reserved; use write_task_note to update it')
            checkpoint = dict(state)
            if note is not None:
                checkpoint['model_task_note'] = note
            encoded = self._encode_task_state(checkpoint)
            db.execute('UPDATE browser_memory_tasks SET state_json=?, at=? WHERE site=? AND task_id=?',
                       (encoded, _now(), site, task_id))

    def write_task_note(self, site, task_id, note):
        """Replace the model's unverified notebook for this exact site/task.

        This is self-authored progress, such as a receipt ID or an unresolved
        action, not cited customer evidence or proof of task completion. It has
        no effect on facts, source archives, candidates, browser actions, or
        completion. Existing checkpoint fields are merged atomically.
        """
        _scope(site, task_id)
        _text(task_id, 'task_id', 256)
        _text(note, 'task note', 10000)
        record = {'site': site, 'task_id': task_id, 'text': note,
                  'authored_by': 'model', 'verified': False, 'at': _now()}
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._task(db, site, task_id)
            checkpoint = json.loads(row['state_json']) if row['state_json'] is not None else {}
            checkpoint['model_task_note'] = record
            encoded = self._encode_task_state(checkpoint)
            db.execute('UPDATE browser_memory_tasks SET state_json=?, at=? WHERE site=? AND task_id=?',
                       (encoded, _now(), site, task_id))
        return record

    def read_task_note(self, site, task_id):
        """Read only this task's explicit model note, or None if absent."""
        state = self.load_task(site, task_id)
        return state.get('model_task_note') if state is not None else None

    def load_task(self, site, task_id):
        _scope(site, task_id)
        _text(task_id, 'task_id', 256)
        with self._db() as db:
            row = db.execute('SELECT state_json FROM browser_memory_tasks WHERE site=? AND task_id=?',
                             (site, task_id)).fetchone()
        return json.loads(row['state_json']) if row and row['state_json'] is not None else None
