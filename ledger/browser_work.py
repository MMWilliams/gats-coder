"""Model-managed local work records with literal browser-source provenance.

This module cannot browse, choose records, infer progress or verify task success.
The caller registers only actual redacted UI text shown to the browser model.
Uncited observations are held briefly in memory; explicit model writes persist
their selected sources. A stored claim remains an unverified model claim.
"""
from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
from urllib.parse import urlsplit
import uuid

from .browser_context import CANONICAL_NATIVE_VERSION, canonical_native_observation


STATUSES = ('pending', 'in_progress', 'done', 'blocked', 'uncertain')
MAX_OBSERVATIONS = 256
MAX_SOURCE_CHARS = 20000
MAX_RECORD_CHARS = 8000
MAX_SCOPE_CHARS = 20000000
MAX_RECORDS = 2000
READ_CHARS = 16000
CHECKPOINT_RECORD_CHARS = 12000
CHECKPOINT_SOURCE_CHARS = 48000
CHECKPOINT_TOTAL_CHARS = 60000
RAW_SOURCE_VERSION = 'raw-v1'
_PATH_LOCKS = {}
_PATH_LOCKS_GUARD = threading.Lock()
_SCHEMA = '''
    CREATE TABLE IF NOT EXISTS work_scopes(scope TEXT PRIMARY KEY, origin_policy TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS work_sources(
        source_id TEXT PRIMARY KEY,scope TEXT NOT NULL,payload TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS work_sources_scope ON work_sources(scope);
    CREATE TABLE IF NOT EXISTS work_records(
        scope TEXT NOT NULL,key TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(scope,key));
    CREATE TABLE IF NOT EXISTS work_revisions(
        id INTEGER PRIMARY KEY,scope TEXT NOT NULL,key TEXT NOT NULL,payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS work_checkpoints(
        checkpoint_id TEXT PRIMARY KEY,scope TEXT NOT NULL,payload TEXT NOT NULL);
'''


def _object(properties, required=()):
    return {'type': 'object', 'properties': properties, 'required': list(required),
            'additionalProperties': False}


def _string(maximum, minimum=1):
    return {'type': 'string', 'minLength': minimum, 'maxLength': maximum}


_CITATION = _object({'source_id': _string(128), 'quote': _string(MAX_SOURCE_CHARS)},
                    ('source_id', 'quote'))
_FIELD = _object({'name': _string(128), 'value': _string(2000),
                  'source_id': _string(128), 'quote': _string(MAX_SOURCE_CHARS)},
                 ('name', 'value', 'source_id'))
_RECORD = _object({'key': _string(256), 'note': _string(4000, 0),
                   'status': {'type': 'string', 'enum': list(STATUSES)},
                   'fields': {'type': 'array', 'items': _FIELD, 'maxItems': 20},
                   'evidence': {'type': 'array', 'items': _CITATION, 'maxItems': 20}},
                  ('key', 'note', 'status', 'fields', 'evidence'))


def _tool(name, description, properties, required=()):
    return {'type': 'function', 'function': {'name': name, 'description': description,
            'parameters': _object(properties, required)}}


WORK_TOOLS = [
    _tool('work_store', 'Persist up to 20 model-chosen work records atomically. Choose keys, '
          'notes and status yourself. Each supplied field value must occur exactly in its '
          'real UI source ID. quote is optional for fields: omit it to cite your exact '
          'literal value, or supply a longer exact raw/historical-view quote containing '
          'the value. Store separate observed values separately; do not join source cells '
          'into an invented quote. Fields merge by name; an empty fields array '
          'preserves earlier fields and their evidence. Status is YOUR unverified claim, '
          'never task verification. done requires explicit cited UI evidence. No browser '
          'action is performed and no missing items are discovered for you.',
          {'records': {'type': 'array', 'items': _RECORD, 'minItems': 1, 'maxItems': 20}},
          ('records',)),
    _tool('work_read', 'Read your own local model-written records, with exact fields and '
          'citations. Filter by exact key, status or text query; use next_offset for further '
          'pages. Status counts describe your claims, not independent completion. Historical '
          'element references must not be used as current browser targets. Optional '
          'checkpoint_id reads the exact selected historical record revisions for bounded '
          'checkpoint readback, even if current records were updated. Omit it for current records.',
          {'key': _string(256), 'query': _string(256, 0),
           'checkpoint_id': _string(128),
           'status': {'type': 'string', 'enum': list(STATUSES)},
           'offset': {'type': 'integer', 'minimum': 0},
           'limit': {'type': 'integer', 'minimum': 1, 'maximum': 20}}),
    _tool('work_checkpoints', 'List existing checkpoint IDs in this task scope, newest first. '
          'This returns reference metadata only, not records, summaries or task progress. '
          'Use next_offset for older IDs. A task scope is not a checkpoint ID. Choose an '
          'exact returned ID yourself when requesting historical work_read; omit '
          'checkpoint_id for current records. Listing does not create or commit a checkpoint.',
          {'offset': {'type': 'integer', 'minimum': 0},
           'limit': {'type': 'integer', 'minimum': 1, 'maximum': 20}}),
    _tool('work_source', 'Read an exact recent registered or saved historical UI observation. '
          'This retrieves saved source text, not a fresh page. Take a current browser '
          'snapshot before using any element references. Long sources are paged; use '
          'next_offset to read the exact remaining text. view defaults to raw; canonical '
          'retrieves the versioned historical view with stale control references removed. '
          'Optional checkpoint_id reads an explicitly selected pinned raw source from that '
          'checkpoint. Use raw and read every page for that selected source; canonical '
          'does not satisfy raw checkpoint readback.',
          {'source_id': _string(128), 'view': {'type': 'string', 'enum': ['raw', 'canonical']},
           'checkpoint_id': _string(128),
           'offset': {'type': 'integer', 'minimum': 0},
           'limit': {'type': 'integer', 'minimum': 1, 'maximum': 12000}},
          ('source_id',)),
    _tool('work_checkpoint', 'Explicitly persist YOUR concise progress summary and next step '
          'before retiring old conversation context. Choose source_ids to preserve exact '
          'registered observations without transcribing facts, or first store chosen facts '
          'and work items with work_store. source_ids is your ordered selection of up to20 '
          'real source IDs. No facts or progress are inferred. record_keys is your ordered selection of up to20 '
          'existing source-backed records, with small enough combined data to read back. '
          'Managed browser observations require a nonempty source or record selection. After retirement '
          'you must explicitly retrieve ALL selected records with work_read and ALL pages '
          'of selected raw sources with work_source before browser actions '
          'resume. Empty/omitted keys are only for no-UI planning or primitive clients. '
          'Call this alone, without other tool calls in the same '
          'turn. The receipt preserves your unverified summary; work_read/work_source can '
          'retrieve exact saved fields afterward. This does not verify or finish the task.',
          {'summary': _string(10000), 'next_step': _string(2000),
           'record_keys': {'type': 'array', 'items': _string(256), 'maxItems': 20,
                           'uniqueItems': True},
           'source_ids': {'type': 'array', 'items': _string(128), 'maxItems': 20,
                          'uniqueItems': True}}, ('summary', 'next_step')),
]
WORK_TOOL_NAMES = frozenset(tool['function']['name'] for tool in WORK_TOOLS)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


