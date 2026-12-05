"""Verification matrix for model-authored task notes, before implementation.

Requirement/source                         Runnable check / independently expected result
Own receipt is not customer evidence       Notes never appear in facts, candidates, or sources.
Exact local persistence (user request)      Reopen SQLite: exact Unicode/receipt text and unverified marker.
Site/task isolation (memory contract)       A different origin or task cannot retrieve the note.
Checkpoint coexistence (root requirement)   Either write order and concurrent saves preserve both data classes.
Bounds/rollback (data integrity)            Invalid/oversize notes leave prior note/checkpoint unchanged.
No implicit authority (prompt-only rule)    Notes have model attribution, no citations or verified status.

Run: python -m pytest tests/test_browser_task_notes.py -q --tb=short
No browser or model call; actual autonomous use requires a later frozen run.
"""
from concurrent.futures import ThreadPoolExecutor
import sqlite3

import pytest

from experiments.browser_lab.memory import MemoryStore


SITE = 'http://127.0.0.1:8877'
TASK = 'note-round'


def test_task_note_is_separate_unverified_memory_that_survives_reopen(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    text = 'Saved REQ-2027-0412-003.\nQuébec Ω; confirmation sent once.'
    note = store.write_task_note(SITE,TASK,text)
    assert note['text'] == text and note['authored_by'] == 'model' and note['verified'] is False
    assert note['site'] == SITE and note['task_id'] == TASK
    assert MemoryStore(store.path).read_task_note(SITE,TASK) == note
    assert store.retrieve(SITE,'sam.west')['facts'] == []
    assert store.retrieve(SITE,'sam.west')['sources'] == []
    with sqlite3.connect(store.path) as db:
        assert db.execute('SELECT COUNT(*) FROM browser_memory_candidates').fetchone()[0] == 0
    assert 'source_id' not in note and 'citation' not in note


def test_note_scope_requires_exact_site_and_task(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    assert store.read_task_note(SITE,TASK) is None
    note = store.write_task_note(SITE,TASK,'REQ-001 saved; send confirmation next.')
    assert store.read_task_note(SITE,'another-task') is None
    assert store.read_task_note('http://127.0.0.1:9977',TASK) is None
    another = store.write_task_note(SITE,'another-task','REQ-002 pending.')
    assert store.read_task_note(SITE,TASK) == note
    assert store.read_task_note(SITE,'another-task') == another


def test_note_write_preserves_checkpoint_and_checkpoint_replace_preserves_note(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    checkpoint = {'intent':{'operation':'create_request'},'last_error':'No source citation for own receipt.'}
    store.save_task(SITE,TASK,checkpoint)
    note = store.write_task_note(SITE,TASK,'REQ-001 saved.')
    assert store.load_task(SITE,TASK) == {**checkpoint,'model_task_note':note}
    store.save_task(SITE,TASK,{'last_error':None})
    assert store.load_task(SITE,TASK) == {'last_error':None,'model_task_note':note}
    store.save_task(SITE,TASK,store.load_task(SITE,TASK))
    assert store.read_task_note(SITE,TASK) == note
    changed = store.write_task_note(SITE,TASK,'REQ-001 saved; confirmation sent once.')
    assert store.load_task(SITE,TASK) == {'last_error':None,'model_task_note':changed}
    assert note['text'] == 'REQ-001 saved.'  # Returned objects are not mutable database references.


def test_concurrent_note_and_checkpoint_write_do_not_lose_either(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    with ThreadPoolExecutor(max_workers=2) as pool:
        write_note = pool.submit(store.write_task_note,SITE,TASK,'Saved REQ-001.')
        save_checkpoint = pool.submit(store.save_task,SITE,TASK,{'action_count':5})
        note = write_note.result()
        save_checkpoint.result()
    assert store.load_task(SITE,TASK) == {'action_count':5,'model_task_note':note}


@pytest.mark.parametrize('invalid',[None,42,'','   ','x'*10001])
def test_invalid_note_does_not_change_prior_note_or_checkpoint(tmp_path,invalid):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    store.save_task(SITE,TASK,{'phase':'saved'})
    store.write_task_note(SITE,TASK,'Receipt REQ-001.')
    before = store.load_task(SITE,TASK)
    with pytest.raises(ValueError,match='task note'):
        store.write_task_note(SITE,TASK,invalid)
    assert store.load_task(SITE,TASK) == before


def test_note_length_boundary_is_exact_unicode_characters(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    text = 'Ω'*10000
    assert store.write_task_note(SITE,TASK,text)['text'] == text
    assert MemoryStore(store.path).read_task_note(SITE,TASK)['text'] == text


def test_combined_checkpoint_budget_failure_keeps_previous_state(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    checkpoint = {'large':'x'*99500}
    store.save_task(SITE,TASK,checkpoint)
    with pytest.raises(ValueError,match='too large'):
        store.write_task_note(SITE,TASK,'n'*1000)
    assert store.load_task(SITE,TASK) == checkpoint
    assert store.read_task_note(SITE,TASK) is None
    store.save_task(SITE,TASK,{})
    note = store.write_task_note(SITE,TASK,'n'*1000)
    with pytest.raises(ValueError,match='too large'):
        store.save_task(SITE,TASK,checkpoint)
    assert store.load_task(SITE,TASK) == {'model_task_note':note}


def test_checkpoint_cannot_forge_or_overwrite_model_note_metadata(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    with pytest.raises(ValueError,match='reserved'):
        store.save_task(SITE,TASK,{'model_task_note':{'text':'done','verified':True}})
    assert store.load_task(SITE,TASK) is None
    note = store.write_task_note(SITE,TASK,'Own claim, not independent verification.')
    with pytest.raises(ValueError,match='reserved'):
        store.save_task(SITE,TASK,{'model_task_note':{**note,'verified':True}})
    assert store.read_task_note(SITE,TASK) == note


@pytest.mark.parametrize('site,task_id',[('',TASK),(SITE,''),(SITE,None)])
def test_note_requires_real_scope(tmp_path,site,task_id):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    with pytest.raises(ValueError):
        store.write_task_note(site,task_id,'Receipt note.')
    with pytest.raises(ValueError):
        store.read_task_note(site,task_id)
