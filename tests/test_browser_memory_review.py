"""Model-owned review must happen before a candidate becomes a stored fact.

Acceptance and the demonstrated baseline are recorded in
docs/browser-extraction-verification.md. No model calls occur in these tests.
"""
from concurrent.futures import ThreadPoolExecutor
import sqlite3

import pytest

from experiments import browser_memory_recall as probe
from experiments.browser_lab.extraction import MEMORY_REVIEW_CONTRACT
from experiments.browser_lab.memory import MemoryStore


SITE = 'http://127.0.0.1:8877'
TASK = 'review-round'
HANDLE = 'sam.west'
QUOTE = 'My delivery address is: 18 Oak Road.'


def test_model_remember_keeps_candidate_uncommitted_until_explicit_review(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    source = store.observe_message(SITE,TASK,HANDLE,'source-1',QUOTE+' Use the side entrance.')
    phase = probe.Phase('store',store,None,SITE,TASK,[HANDLE],HANDLE,['Delivery address'])
    result = phase.execute({'action':'remember','target':HANDLE,'key':'Delivery address',
                            'value':'18 Oak Road.','source_id':source['id'],'source_quote':QUOTE})
    assert store.retrieve(SITE,HANDLE,task_id=TASK)['facts'] == []
    assert result['candidate']['status'] == 'pending'
    assert result['candidate']['value'] == '18 Oak Road.'


def pending(store, *, text=QUOTE, value='18 Oak Road.', quote=None, key='Delivery address'):
    source = store.observe_message(SITE,TASK,HANDLE,'source-1',text)
    candidate = store.propose_fact(SITE,TASK,HANDLE,key,value,source['id'],quote or text)
    return source, candidate


def commit(store, candidate, value='18 Oak Road', **changes):
    arguments = dict(site=SITE,task_id=TASK,handle=HANDLE,candidate_id=candidate['candidate_id'],
                     value=value,value_kind='field_fragment',punctuation_role='outside_value',
                     reason='The full stop closes the address clause in the source.')
    arguments.update(changes)
    return store.commit_fact(**arguments)


def test_pending_candidate_and_task_checkpoint_survive_reopen_without_becoming_facts(tmp_path):
    path = tmp_path / 'memory.sqlite3'
    store = MemoryStore(path)
    _, candidate = pending(store)
    store.save_task(SITE,TASK,{'unresolved': ['Delivery address'], 'error': 'Awaiting model review'})
    reopened = MemoryStore(path)
    assert reopened.get_candidate(SITE,TASK,HANDLE,candidate['candidate_id']) == candidate
    assert reopened.retrieve(SITE,HANDLE)['facts'] == []
    assert reopened.load_task(SITE,TASK) == {'unresolved': ['Delivery address'], 'error': 'Awaiting model review'}
    assert len(reopened.retrieve(SITE,HANDLE)['sources']) == 1


def test_explicit_model_boundary_change_preserves_candidate_and_final_exactly(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    source, candidate = pending(store,text=QUOTE+' Use the side entrance.')
    span = candidate['extraction']['matches'][0]
    assert source['text'][span['value_start']:span['value_end']] == '18 Oak Road.'
    assert span['before'] == 'My delivery address is: '
    assert span['after'] == ' Use the side entrance.'
    fact = commit(store,candidate)
    reopened = MemoryStore(store.path)
    saved = reopened.get_candidate(SITE,TASK,HANDLE,candidate['candidate_id'])
    retrieved = reopened.retrieve(SITE,HANDLE,task_id=TASK)['facts'][0]
    assert saved['value'] == '18 Oak Road.' and saved['status'] == 'committed'
    assert retrieved['value'] == fact['value'] == '18 Oak Road'
    assert saved['review']['value'] == retrieved['review']['value'] == '18 Oak Road'
    assert retrieved['review']['authored_by'] == 'model'
    assert retrieved['review']['candidate_id'] == candidate['candidate_id']
    assert retrieved['source_id'] == source['id'] and retrieved['source_quote'] == source['text']
    assert retrieved['extraction']['matches'][0]['after'].startswith('. Use the side entrance.')


@pytest.mark.parametrize('value,kind,role', [
    ('42 St. James St.','field_fragment','part_of_value'),
    ('A.B. Tools, Inc.','field_fragment','part_of_value'),
    ('Please ring once.','sentence_text','part_of_value'),
    ('Québec Ω\nEntrée côté cour  02','field_fragment','none'),
    # An incorrect model interpretation is still literal: the store must not
    # silently repair it or claim the model-authored role is semantically true.
    ('18 Oak Road.','field_fragment','outside_value'),
])
def test_backend_never_rewrites_model_final_punctuation_or_unicode(tmp_path,value,kind,role):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    _, candidate = pending(store,text='Requested field: '+value+' Next clause.',value=value)
    commit(store,candidate,value,value_kind=kind,punctuation_role=role,reason='Model-selected source boundary.')
    retrieved = MemoryStore(store.path).retrieve(SITE,HANDLE)['facts'][0]
    assert retrieved['value'].encode('utf-8') == value.encode('utf-8')
    assert retrieved['review']['value_kind'] == kind
    assert retrieved['review']['punctuation_role'] == role
    assert 'semantic_verified' not in retrieved


@pytest.mark.parametrize('changes', [
    {'site':'http://127.0.0.1:9977'}, {'task_id':'another-round'}, {'handle':'sam.east'},
])
def test_candidates_cannot_be_read_committed_or_cancelled_in_another_scope(tmp_path,changes):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    _, candidate = pending(store)
    scope = dict(site=SITE,task_id=TASK,handle=HANDLE,candidate_id=candidate['candidate_id'])
    scope.update(changes)
    assert store.get_candidate(**scope) is None
    with pytest.raises(ValueError,match='scope'):
        commit(store,candidate,**changes)
    with pytest.raises(ValueError,match='scope'):
        store.cancel_fact(**scope,reason='Not this contact.')
    assert store.retrieve(SITE,HANDLE)['facts'] == []
    assert store.get_candidate(SITE,TASK,HANDLE,candidate['candidate_id'])['status'] == 'pending'


@pytest.mark.parametrize('changes', [
    {'value':'Unknown address'}, {'source_quote':'Invented quote'}, {'source_id':99999},
    {'handle':'sam.east'}, {'task_id':'another-round'}, {'site':'http://127.0.0.1:9977'},
])
def test_proposal_requires_actual_literal_source_in_same_scope(tmp_path,changes):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    source = store.observe_message(SITE,TASK,HANDLE,'source-1',QUOTE)
    arguments = dict(site=SITE,task_id=TASK,handle=HANDLE,key='Address',value='18 Oak Road.',
                     source_id=source['id'],source_quote=QUOTE)
    arguments.update(changes)
    with pytest.raises(ValueError):
        store.propose_fact(**arguments)
    with sqlite3.connect(store.path) as db:
        assert db.execute('SELECT COUNT(*) FROM browser_memory_candidates').fetchone()[0] == 0
    assert store.retrieve(SITE,HANDLE)['facts'] == []


def test_final_value_must_be_inside_original_quote_not_just_elsewhere_in_source(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    _, candidate = pending(store,text=QUOTE+' Alternate: 35 Pine Lane.',quote=QUOTE)
    for unsupported in ('35 Pine Lane','18 OAK ROAD'):
        with pytest.raises(ValueError,match='literal'):
            commit(store,candidate,unsupported)
    assert store.retrieve(SITE,HANDLE)['facts'] == []
    assert store.get_candidate(SITE,TASK,HANDLE,candidate['candidate_id'])['status'] == 'pending'


@pytest.mark.parametrize('changes', [
    {'value_kind':None}, {'value_kind':'verified_address'}, {'punctuation_role':None},
    {'punctuation_role':'auto_trim'}, {'reason':''}, {'reason':'x'*1001},
    {'candidate_id':True}, {'candidate_id':0},
])
def test_commit_requires_explicit_review_metadata_and_real_candidate(tmp_path,changes):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    _, candidate = pending(store)
    with pytest.raises(ValueError):
        commit(store,candidate,**changes)
    assert store.retrieve(SITE,HANDLE)['facts'] == []


def test_identical_proposal_and_concurrent_commit_retries_create_one_fact(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    source, candidate = pending(store)
    repeated = store.propose_fact(SITE,TASK,HANDLE,'Delivery address','18 Oak Road.',source['id'],QUOTE)
    assert repeated == candidate
    with ThreadPoolExecutor(max_workers=2) as pool:
        facts = list(pool.map(lambda _: commit(MemoryStore(store.path),candidate),range(2)))
    assert facts[0] == facts[1]
    assert len(store.retrieve(SITE,HANDLE)['facts']) == 1
    with pytest.raises(ValueError,match='cannot be changed'):
        commit(store,candidate,'18 Oak Road.')
    with pytest.raises(ValueError,match='cannot be changed'):
        commit(store,candidate,reason='A changed review cannot overwrite history.')
    with pytest.raises(ValueError,match='cannot be cancelled'):
        store.cancel_fact(SITE,TASK,HANDLE,candidate['candidate_id'],'Too late.')


def test_failed_candidate_update_rolls_back_fact_insert_atomically(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    _, candidate = pending(store)
    with sqlite3.connect(store.path) as db:
        db.execute("CREATE TRIGGER fail_review BEFORE UPDATE ON browser_memory_candidates "
                   "BEGIN SELECT RAISE(ABORT, 'simulated database write failure'); END")
    with pytest.raises(sqlite3.IntegrityError,match='simulated database write failure'):
        commit(store,candidate)
    assert store.retrieve(SITE,HANDLE)['facts'] == []
    assert store.get_candidate(SITE,TASK,HANDLE,candidate['candidate_id'])['status'] == 'pending'


def test_cancellation_preserves_history_and_cannot_be_committed(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    _, candidate = pending(store)
    cancelled = store.cancel_fact(SITE,TASK,HANDLE,candidate['candidate_id'],'Boundary unresolved.')
    assert cancelled['status'] == 'cancelled' and cancelled['value'] == '18 Oak Road.'
    assert cancelled['review'] == {'reason':'Boundary unresolved.','authored_by':'model'}
    assert store.cancel_fact(SITE,TASK,HANDLE,candidate['candidate_id'],'Boundary unresolved.') == cancelled
    with pytest.raises(ValueError,match='cannot be committed'):
        commit(store,candidate)
    with pytest.raises(ValueError,match='cannot be changed'):
        store.cancel_fact(SITE,TASK,HANDLE,candidate['candidate_id'],'Different reason.')
    assert store.retrieve(SITE,HANDLE)['facts'] == []


def test_pending_correction_does_not_supersede_until_explicit_commit(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    older = store.observe_message(SITE,TASK,HANDLE,'source-old','Address: 9 Elm Lane.',position=0)
    old_fact = store.remember(SITE,TASK,HANDLE,'Address','9 Elm Lane',older['id'],older['text'])
    newer = store.observe_message(SITE,TASK,HANDLE,'source-new',QUOTE,position=1)
    candidate = store.propose_fact(SITE,TASK,HANDLE,'Address','18 Oak Road.',newer['id'],QUOTE,supersedes=old_fact['id'])
    assert store.retrieve(SITE,HANDLE)['facts'][0]['status'] == 'active'
    commit(store,candidate)
    facts = {row['id']:row for row in store.retrieve(SITE,HANDLE)['facts']}
    assert facts[old_fact['id']]['status'] == 'superseded'
    assert {row['value'] for row in facts.values() if row['status'] == 'active'} == {'18 Oak Road'}


def test_static_model_tools_allow_premature_done_and_unchanged_grader_fails(tmp_path):
    specification = probe.fixture(721)
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    visible, _ = probe.prepare_store(store,specification)
    phase = probe.Phase('store',store,None,probe.SITE,specification['task_store'],
                        specification['handles'],probe.TARGET,specification['keys'],visible)
    before = probe.phase_schema('store',phase.handles,phase.keys)
    source = next(row for row in visible if row['handle'] == probe.TARGET)
    phase.execute({'action':'remember','target':probe.TARGET,'key':probe.KEYS[0],
                   'value':specification['expected'][probe.KEYS[0]],'source_id':source['source_id'],
                   'source_quote':source['text']})
    after = probe.phase_schema('store',phase.handles,phase.keys)
    assert before == after
    assert {branch['properties']['action']['enum'][0] for branch in before['oneOf']} == {
        'remember','commit_memory','cancel_memory','done'}
    result = phase.execute({'action':'done'})
    assert result == {'phase_ended':True}  # No gate forces the model to review.
    phase.history.append({'decision':{'action':'done'},'result':result})
    retrieve = probe.Phase('retrieve',MemoryStore(store.path),None,probe.SITE,specification['task_retrieve'],
                           specification['handles'],probe.TARGET,specification['keys'])
    grade = probe.grade_probe(specification,retrieve.store,phase,retrieve,reopened=True,sources_unchanged=True)
    assert grade['passed'] is False
    assert len(phase.successful_proposals) == 1 and phase.successful_remembers == []
    assert any(row['name']=='exact_two_model_stored_facts' and not row['passed'] for row in grade['checks'])


def test_probe_and_actual_ledger_adapter_share_review_contract_without_external_model(tmp_path):
    from experiments.browser_lab import prompt_only
    assert probe.SYSTEM.count(MEMORY_REVIEW_CONTRACT) == 1
    assert prompt_only.protocol().count(MEMORY_REVIEW_CONTRACT) == 1