class WorkReferenceError(ValueError):
    """A deterministic local reference error, without echoing submitted values."""
    deterministic = True
    parameter = 'checkpoint_id'
    reference_kind = 'checkpoint'

    def __init__(self, code):
        recovery = {
            'scope_is_not_checkpoint': 'A task scope is not a checkpoint ID. Omit checkpoint_id '
                'for current records, or use work_checkpoints to inspect existing IDs. '
                'Only an explicit work_checkpoint creates a new checkpoint.',
            'checkpoint_unavailable': 'Checkpoint is unavailable in this task scope. '
                'Omit checkpoint_id for current records, or use work_checkpoints to inspect existing IDs.',
            'checkpoint_not_offered': 'This checkpoint ID is outside the current reference contract. '
                'Use work_checkpoints with offset/limit to inspect another page of IDs, '
                'or omit checkpoint_id for current records.'}
        if code not in recovery:
            raise ValueError('Unknown work reference error code')
        self.code = code
        self.details = {'kind': 'work_reference_error', 'code': code,
                        'parameter': self.parameter, 'reference_kind': self.reference_kind,
                        'recovery': recovery[code]}
        super().__init__(_json(self.details))


def record_digest(record):
    return hashlib.sha256(_json(record).encode('utf-8')).hexdigest()


def _result_size(value):
    # This conservative bound also covers ordinary JSON separators and escaped
    # Unicode, so callers need not silently truncate a successful tool receipt.
    return len(json.dumps(value, ensure_ascii=True, allow_nan=False))


def _text(value, name, maximum, *, empty=False):
    if not isinstance(value, str) or len(value) > maximum or (not empty and not value.strip()):
        raise ValueError(f'{name} must be text of at most {maximum} characters')
    return value


def _keys(value, expected, name, *, required=None):
    if not isinstance(value, dict) or set(value) - set(expected) or set(required or ()) - set(value):
        raise ValueError(f'Invalid {name} fields')


@contextmanager
def _validation_location(location, key, item, *, field=False):
    """Locate an invalid model citation without echoing source values or quotes.

    The caller has already run the credential privacy check on the entire batch.
    Diagnostics suggest an evidence operation, never a corrected fact or source.
    """
    try:
        yield
    except ValueError as exc:
        detail = {'kind': 'work_validation_error', 'location': location,
                  'record_key': key, 'message': str(exc),
                  'recovery': 'Read work_source for the cited source_id and copy exact '
                              'raw or canonical text. For a field, quote may be omitted '
                              'only when its literal value occurs exactly. Do not invent '
                              'summaries or join cells. Checkpoint your own progress if needed.'}
        if isinstance(item, dict):
            if isinstance(item.get('source_id'), str) and len(item['source_id']) <= 128:
                detail['source_id'] = item['source_id']
            if field and isinstance(item.get('name'), str) and len(item['name']) <= 128:
                detail['field_name'] = item['name']
        raise ValueError(_json(detail)) from None


def _canonical_view(text):
    canonical = canonical_native_observation(text)
    if canonical is None:
        return None
    return {'version': CANONICAL_NATIVE_VERSION, 'text': canonical,
            'sha256': hashlib.sha256(canonical.encode('utf-8')).hexdigest()}


def _origin(value):
    _text(value, 'origin', 512)
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or
                parsed.username is not None or parsed.password is not None or
                parsed.path not in ('', '/') or parsed.query or parsed.fragment or
                any(char.isspace() or ord(char) < 32 for char in value)):
            raise ValueError()
        host = parsed.hostname.lower()
        port = parsed.port
        if port is not None and port < 1:
            raise ValueError()
        if ':' in host:
            host = '['+host+']'
        if port is not None and port != (443 if parsed.scheme == 'https' else 80):
            host += ':'+str(port)
        return parsed.scheme+'://'+host
    except ValueError:
        raise ValueError('Observation origin must be an HTTP(S) origin without credentials or a path') from None


