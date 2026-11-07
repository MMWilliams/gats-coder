"""Source-grounded browser memory acceptance checks.

Verification matrix established before implementation:
Requirement / source                    Runnable check / pass criterion
Exact local persistence (user)           Restart SQLite, retain Unicode/date/ID values and citations byte-for-byte.
Relevant retrieval (user)                Find an old address beyond 30 newer distractors, even with limit=1.
Conversation isolation (user)            Same display name/handle across sites/tasks never crosses explicit scope.
Source accuracy (failed benchmark)       Reject outgoing messages, unsupported values, foreign/forged citations.
Corrections (engineering invariant)      Keep conflict explicit; only newer cited correction supersedes; reread cannot reorder.
Working-state recovery (handoff)         Save/reopen unresolved candidate and exact error without treating either as facts.
Compatibility / bounded context          Legacy rows survive; deterministic limited retrieval exposes omitted/truncated data.

Command: python -m pytest tests/test_browser_lab_memory.py -q
Initial outcome: pending. No model or private grader is involved.
"""
from copy import deepcopy
import sqlite3
from contextlib import closing

import pytest

from experiments.browser_lab.memory import MemoryStore


SITE = 'http://127.0.0.1:8877'
TASK = 'round-1'
HANDLE = 'sam.west'


@pytest.fixture
def memory(tmp_path):
    return MemoryStore(tmp_path / 'memory.sqlite3')


def source(memory, text, *, message_id='m1', task=TASK, site=SITE, handle=HANDLE, position=0):
    return memory.observe_message(site, task, handle, message_id, text, sender='Sam Park', position=position)


def fact(memory, evidence, key, value, *, quote=None, supersedes=None):
    return memory.remember(evidence['site'], evidence['task_id'], evidence['handle'], key, value,
                           evidence['id'], evidence['text'] if quote is None else quote, supersedes=supersedes)


def test_restart_preserves_exact_values_and_provenance(memory):
    text = "Deliver to O'Brien’s arrière entrée, 7 Rue Étoile. Due 2027-01-15; request R-0042-α."
    msg = source(memory, text)
    address = fact(memory, msg, 'Delivery address', 'O\'Brien’s arrière entrée, 7 Rue Étoile')
    date = fact(memory, msg, 'Due date', '2027-01-15')
    request = fact(memory, msg, 'Request ID', 'R-0042-α')
    reopened = MemoryStore(memory.path)
    stored = reopened.retrieve(SITE, HANDLE, task_id=TASK)
    assert {f['value'] for f in stored['facts']} == {address['value'], date['value'], request['value']}
    assert reopened.get_source(msg['id'], site=SITE, handle=HANDLE, task_id=TASK)['text'] == text
    for row in stored['facts']:
        assert row['source_quote'] == text
        assert row['source_id'] == msg['id']
        assert row['status'] == 'active'


def test_retrieval_finds_old_relevant_fact_beyond_recent_rows(memory):
    old = source(memory, 'Delivery address: 14 Cedar Lane, Maple City.', message_id='old')
    wanted = fact(memory, old, 'Delivery address', '14 Cedar Lane, Maple City')
    for i in range(35):
        msg = source(memory, f'Unrelated raffle token number {i}.', message_id=f'noise-{i}', position=i + 1)
        fact(memory, msg, f'Raffle {i}', str(i))
    result = memory.retrieve(SITE, HANDLE, query='delivery address', limit=1)
    assert [row['id'] for row in result['facts']] == [wanted['id']]
    assert result['sources'][0]['id'] == old['id']
    assert not result['truncated']


def test_requested_key_outranks_other_facts_sharing_same_quote(memory):
    msg = source(memory, 'Email west@example.test. Address West gate. Request R-0042. Due 2027-01-15.')
    email = fact(memory, msg, 'Email', 'west@example.test')
    address = fact(memory, msg, 'Address', 'West gate')
    fact(memory, msg, 'Request ID', 'R-0042')
    fact(memory, msg, 'Due date', '2027-01-15')
    assert memory.retrieve(SITE, HANDLE, query='email', limit=1)['facts'][0]['id'] == email['id']
    assert memory.retrieve(SITE, HANDLE, query='What is the address?', limit=1)['facts'][0]['id'] == address['id']


def test_exact_scope_keeps_handles_sites_and_tasks_separate(memory):
    expected = {}
    for site, task, handle, address in [
        (SITE, TASK, HANDLE, 'West dock'),
        (SITE, TASK, 'sam.east', 'East dock'),
        (SITE, 'round-2', HANDLE, 'New west dock'),
        ('http://127.0.0.1:9999', TASK, HANDLE, 'Different website'),
    ]:
        msg = source(memory, address, site=site, task=task, handle=handle)
        expected[(site, task, handle)] = fact(memory, msg, 'Address', address)['id']
    for (site, task, handle), expected_id in expected.items():
        result = memory.retrieve(site, handle, task_id=task)
        assert [f['id'] for f in result['facts']] == [expected_id]
        assert result['facts'][0]['status'] == 'active'
        assert result['conflicts'] == []
        assert all(s['site'] == site and s['task_id'] == task and s['handle'] == handle for s in result['sources'])
    assert memory.retrieve(SITE, 'Sam Park')['facts'] == []
    assert memory.retrieve(SITE, 'sam')['sources'] == []


@pytest.mark.parametrize('outgoing,sender', [(True, 'Sam Park'), (False, 'You'), (False, 'Ledger'), (False, 'assistant')])
def test_outgoing_or_agent_claims_cannot_be_sources(memory, outgoing, sender):
    with pytest.raises(ValueError, match='incoming'):
        memory.observe_message(SITE, TASK, HANDLE, 'forged', 'Saved R-invented.', sender=sender, outgoing=outgoing)
    assert memory.retrieve(SITE, HANDLE)['sources'] == []


def test_unsupported_fact_or_quote_is_rejected(memory):
    msg = source(memory, 'Email is west@example.test. No request was saved yet.')
    with pytest.raises(ValueError, match='literal'):
        fact(memory, msg, 'Request ID', 'R-invented')
    with pytest.raises(ValueError, match='quote'):
        fact(memory, msg, 'Email', 'west@example.test', quote='Email is west@example.test. Saved successfully.')
    assert memory.retrieve(SITE, HANDLE)['facts'] == []


@pytest.mark.parametrize('overrides', [
    {'site': 'https://other.test'}, {'task_id': 'other-task'}, {'handle': 'sam.east'}, {'source_id': 99999},
])
def test_foreign_and_forged_citations_are_rejected(memory, overrides):
    msg = source(memory, 'Deliver to west reception.')
    args = dict(site=SITE, task_id=TASK, handle=HANDLE, key='Address', value='west reception',
                source_id=msg['id'], source_quote=msg['text'])
    args.update(overrides)
    with pytest.raises(ValueError, match='source|scope'):
        memory.remember(**args)


def test_conflicting_values_remain_explicit_until_cited_correction(memory):
    first = source(memory, 'Deliver to West gate.', message_id='m1', position=0)
    old = fact(memory, first, 'Address', 'West gate')
    second = source(memory, 'Correction: deliver to North gate.', message_id='m2', position=1)
    new = fact(memory, second, 'Address', 'North gate')
    result = memory.retrieve(SITE, HANDLE, query='address')
    assert {r['status'] for r in result['facts']} == {'conflict'}
    assert len(result['conflicts']) == 1
    assert set(result['conflicts'][0]['values']) == {'West gate', 'North gate'}
    resolved = fact(memory, second, 'Address', 'North gate', supersedes=old['id'])
    result = memory.retrieve(SITE, HANDLE, query='address')
    assert not result['conflicts']
    statuses = {r['id']: r['status'] for r in result['facts']}
    assert statuses[old['id']] == 'superseded'
    assert statuses[new['id']] == statuses[resolved['id']] == 'active'


def test_old_message_reread_does_not_become_a_newer_correction(memory):
    first = source(memory, 'West gate', message_id='m1', position=0)
    old = fact(memory, first, 'Address', 'West gate')
    second = source(memory, 'North gate', message_id='m2', position=1)
    newer = fact(memory, second, 'Address', 'North gate', supersedes=old['id'])
    assert source(memory, 'West gate', message_id='m1', position=50) == first
    with pytest.raises(ValueError, match='newer'):
        fact(memory, first, 'Address', 'West gate', supersedes=newer['id'])
    result = memory.retrieve(SITE, HANDLE, query='address')
    assert result['facts'][0]['id'] == newer['id']
    assert result['facts'][0]['value'] == 'North gate'


def test_source_revisions_are_immutable_and_old_revision_revisit_does_not_promote(memory):
    original = source(memory, 'Email: before@example.test', message_id='same-message')
    before = fact(memory, original, 'Email', 'before@example.test')
    edited = source(memory, 'Email: after@example.test', message_id='same-message')
    assert edited['revision'] == original['revision'] + 1
    after = fact(memory, edited, 'Email', 'after@example.test', supersedes=before['id'])
    assert source(memory, original['text'], message_id='same-message') == original
    assert memory.get_source(original['id'], site=SITE, handle=HANDLE)['text'] == original['text']
    result = memory.retrieve(SITE, HANDLE, query='email')
    assert result['facts'][0]['id'] == after['id']
    assert any(row['id'] == original['id'] and row['status'] == 'older_revision' for row in result['sources'])