class WorkNotebook:
    def __init__(self, path, scope, *, redact=None, allowed_origins=None):
        self.path = Path(path).resolve()
        self.scope = _text(scope, 'scope', 256)
        self.redact = redact or (lambda text: text)
        if allowed_origins is not None and (isinstance(allowed_origins, (str, bytes)) or
                                            not isinstance(allowed_origins, (list, tuple, set, frozenset))):
            raise ValueError('allowed_origins must be a collection of origins or None')
        self.allowed_origins = None if allowed_origins is None else frozenset(_origin(x) for x in allowed_origins)
        self._lock = threading.RLock()
        self._observations = OrderedDict()
        self._last_checkpoint = None
        self._checkpoint_budget_chars = CHECKPOINT_TOTAL_CHARS
        # Set by the host for a forced (provider-pressure) checkpoint.
        self.prefer_records = False
        self._closed = False
        self._private(self.scope)
        self._origin_policy = _json(None if self.allowed_origins is None else sorted(self.allowed_origins))
        with _PATH_LOCKS_GUARD:
            self._path_lock = _PATH_LOCKS.setdefault(self.path, threading.RLock())
        # Merely starting a browser or observing uncited UI must not create a
        # browsing archive, directory or origin-policy row. Existing scopes are
        # checked read-only; a new scope is persisted only by an explicit write.
        if self.path.exists():
            with self._db():
                pass

    @contextmanager
    def _db(self, *, write=False):
        self._open()
        with self._path_lock:
            existed = self.path.exists()
            db = sqlite3.connect(self.path if existed else ':memory:', timeout=10)
            try:
                if not existed or write:
                    db.executescript(_SCHEMA)
                with db:
                    if write:
                        db.execute('BEGIN IMMEDIATE')
                    existing = db.execute('SELECT origin_policy FROM work_scopes WHERE scope=?',
                                          (self.scope,)).fetchone()
                    if existing and existing[0] != self._origin_policy:
                        raise ValueError('Stored scope origin policy differs from the requested origin policy')
                    if write:
                        db.execute('INSERT OR IGNORE INTO work_scopes(scope,origin_policy) VALUES(?,?)',
                                   (self.scope, self._origin_policy))
                    yield db
                if write and not existed:
                    # The entire first write has already validated/committed in
                    # memory. Reserve a new path exclusively rather than ever
                    # overwriting another process's newly created notebook.
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        with self.path.open('xb'):
                            pass
                    except FileExistsError:
                        raise ValueError('Work storage appeared during the first write; retry the explicit write') from None
                    persisted = sqlite3.connect(self.path, timeout=10)
                    try:
                        db.backup(persisted)
                    finally:
                        persisted.close()
            finally:
                db.close()

    def _open(self):
        if self._closed:
            raise ValueError('Work notebook is closed')

    def _private(self, value):
        if isinstance(value, str):
            if self.redact(value) != value:
                raise ValueError('A private credential value cannot be stored or returned by the work notebook')
        elif isinstance(value, dict):
            for key, item in value.items():
                self._private(key); self._private(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                self._private(item)

    def _allowed(self, origin):
        if self.allowed_origins is not None and origin not in self.allowed_origins:
            raise ValueError('Observation origin is outside this notebook scope policy')

    def observe(self, text, tool_name, origin):
        """Caller-only registration of exact redacted, model-visible browser UI."""
        with self._lock:
            self._open()
            _text(text, 'UI source text', MAX_SOURCE_CHARS)
            _text(tool_name, 'tool_name', 128)
            origin = _origin(origin)
            self._allowed(origin)
            self._private((text, tool_name, origin))
            source_id = 'ui-'+uuid.uuid4().hex
            source = {'source_id': source_id, 'scope': self.scope, 'origin': origin,
                      'tool_name': tool_name, 'text': text,
                      'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
                      'observed_at': datetime.now(timezone.utc).isoformat()}
            canonical = _canonical_view(text)
            if canonical is not None:
                self._private(canonical)
                source['canonical'] = canonical
            self._observations[source_id] = source
            while len(self._observations) > MAX_OBSERVATIONS:
                self._observations.popitem(last=False)
            return source_id

    def set_checkpoint_budget(self, context_chars):
        """Host-only context headroom; never a model-supplied budget override."""
        if type(context_chars) is not int or context_chars < 2000:
            raise ValueError('Checkpoint context budget must be an integer of at least2000 characters')
        with self._lock:
            self._open()
            self._checkpoint_budget_chars = min(CHECKPOINT_TOTAL_CHARS, context_chars // 2)

    def cap_checkpoint_budget(self, chars):
        """Host-only tighter readback cap for the next checkpoint, from the provider budget."""
        if type(chars) is not int or chars < 0:
            raise ValueError('Checkpoint readback cap must be a nonnegative integer')
        with self._lock:
            self._open()
            self._checkpoint_budget_chars = min(self._checkpoint_budget_chars, chars)

    def _source(self, source_id, db, *, persisted=False):
        _text(source_id, 'source_id', 128)
        source = None if persisted else self._observations.get(source_id)
        cached = source is not None
        if source is None:
            row = db.execute('SELECT payload FROM work_sources WHERE source_id=? AND scope=?',
                             (source_id, self.scope)).fetchone()
            source = json.loads(row[0]) if row else None
        if (not isinstance(source, dict) or source.get('scope') != self.scope
                or source.get('source_id') != source_id):
            raise ValueError('UI source is unavailable in this task scope; observe the page again')
        self._private(source)
        self._allowed(_origin(source.get('origin')))
        _text(source.get('tool_name'), 'stored source tool_name', 128)
        _text(source.get('observed_at'), 'stored source observed_at', 128)
        _text(source.get('text'), 'stored UI source text', MAX_SOURCE_CHARS)
        if hashlib.sha256(source['text'].encode('utf-8')).hexdigest() != source.get('sha256'):
            raise ValueError('Stored UI source integrity check failed')
        canonical = _canonical_view(source['text'])
        self._private(canonical)
        if 'canonical' in source and source['canonical'] != canonical:
            raise ValueError('Stored canonical UI source integrity check failed')
        if canonical is not None and 'canonical' not in source:
            # Older notebooks retain the same immutable raw source. Derive the
            # identified view in memory; a read never updates persistent data.
            source = {**source, 'canonical': canonical}
        if cached:
            existing = db.execute('SELECT scope FROM work_sources WHERE source_id=?', (source_id,)).fetchone()
            if existing:
                if existing[0] != self.scope:
                    raise ValueError('Selected UI source is unavailable in this task scope')
                archived = self._source(source_id, db, persisted=True)
                if record_digest(source) != record_digest(archived):
                    raise ValueError('Registered and archived source provenance integrity check failed')
        return source

    def _citation(self, value, db, *, persisted=False):
        _keys(value, ('source_id', 'quote'), 'citation', required=('source_id', 'quote'))
        quote = _text(value['quote'], 'source quote', MAX_SOURCE_CHARS)
        source = self._source(value['source_id'], db, persisted=persisted)
        citation = {'source_id': source['source_id'], 'quote': quote}
        if quote in source['text']:
            return citation, source
        canonical = source.get('canonical')
        if canonical is not None and quote in canonical['text']:
            return {**citation, 'view': 'canonical',
                    'canonical_version': canonical['version'],
                    'source_sha256': source['sha256'],
                    'view_sha256': canonical['sha256']}, source
        raise ValueError('Source quote must occur exactly in the cited raw or canonical UI source')

    def _budget(self, db):
        total = sum(db.execute('SELECT COALESCE(SUM(LENGTH(payload)),0) FROM '+table+' WHERE scope=?',
                               (self.scope,)).fetchone()[0]
                    for table in ('work_sources', 'work_records', 'work_revisions', 'work_checkpoints'))
        if total > MAX_SCOPE_CHARS:
            raise ValueError('Work notebook scope storage budget exceeded')
        if db.execute('SELECT COUNT(*) FROM work_records WHERE scope=?', (self.scope,)).fetchone()[0] > MAX_RECORDS:
            raise ValueError('Work notebook record limit reached')

    def store(self, records):
        if not isinstance(records, list) or not 1 <= len(records) <= 20:
            raise ValueError('Provide between 1 and 20 work records')
        with self._lock, self._db(write=True) as db:
            self._private(records)
            seen, result, sources = set(), [], {}
            for record_index, value in enumerate(records):
                _keys(value, ('key', 'note', 'status', 'fields', 'evidence'), 'record',
                      required=('key', 'note', 'status', 'fields', 'evidence'))
                key = _text(value['key'], 'record key', 256)
                if key in seen:
                    raise ValueError('Duplicate work keys in one batch are ambiguous')
                seen.add(key)
                note = _text(value['note'], 'record note', 4000, empty=True)
                status = value['status']
                if status not in STATUSES:
                    raise ValueError('Choose a declared work status')
                if not isinstance(value['fields'], list) or len(value['fields']) > 20:
                    raise ValueError('Work fields must be an array of at most 20 fields')
                if not isinstance(value['evidence'], list) or len(value['evidence']) > 20:
                    raise ValueError('Work evidence must be an array of at most 20 citations')
                prior = db.execute('SELECT payload FROM work_records WHERE scope=? AND key=?',
                                   (self.scope, key)).fetchone()
                old = json.loads(prior[0]) if prior else {}
                fields, field_evidence = deepcopy(old.get('fields', {})), deepcopy(old.get('field_evidence', {}))
                field_names = set()
                for field_index, field in enumerate(value['fields']):
                    with _validation_location(f'records[{record_index}].fields[{field_index}]',
                                              key, field, field=True):
                        _keys(field, ('name', 'value', 'source_id', 'quote'), 'work field',
                              required=('name', 'value', 'source_id'))
                        name = _text(field['name'], 'field name', 128)
                        if name in field_names:
                            raise ValueError('Duplicate field names in one record are ambiguous')
                        field_names.add(name)
                        literal = _text(field['value'], 'field value', 2000)
                        citation, source = self._citation({
                            'source_id': field['source_id'], 'quote': field.get('quote', literal)}, db)
                        if literal not in citation['quote']:
                            raise ValueError('Field value must occur exactly in its cited source quote')
                        fields[name], field_evidence[name] = literal, citation
                        sources[source['source_id']] = source
                evidence = []
                for evidence_index, item in enumerate(value['evidence']):
                    with _validation_location(f'records[{record_index}].evidence[{evidence_index}]',
                                              key, item):
                        citation, source = self._citation(item, db)
                        evidence.append(citation); sources[source['source_id']] = source
                if status == 'done' and not evidence:
                    raise ValueError('A done claim requires explicit cited UI evidence; it remains unverified')
                record = {'key': key, 'scope': self.scope, 'note': note, 'status': status,
                          'fields': fields, 'field_evidence': field_evidence, 'evidence': evidence,
                          'revision': old.get('revision', 0)+1, 'authored_by': 'model', 'verified': False}
                payload = _json(record)
                if _result_size(record) > MAX_RECORD_CHARS:
                    raise ValueError('Work record is too large; choose concise notes and exact shorter quotes')
                db.execute('INSERT INTO work_records(scope,key,payload) VALUES(?,?,?) '
                           'ON CONFLICT(scope,key) DO UPDATE SET payload=excluded.payload', (self.scope, key, payload))
                db.execute('INSERT INTO work_revisions(scope,key,payload) VALUES(?,?,?)', (self.scope, key, payload))
                result.append(record)
            for source in sources.values():
                db.execute('INSERT OR IGNORE INTO work_sources(source_id,scope,payload) VALUES(?,?,?)',
                           (source['source_id'], self.scope, _json(source)))
            # Validate the assembled records against the transaction's archive,
            # including fields inherited by a note/status-only update. Fresh
            # cited sources are now present; any failure rolls back the entire
            # batch rather than publishing records with broken provenance.
            for record in result:
                self._record_sources(record, db)
            self._budget(db)
            response = {'records': result, 'authored_by': 'model', 'verified': False}
            if _result_size(response) > READ_CHARS:
                raise ValueError('Work batch receipt is too large; use smaller record batches')
            return response

    def read(self, *, key=None, query='', status=None, offset=0, limit=20, checkpoint_id=None):
        if key is not None:
            _text(key, 'record key', 256)
        _text(query, 'query', 256, empty=True)
        if status is not None and status not in STATUSES:
            raise ValueError('Choose a declared work status')
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError('Use a nonnegative offset and a limit from 1 to 20')
        with self._lock, self._db() as db:
            view = {}
            if checkpoint_id is None:
                records = [json.loads(row[0]) for row in db.execute(
                    'SELECT payload FROM work_records WHERE scope=? ORDER BY key', (self.scope,))]
            else:
                records = self._checkpoint_records(checkpoint_id, db)
                view = {'view': 'checkpoint', 'checkpoint_id': checkpoint_id,
                        'warning': 'Historical checkpoint revisions, not current records or browser state. '
                                   'Later explicit instructions still govern. Omit checkpoint_id for current records.'}
            self._private(records)
            counts = {item: sum(record['status'] == item for record in records) for item in STATUSES}
            selected = [record for record in records if (key is None or record['key'] == key)
                        and (status is None or record['status'] == status)
                        and (not query or query.casefold() in _json(record).casefold())]
            page = []
            for record in selected[offset:offset+limit]:
                self._record_sources(record, db)
                candidate = page+[record]
                response = {**view, 'records': candidate, 'total': len(selected), 'offset': offset,
                            'next_offset': offset+len(candidate),
                            'has_more': offset+len(candidate) < len(selected),
                            'status_counts': counts, 'authored_by': 'model', 'verified': False}
                if _result_size(response) > READ_CHARS:
                    break
                page = candidate
            following = offset+len(page)
            return {**view, 'records': page, 'total': len(selected), 'offset': offset,
                    'next_offset': following, 'has_more': following < len(selected),
                    'status_counts': counts, 'authored_by': 'model', 'verified': False}

    def _checkpoint_receipt(self, checkpoint_id, db):
        _text(checkpoint_id, 'checkpoint_id', 128)
        self._private(checkpoint_id)
        if checkpoint_id == self.scope:
            raise WorkReferenceError('scope_is_not_checkpoint')
        row = db.execute('SELECT payload FROM work_checkpoints WHERE checkpoint_id=? AND scope=?',
                         (checkpoint_id, self.scope)).fetchone()
        if row is None:
            raise WorkReferenceError('checkpoint_unavailable')
        receipt = json.loads(row[0])
        self._checkpoint_manifest(receipt, checkpoint_id)
        return receipt

    def _checkpoint_records(self, checkpoint_id, db):
        receipt = self._checkpoint_receipt(checkpoint_id, db)
        keys, pins = self._checkpoint_manifest(receipt, checkpoint_id)
        records = []
        for key, pin in zip(keys, pins):
            revisions = [json.loads(row[0]) for row in db.execute(
                'SELECT payload FROM work_revisions WHERE scope=? AND key=?', (self.scope, key))]
            if any(not isinstance(record, dict) for record in revisions):
                raise ValueError('Checkpoint revision integrity check failed')
            matching = [record for record in revisions if record.get('revision') == pin['revision']]
            if (len(matching) != 1 or matching[0].get('key') != key
                    or record_digest(matching[0]) != pin['sha256']):
                raise ValueError('Checkpoint revision hash integrity check failed')
            self._record_sources(matching[0], db, required=True)
            records.append(matching[0])
        if _result_size(records) > CHECKPOINT_RECORD_CHARS:
            raise ValueError('Checkpoint revision data exceeds the saved12000character bound')
        return records

    def _checkpoint_manifest(self, receipt, checkpoint_id):
        self._private(receipt)
        if not isinstance(receipt, dict):
            raise ValueError('Checkpoint record manifest integrity check failed')
        if (receipt.get('kind') != 'ledger_work_checkpoint' or receipt.get('scope') != self.scope
                or receipt.get('checkpoint_id') != checkpoint_id
                or receipt.get('authored_by') != 'model' or receipt.get('verified') is not False):
            raise ValueError('Checkpoint manifest integrity check failed')
        if not any(key in receipt for key in ('record_keys', 'retained_records', 'source_ids', 'retained_sources')):
            raise ValueError('Checkpoint record manifest integrity failed or no revisions were selected')
        keys, pins = receipt.get('record_keys', []), receipt.get('retained_records', [])
        if (('record_keys' in receipt) != ('retained_records' in receipt)
                or not isinstance(keys, list) or not isinstance(pins, list)
                or len(keys) > 20 or len(keys) != len(pins)
                or any(not isinstance(key, str) for key in keys) or len(set(keys)) != len(keys)):
            raise ValueError('Checkpoint record manifest integrity failed or no revisions were selected')
        for key, pin in zip(keys, pins):
            if (not isinstance(pin, dict) or pin.get('key') != key
                    or type(pin.get('revision')) is not int or pin['revision'] < 1
                    or not isinstance(pin.get('sha256'), str)):
                raise ValueError('Checkpoint record pin integrity check failed')
        ids, source_pins = receipt.get('source_ids', []), receipt.get('retained_sources', [])
        if (('source_ids' in receipt) != ('retained_sources' in receipt)
                or not isinstance(ids, list) or not isinstance(source_pins, list)
                or len(ids) > 20 or len(ids) != len(source_pins)
                or any(not isinstance(sid, str) or not sid.strip() or len(sid) > 128 for sid in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError('Checkpoint source manifest integrity check failed')
        for sid, pin in zip(ids, source_pins):
            if (not isinstance(pin, dict) or set(pin) != {
                    'source_id', 'view', 'view_version', 'sha256', 'source_chars', 'source_record_sha256'}
                    or pin.get('source_id') != sid or pin.get('view') != 'raw'
                    or pin.get('view_version') != RAW_SOURCE_VERSION
                    or type(pin.get('source_chars')) is not int or not 1 <= pin['source_chars'] <= MAX_SOURCE_CHARS
                    or any(not isinstance(pin.get(key), str) or len(pin[key]) != 64
                           or any(c not in '0123456789abcdef' for c in pin[key])
                           for key in ('sha256', 'source_record_sha256'))):
                raise ValueError('Checkpoint source pin integrity check failed')
        return keys, pins

    @staticmethod
    def _source_pin(source):
        return {'source_id': source['source_id'], 'view': 'raw', 'view_version': RAW_SOURCE_VERSION,
                'sha256': source['sha256'], 'source_chars': len(source['text']),
                'source_record_sha256': record_digest(source)}

    def _checkpoint_sources(self, checkpoint_id, db):
        receipt = self._checkpoint_receipt(checkpoint_id, db)
        sources = []
        for sid, pin in zip(receipt.get('source_ids', []), receipt.get('retained_sources', [])):
            source = self._source(sid, db, persisted=True)
            if _json(self._source_pin(source)) != _json(pin):
                raise ValueError('Checkpoint source hash or provenance integrity check failed')
            sources.append(source)
        if self._source_readback_size(sources, checkpoint_id) > CHECKPOINT_SOURCE_CHARS:
            raise ValueError('Checkpoint source data exceeds the saved48000character bound')
        return sources

    def checkpoint_references(self, *, offset=0, limit=20, include_checkpoint_id=None):
        """Read bounded scoped metadata; never select records or initialize disk."""
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError('Use a nonnegative offset and a limit from 1 to 20')
        if include_checkpoint_id is not None:
            _text(include_checkpoint_id, 'checkpoint_id', 128)
            self._private(include_checkpoint_id)
            if include_checkpoint_id == self.scope:
                raise WorkReferenceError('scope_is_not_checkpoint')
        with self._lock, self._db() as db:
            ids = []
            for checkpoint_id, payload in db.execute(
                    'SELECT checkpoint_id,payload FROM work_checkpoints WHERE scope=? ORDER BY rowid DESC',
                    (self.scope,)):
                receipt = json.loads(payload)
                self._private(receipt)
                if (isinstance(receipt, dict) and 'record_keys' not in receipt
                        and 'retained_records' not in receipt and 'source_ids' not in receipt
                        and 'retained_sources' not in receipt):
                    # Legacy planning receipts have no historical-record view.
                    continue
                self._checkpoint_manifest(receipt, checkpoint_id)
                ids.append(checkpoint_id)
            if include_checkpoint_id is not None and include_checkpoint_id not in ids:
                raise WorkReferenceError('checkpoint_unavailable')
            page = ids[offset:offset+limit]
            following = offset+len(page)
            if include_checkpoint_id is not None and include_checkpoint_id not in page:
                page.append(include_checkpoint_id)
            result = {'kind': 'ledger_checkpoint_references', 'checkpoint_ids': page,
                      'offset': offset, 'next_offset': following, 'has_more': following < len(ids),
                      'total': len(ids), 'catalog_version': record_digest(ids),
                      'included_checkpoint_id': include_checkpoint_id}
            self._private(result)
            return result

    @staticmethod
    def _source_page(source, *, offset, end, view='raw', checkpoint_id=None):
        source = deepcopy(source)
        pin = WorkNotebook._source_pin(source) if checkpoint_id is not None else None
        text = source.pop('text')
        canonical = source.pop('canonical', None)
        if view == 'canonical':
            if canonical is None:
                raise ValueError('This source has no canonical native view; use raw')
            text = canonical['text']
        source['view'] = view
        source['view_sha256'] = hashlib.sha256(text.encode('utf-8')).hexdigest()
        if canonical is not None:
            source['canonical_view'] = {key: canonical[key] for key in ('version', 'sha256')}
        page = text[offset:end]
        response = {**source, 'text': page, 'offset': offset, 'next_offset': end,
                    'has_more': end < len(text), 'source_chars': len(text),
                    'page_sha256': hashlib.sha256(page.encode('utf-8')).hexdigest(),
                    'warning': 'Historical UI source, not current browser state. '
                    'sha256 identifies the full original raw source; view_sha256 '
                    'identifies the selected full view. Take a fresh '
                    'browser snapshot before using element references.'}
        if checkpoint_id is not None:
            response['checkpoint_id'] = checkpoint_id
            response['checkpoint_source'] = pin
        return response

    def _source_readback_size(self, sources, checkpoint_id):
        # Charge the entire escaped raw view plus its public readback metadata.
        # Derived canonical text is not returned in this selected raw view.
        return _result_size([self._source_page(source, offset=0, end=len(source['text']),
                                               checkpoint_id=checkpoint_id)
                             for source in sources]) if sources else 0

    def source(self, source_id, *, offset=0, limit=12000, view='raw', checkpoint_id=None):
        if view not in ('raw', 'canonical'):
            raise ValueError('Choose raw or canonical source view')
        if checkpoint_id is not None and view != 'raw':
            raise ValueError('Checkpoint source readback requires its pinned raw view')
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 12000:
            raise ValueError('Use a nonnegative source offset and a limit from 1 to 12000')
        with self._lock, self._db() as db:
            if checkpoint_id is None:
                source = self._source(source_id, db)
            else:
                _text(source_id, 'source_id', 128)
                selected = {row['source_id']: row for row in self._checkpoint_sources(checkpoint_id, db)}
                if source_id not in selected:
                    raise ValueError('This source was not selected in the checkpoint')
                source = selected[source_id]
                if offset > len(source['text']):
                    raise ValueError('Checkpoint source offset is outside its pinned raw view')
            text = source['text']
            if view == 'canonical':
                if source.get('canonical') is None:
                    raise ValueError('This source has no canonical native view; use raw')
                text = source['canonical']['text']
            end = min(len(text), offset+limit)
            end = max(offset, end)
            while True:
                response = self._source_page(source, offset=offset, end=end, view=view,
                                             checkpoint_id=checkpoint_id)
                if _result_size(response) <= READ_CHARS:
                    return response
                if end <= offset+1:
                    raise ValueError('Source response metadata is too large')
                end = offset+(end-offset)//2

    def _record_sources(self, record, db, *, required=False):
        """Check literal provenance, never semantic correctness or progress."""
        if (not isinstance(record, dict) or record.get('scope') != self.scope
                or record.get('authored_by') != 'model' or record.get('verified') is not False
                or type(record.get('revision')) is not int or record['revision'] < 1
                or record.get('status') not in STATUSES):
            raise ValueError('Work record integrity check failed')
        self._private(record)
        fields, field_evidence, evidence = (record.get(name) for name in ('fields', 'field_evidence', 'evidence'))
        if (not isinstance(fields, dict) or not isinstance(field_evidence, dict)
                or set(fields) != set(field_evidence) or not isinstance(evidence, list)):
            raise ValueError('Work record citation integrity check failed')
        for name, literal in fields.items():
            _text(name, 'field name', 128)
            _text(literal, 'field value', 2000)
            citation = field_evidence[name]
            if not isinstance(citation, dict):
                raise ValueError('Work record citation integrity check failed')
            checked, _ = self._citation({key: citation.get(key) for key in ('source_id', 'quote')}, db,
                                         persisted=True)
            if literal not in checked['quote'] or _json(checked) != _json(citation):
                raise ValueError('Stored field must occur exactly in its intact source citation')
        for citation in evidence:
            if not isinstance(citation, dict):
                raise ValueError('Work record citation integrity check failed')
            checked, _ = self._citation({key: citation.get(key) for key in ('source_id', 'quote')}, db,
                                         persisted=True)
            if _json(checked) != _json(citation):
                raise ValueError('Work record citation integrity check failed')
        if (required and not fields and not evidence) or (record['status'] == 'done' and not evidence):
            raise ValueError('Selected records require exactly cited literal fields or evidence; notes alone are '
                             'insufficient. Use work_store to save the facts as fields cited from their source.')

    def checkpoint(self, summary, next_step, record_keys=None, source_ids=None):
        summary = _text(summary, 'checkpoint summary', 10000)
        next_step = _text(next_step, 'checkpoint next_step', 2000)
        self._private((summary, next_step, record_keys, source_ids))
        if record_keys is not None:
            if not isinstance(record_keys, list) or len(record_keys) > 20:
                raise ValueError('record_keys must be an ordered array of at most20 record keys')
            for key in record_keys:
                _text(key, 'retained record key', 256)
            if len(set(record_keys)) != len(record_keys):
                raise ValueError('record_keys must not contain duplicates')
        if source_ids is not None:
            if not isinstance(source_ids, list) or len(source_ids) > 20:
                raise ValueError('source_ids must be an ordered array of at most20 source IDs')
            for source_id in source_ids:
                _text(source_id, 'retained source ID', 128)
            if len(set(source_ids)) != len(source_ids):
                raise ValueError('source_ids must not contain duplicates')
        with self._lock:
            with self._db(write=True) as db:
                rows = [json.loads(row[0]) for row in db.execute('SELECT payload FROM work_records WHERE scope=?', (self.scope,))]
                retained = []
                if record_keys is not None:
                    by_key = {row['key']: row for row in rows}
                    for key in record_keys:
                        if key not in by_key:
                            raise ValueError('Selected record is unavailable in this task scope; store your own cited records first')
                        self._record_sources(by_key[key], db, required=True)
                        retained.append(by_key[key])
                    if _result_size(retained) > CHECKPOINT_RECORD_CHARS:
                        raise ValueError('Choose a smaller retained record subset: combined data must fit12000characters for readback')
                cited = {}
                for row in rows if self.prefer_records else ():
                    for citation in [*row['field_evidence'].values(), *row['evidence']]:
                        cited.setdefault(citation['source_id'], []).append(row['key'])
                selected_sources = []
                for source_id in source_ids or []:
                    if source_id in cited:
                        # Under pressure a raw copy of facts already in records only bloats readback.
                        raise ValueError('Source %s is cited by stored record(s) %s; retain those records '
                                         'with record_keys instead of the raw source.'
                                         % (source_id, ', '.join(sorted(set(cited[source_id])))))
                    source = deepcopy(self._source(source_id, db))
                    selected_sources.append(source)
                receipt = {'kind': 'ledger_work_checkpoint', 'checkpoint_id': 'checkpoint-'+uuid.uuid4().hex,
                           'scope': self.scope, 'summary': summary, 'next_step': next_step,
                           'record_count': len(rows),
                           'status_counts': {status: sum(row['status'] == status for row in rows) for status in STATUSES},
                           'authored_by': 'model', 'verified': False}
                if record_keys is not None:
                    receipt['record_keys'] = list(record_keys)
                    receipt['retained_records'] = [
                        {'key': row['key'], 'revision': row['revision'],
                         'sha256': record_digest(row)}
                        for row in retained]
                if source_ids is not None:
                    receipt['source_ids'] = list(source_ids)
                    receipt['retained_sources'] = [self._source_pin(source) for source in selected_sources]
                source_chars = self._source_readback_size(selected_sources, receipt['checkpoint_id'])
                record_chars = _result_size(retained) if retained else 0
                if source_chars > CHECKPOINT_SOURCE_CHARS:
                    raise ValueError('Choose a smaller source subset: raw readback data must fit48000characters')
                if source_chars + record_chars > self._checkpoint_budget_chars:
                    detail = ''
                    if selected_sources:
                        sizes = {source['source_id']: self._source_readback_size([source], receipt['checkpoint_id'])
                                 for source in selected_sources}
                        largest = max(sizes, key=sizes.get)
                        detail = ' Largest selected source: %s (%d).' % (largest, sizes[largest])
                    raise ValueError('Selected checkpoint data exceeds the host context readback budget: '
                                     'records %d + sources %d = %d characters, budget %d.%s Choose a smaller '
                                     'subset; store literal facts as records instead of keeping raw sources.'
                                     % (record_chars, source_chars, record_chars+source_chars,
                                        self._checkpoint_budget_chars, detail))
                if _result_size(receipt) > READ_CHARS:
                    raise ValueError('Checkpoint receipt is too large; write a shorter summary and next step')
                for source in selected_sources:
                    db.execute('INSERT OR IGNORE INTO work_sources(source_id,scope,payload) VALUES(?,?,?)',
                               (source['source_id'], self.scope, _json(source)))
                db.execute('INSERT INTO work_checkpoints(checkpoint_id,scope,payload) VALUES(?,?,?)',
                           (receipt['checkpoint_id'], self.scope, _json(receipt)))
                self._budget(db)
            self._last_checkpoint = deepcopy(receipt)
            return deepcopy(receipt)

    def read_checkpoint(self, checkpoint_id):
        _text(checkpoint_id, 'checkpoint_id', 128)
        with self._lock, self._db() as db:
            row = db.execute('SELECT payload FROM work_checkpoints WHERE checkpoint_id=? AND scope=?',
                             (checkpoint_id, self.scope)).fetchone()
            receipt = json.loads(row[0]) if row else None
            self._private(receipt)
            return receipt

    def validate_checkpoint(self, receipt):
        if self._closed or not isinstance(receipt, dict) or self._last_checkpoint is None:
            return False
        try:
            # JSON distinguishes booleans from integers (Python equality alone
            # would accept False==0), including nested status-count metadata.
            actual = _json(receipt)
            if (actual != _json(self._last_checkpoint)
                    or actual != _json(self.read_checkpoint(receipt.get('checkpoint_id')))):
                return False
            if 'source_ids' in receipt or 'record_keys' in receipt:
                # Selected sources AND every saved record's source provenance
                # must remain intact before retirement. A live observation cache
                # cannot substitute for an archive changed after creation.
                with self._lock, self._db() as db:
                    sources = self._checkpoint_sources(receipt['checkpoint_id'], db)
                    records = self._checkpoint_records(receipt['checkpoint_id'], db)
                    if (self._source_readback_size(sources, receipt['checkpoint_id'])
                            + (_result_size(records) if records else 0) > CHECKPOINT_TOTAL_CHARS):
                        return False
            return True
        except (TypeError, ValueError):
            return False

    def call(self, name, arguments):
        self._open()
        if name not in WORK_TOOL_NAMES:
            raise ValueError('Unknown notebook tool')
        methods = {'work_store': (self.store, ('records',), ('records',)),
                   'work_read': (self.read, ('key', 'query', 'status', 'offset', 'limit', 'checkpoint_id'), ()),
                   'work_checkpoints': (self.checkpoint_references, ('offset', 'limit'), ()),
                   'work_source': (self.source, ('source_id', 'offset', 'limit', 'view', 'checkpoint_id'), ('source_id',)),
                   'work_checkpoint': (self.checkpoint, ('summary', 'next_step', 'record_keys', 'source_ids'), ('summary', 'next_step'))}
        method, allowed, required = methods[name]
        _keys(arguments, allowed, 'notebook arguments', required=required)
        self._private(arguments)
        if name == 'work_checkpoint' and 'record_keys' in arguments and not isinstance(arguments['record_keys'], list):
            raise ValueError('record_keys must be an ordered array of record keys')
        if name == 'work_checkpoint' and 'source_ids' in arguments and not isinstance(arguments['source_ids'], list):
            raise ValueError('source_ids must be an ordered array of source IDs')
        result = method(**arguments)
        self._private(result)
        if name in ('work_store', 'work_checkpoint'):
            self.write_tracker()
        return result

    @property
    def tracker_path(self):
        return self.path.parent / 'TRACKER.md'

    def write_tracker(self):
        """Mirror the model's plan to TRACKER.md for the operator to read.

        The notebook stays the source of truth; this is a readable view of the
        current scope's checklist and its latest checkpoint, rewritten whole.
        """
        marks = {'pending': '[ ]', 'in_progress': '[~]', 'done': '[x]', 'blocked': '[!]', 'uncertain': '[?]'}
        with self._lock, self._db() as db:
            records = [json.loads(row[0]) for row in db.execute(
                'SELECT payload FROM work_records WHERE scope=? ORDER BY key', (self.scope,))]
            row = db.execute('SELECT payload FROM work_checkpoints WHERE scope=? ORDER BY rowid DESC LIMIT 1',
                             (self.scope,)).fetchone()
        checkpoint = json.loads(row[0]) if row else None
        counts = ', '.join(f'{sum(r["status"] == s for r in records)} {s}' for s in STATUSES)
        lines = ['# Ledger task tracker', '', f'Updated {datetime.now().isoformat(timespec="seconds")}. {counts}.',
                 'Written by the model; claims, not verified results.', '', '## Checklist', '']
        lines += [f'- {marks[r["status"]]} {r["key"]}' + (f': {" ".join(r["note"].split())}' if r['note'] else '')
                  for r in records] or ['(nothing stored yet)']
        if checkpoint:
            lines += ['', '## Latest checkpoint', '', checkpoint['summary'], '', '## Next step', '',
                      checkpoint['next_step']]
        self.tracker_path.write_text(self.redact('\n'.join(lines) + '\n'), encoding='utf-8')

    def close(self):
        with self._lock:
            self._observations.clear()
            self._last_checkpoint = None
            self._closed = True

    def __enter__(self):
        self._open()
        return self

    def __exit__(self, *_args):
        self.close()


BrowserWork = WorkNotebook