def test_late_observation_of_an_earlier_position_cannot_supersede(memory):
    current = source(memory, 'North gate', message_id='m-new', position=5)
    new = fact(memory, current, 'Address', 'North gate')
    earlier = source(memory, 'West gate', message_id='m-old', position=1)
    with pytest.raises(ValueError, match='newer'):
        fact(memory, earlier, 'Address', 'West gate', supersedes=new['id'])


def test_repeated_observation_and_fact_writes_are_idempotent(memory):
    msg = source(memory, 'Ring the blue doorbell.')
    first = fact(memory, msg, 'Notes', 'Ring the blue doorbell.')
    assert source(memory, msg['text']) == msg
    assert fact(memory, msg, 'Notes', 'Ring the blue doorbell.') == first
    result = memory.retrieve(SITE, HANDLE)
    assert len(result['facts']) == len(result['sources']) == 1


def test_distinct_messages_with_same_text_keep_separate_citations(memory):
    first = source(memory, 'West gate', message_id='m1')
    second = source(memory, 'West gate', message_id='m2', position=1)
    assert first['id'] != second['id']
    assert len(memory.retrieve(SITE, HANDLE)['sources']) == 2


def test_task_state_survives_restart_and_does_not_become_fact(memory):
    state = {'intent': {'operation': 'create_request'},
             'rejected_plan': {'reply_tokens': ['request ID', 'item name']},
             'error': 'Reply tokens must be literal source values.', 'nested': [None, True, 1, 'é']}
    memory.save_task(SITE, TASK, state)
    state['error'] = 'mutated caller'
    stored = MemoryStore(memory.path).load_task(SITE, TASK)
    assert stored['error'] == 'Reply tokens must be literal source values.'
    assert stored['rejected_plan']['reply_tokens'] == ['request ID', 'item name']
    assert memory.load_task(SITE, 'another') is None
    assert memory.load_task('https://other.test', TASK) is None
    assert memory.retrieve(SITE, HANDLE)['facts'] == []
    memory.save_task(SITE, TASK, {'error': None})
    assert memory.load_task(SITE, TASK) == {'error': None}


def test_legacy_tables_survive_new_memory_initialization(tmp_path):
    path = tmp_path / 'memory.sqlite3'
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE facts (id INTEGER PRIMARY KEY, fact TEXT)')
        db.execute('CREATE TABLE conversations (id INTEGER PRIMARY KEY, text TEXT)')
        db.execute('INSERT INTO facts(fact) VALUES(?)', ('legacy note',))
        db.execute('INSERT INTO conversations(text) VALUES(?)', ('legacy chat',))
    new = MemoryStore(path)
    source(new, 'New source')
    with closing(sqlite3.connect(path)) as db, db:
        assert db.execute('SELECT fact FROM facts').fetchall() == [('legacy note',)]
        assert db.execute('SELECT text FROM conversations').fetchall() == [('legacy chat',)]
    assert new.retrieve(SITE, HANDLE)['facts'] == []


def test_query_punctuation_and_sql_text_are_data(memory):
    handle = "x'); DROP TABLE facts; --"
    msg = source(memory, "O'Brien's west entrance (R-0004).", handle=handle)
    saved = fact(memory, msg, 'Address', "O'Brien's west entrance")
    found = memory.retrieve(SITE, handle, query="O'Brien's (west)")
    assert [row['id'] for row in found['facts']] == [saved['id']]
    assert memory.retrieve(SITE, handle, query="'; DROP TABLE browser_memory_facts; --")['facts'] == []
    assert memory.retrieve(SITE, handle)['facts'][0]['id'] == saved['id']


def test_result_limits_and_preview_truncation_are_explicit(memory):
    for i in range(5):
        source(memory, f'Message {i}: ' + ('long source text ' * 200), message_id=f'm{i}', position=i)
    result = memory.retrieve(SITE, HANDLE, limit=2)
    assert len(result['sources']) == 2
    assert result['totals']['sources'] == 5
    assert result['truncated'] is True
    assert all(s['text_truncated'] is True for s in result['sources'])
    full = memory.get_source(result['sources'][0]['id'], site=SITE, handle=HANDLE)
    assert len(full['text']) > len(result['sources'][0]['text'])
    assert full['text'].startswith(result['sources'][0]['text'])
    with pytest.raises(ValueError):
        memory.retrieve(SITE, HANDLE, limit=0)


def test_get_source_does_not_leak_to_wrong_scope(memory):
    msg = source(memory, 'West gate')
    assert memory.get_source(msg['id'], site=SITE, handle='sam.east') is None
    assert memory.get_source(msg['id'], site='https://other.test', handle=HANDLE) is None
    assert memory.get_source(msg['id'], site=SITE, handle=HANDLE, task_id='round-2') is None
