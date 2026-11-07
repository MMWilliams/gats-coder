"""Harness acceptance for the isolated model-memory restart experiment.

Requirement/source -> check/pass criterion:
Real persistence boundary/user -> separate MemoryStore instances, same SQLite,
  new task ID, no earlier sources/values/IDs in phase2's first model request.
Actual model-directed use/benchmark integrity -> only explicit remember writes,
  explicit history recall and cited answer count; fixture archives are separate.
Scope/citation accuracy -> foreign handle/site/ID and unsupported quotes fail;
  answer with correct values but forged citations fails final grading.
No oracle feedback -> one grade after both phases stop; no retries/corrections
  from grade results enter model requests. Fixed budgets stop incomplete phases.

These tests use a scripted client and real local SQLite. They do not call any
model and do not establish actual small-model extraction/retrieval competence.
"""
from copy import deepcopy
import json

import pytest

from experiments import browser_memory_recall as probe
from experiments.browser_lab.memory import MemoryStore


class ScriptModel:
    model = probe.MODEL

    def __init__(self, specification, *, answer_target=None, forged_citation=False,
                 try_current_first=False, store_wrong_handle=False):
        self.specification = specification
        self.requests = []
        self.answer_target = answer_target or specification['target']
        self.forged_citation = forged_citation
        self.try_current_first = try_current_first
        self.store_wrong_handle = store_wrong_handle
        self.events = []

    def request(self, path, payload):
        assert path == '/api/chat'
        assert payload['model'] == probe.MODEL and payload['options'] == probe.OPTIONS
        assert payload['think'] is True
        assert payload['truncate'] is False and payload['shift'] is False
        self.requests.append(deepcopy(payload))
        context = json.loads(payload['messages'][-1]['content'])
        phase = context['phase']
        step = len(context['recent_actions'])
        self.events.append((phase, step))
        if phase == 'store':
            if step in (0, 2):
                target = probe.OTHER_HANDLE if self.store_wrong_handle else probe.TARGET
                source = next(source for source in context['incoming_sources'] if source['handle'] == target)
                key = self.specification['keys'][step // 2]
                fixture_source = next(source for source in self.specification['sources']
                                      if source['site'] == probe.SITE and source['handle'] == target)
                decision = {'action': 'remember', 'target': target, 'key': key,
                            'value': fixture_source['values'][key], 'source_id': source['source_id'],
                            'source_quote': source['text']}
            elif step in (1, 3):
                candidate = context['recent_actions'][-1]['result']['candidate']
                decision = {'action': 'commit_memory', 'target': candidate['handle'],
                            'candidate_id': candidate['candidate_id'], 'value': candidate['value'],
                            'value_kind': 'field_fragment' if step == 1 else 'sentence_text',
                            'punctuation_role': 'outside_value' if step == 1 else 'part_of_value',
                            'reason': 'The field boundary is selected from the supporting source clause.'}
            else:
                decision = {'action': 'done'}
        else:
            if step == 0:
                decision = {'action': 'recall', 'target': probe.TARGET,
                            'query': 'delivery address preference', 'history': not self.try_current_first}
            elif self.try_current_first and step == 1:
                decision = {'action': 'recall', 'target': probe.TARGET,
                            'query': 'delivery address preference', 'history': True}
            else:
                recalled = next(entry['result'] for entry in reversed(context['recent_actions'])
                                if entry['decision']['action'] == 'recall' and entry['decision']['history'])
                if not self.try_current_first and step == 1:
                    decision = {'action': 'read_source', 'target': probe.TARGET,
                                'source_id': recalled['sources'][0]['id']}
                else:
                    # Read actual retrieved records, never the fixture's expected
                    # values in phase2. For a failed-store fixture, source text is
                    # available but this simple scripted client declines to infer.
                    facts = {fact['key']: fact for fact in recalled['facts']}
                    decision = {'action': 'answer', 'target': self.answer_target, 'fields': [
                        {'key': key, 'value': facts.get(key, {}).get('value', 'missing'),
                         'source_id': 999999 if self.forged_citation else facts.get(key, {}).get('source_id', 999998)}
                        for key in self.specification['keys']]}
        return {'message': {'content': json.dumps(decision, ensure_ascii=False)}, 'done_reason': 'stop'}


def test_two_phase_protocol_reopens_sqlite_and_withholds_old_context(tmp_path):
    specification = probe.fixture(861)
    client = ScriptModel(specification)
    stores = []

    def factory(path):
        store = MemoryStore(path)
        stores.append(store)
        return store

    output = tmp_path / 'run'
    result = probe.run_probe(output, model=client, seed=861, store_factory=factory)
    assert result['passed'] and result['grade_calls'] == 1
    assert len(stores) == 2 and stores[0] is not stores[1] and stores[0].path == stores[1].path
    assert result['model_successful_remember_calls'] == 2
    assert result['model_successful_candidate_calls'] == result['model_successful_commit_calls'] == 2
    assert result['model_memory_action_counts'] == {'remember': 2, 'commit_memory': 2, 'done': 1, 'recall': 1, 'read_source': 1, 'answer': 1}
    contexts = [json.loads(request['messages'][-1]['content']) for request in client.requests]
    phase2_first = next(context for context in contexts if context['phase'] == 'retrieve')
    assert phase2_first['task_id'] != contexts[0]['task_id']
    assert 'incoming_sources' not in phase2_first and phase2_first['recent_actions'] == []
    first_payload = next(request for request in client.requests
                         if json.loads(request['messages'][-1]['content'])['phase'] == 'retrieve')
    first_text = json.dumps(first_payload['messages'], ensure_ascii=False)
    for source in specification['sources']:
        assert source['text'] not in first_text
        for value in source['values'].values():
            assert value not in first_text
    assert phase2_first['requested_keys'] == specification['keys']
    assert (output / '01-store/decisions.jsonl').exists()
    assert (output / '02-retrieve/decisions.jsonl').exists()
    assert json.loads((output / 'report.json').read_text(encoding='utf-8'))['passed']
    assert {fact['value'] for fact in result['grade']['stored_target_facts']} == set(specification['expected'].values())


def test_other_site_decoy_is_seeded_but_never_shown_or_counted_as_model_memory(tmp_path):
    specification = probe.fixture(862)
    client = ScriptModel(specification)
    result = probe.run_probe(tmp_path / 'run', model=client, seed=862)
    assert result['automatic_source_archives'] == 3
    assert len(result['fixture_seeded_other_site_fact_ids']) == 2
    assert result['model_successful_remember_calls'] == 2
    payloads = json.dumps(client.requests, ensure_ascii=False)
    foreign = next(source for source in specification['sources'] if source['site'] == probe.OTHER_SITE)
    assert probe.OTHER_SITE not in payloads
    assert all(value not in payloads for value in foreign['values'].values())
    assert result['passed']


def test_current_task_recall_is_empty_then_explicit_history_returns_previous_data(tmp_path):
    client = ScriptModel(probe.fixture(863), try_current_first=True)
    result = probe.run_probe(tmp_path / 'run', model=client, seed=863)
    logs = [json.loads(line) for line in (tmp_path / 'run/02-retrieve/decisions.jsonl').read_text(encoding='utf-8').splitlines()]
    assert logs[0]['decision']['history'] is False
    assert logs[0]['result']['facts'] == [] and logs[0]['result']['sources'] == []
    assert logs[1]['decision']['history'] is True and len(logs[1]['result']['facts']) == 2
    assert result['passed']


def phase_fixture(tmp_path, phase='store'):
    specification = probe.fixture(864)
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    visible, _ = probe.prepare_store(store, specification)
    instance = probe.Phase(phase, store, None, probe.SITE,
        specification['task_store'] if phase == 'store' else specification['task_retrieve'],
        specification['handles'], probe.TARGET, specification['keys'], visible if phase == 'store' else None)
    return specification, visible, instance


@pytest.mark.parametrize('change', ['wrong_handle', 'foreign_site_source', 'unknown_citation', 'fabricated_quote', 'fabricated_value'])
def test_remember_rejects_wrong_scope_or_unsupported_citations(tmp_path, change):
    specification, visible, phase = phase_fixture(tmp_path)
    west = next(source for source in visible if source['handle'] == probe.TARGET)
    decision = {'action': 'remember', 'target': probe.TARGET, 'key': probe.KEYS[0],
                'value': specification['expected'][probe.KEYS[0]], 'source_id': west['source_id'],
                'source_quote': west['text']}
    if change == 'wrong_handle':
        decision['target'] = probe.OTHER_HANDLE
    elif change == 'foreign_site_source':
        decision['source_id'] = phase.store.retrieve(probe.OTHER_SITE, probe.TARGET)['sources'][0]['id']
    elif change == 'unknown_citation':
        decision['source_id'] = 999999
    elif change == 'fabricated_quote':
        decision['source_quote'] += ' Invented extra text.'
    else:
        decision['value'] = 'Unstated address'
    with pytest.raises(ValueError):
        phase.execute(decision)
    assert not phase.successful_remembers
    assert phase.store.retrieve(probe.SITE, probe.TARGET)['facts'] == []
    assert phase.store.retrieve(probe.SITE, probe.OTHER_HANDLE)['facts'] == []


def test_read_source_requires_a_previously_retrieved_citation_for_exact_handle(tmp_path):
    _, visible, phase = phase_fixture(tmp_path, 'retrieve')
    west_id = next(source for source in visible if source['handle'] == probe.TARGET)['source_id']
    with pytest.raises(ValueError, match='Recall a citation'):
        phase.execute({'action': 'read_source', 'target': probe.TARGET, 'source_id': west_id})
    phase.execute({'action': 'recall', 'target': probe.TARGET, 'query': 'delivery', 'history': True})
    with pytest.raises(ValueError, match='exact contact'):
        phase.execute({'action': 'read_source', 'target': probe.OTHER_HANDLE, 'source_id': west_id})
    full = phase.execute({'action': 'read_source', 'target': probe.TARGET, 'source_id': west_id})
    assert full['source']['handle'] == probe.TARGET


@pytest.mark.parametrize('failure', ['wrong_answer_handle', 'forged_answer_citation', 'wrong_stored_contact'])
def test_model_errors_fail_post_stop_grading_without_feedback_or_retry(tmp_path, failure):
    specification = probe.fixture(865)
    client = ScriptModel(specification, answer_target=probe.OTHER_HANDLE if failure == 'wrong_answer_handle' else None,
                         forged_citation=failure == 'forged_answer_citation', store_wrong_handle=failure == 'wrong_stored_contact')
    result = probe.run_probe(tmp_path / 'run', model=client, seed=865)
    assert not result['passed'] and result['grade_calls'] == 1
    checks = {check['name']: check['passed'] for check in result['grade']['checks']}
    if failure == 'wrong_answer_handle':
        assert not checks['exact_answer_values_and_handle']
    elif failure == 'forged_answer_citation':
        assert checks['exact_answer_values_and_handle'] and not checks['answer_cites_retrieved_original_sources']
    else:
        assert not checks['exact_two_model_stored_facts'] and not checks['no_unrequested_fact_writes']
    assert len(client.requests) == 8
    assert client.events[-1] == ('retrieve', 2)
    assert all('checks' not in json.loads(request['messages'][-1]['content']) for request in client.requests)


def test_grader_is_called_once_only_after_both_model_phases_end(tmp_path, monkeypatch):
    client = ScriptModel(probe.fixture(866))
    original = probe.grade_probe
    calls = []

    def audited_grade(specification, reopened_store, storing, retrieval, **kwargs):
        assert storing.history[-1]['decision'] == {'action': 'done'}
        assert retrieval.history[-1]['decision']['action'] == 'answer'
        assert len(client.requests) == 8
        calls.append('grade-after-both')
        return original(specification, reopened_store, storing, retrieval, **kwargs)

    monkeypatch.setattr(probe, 'grade_probe', audited_grade)
    result = probe.run_probe(tmp_path / 'run', model=client, seed=866)
    assert calls == ['grade-after-both'] and result['passed']


def test_fixed_decision_bound_records_partial_failure_without_extending_run(tmp_path):
    client = ScriptModel(probe.fixture(867))
    result = probe.run_probe(tmp_path / 'run', model=client, seed=867, max_steps=1)
    assert len(client.requests) == 2
    assert all(phase['steps'] == 1 and phase['stop_reason'] == 'action_limit' for phase in result['phases'])
    assert not result['passed'] and result['grade_calls'] == 1


def test_existing_output_is_not_overwritten_and_fixture_is_repeatable(tmp_path):
    assert probe.fixture(868) == probe.fixture(868)
    assert probe.fixture(868)['expected'] != probe.fixture(869)['expected']
    output = tmp_path / 'existing'
    output.mkdir()
    marker = output / 'preserve.txt'
    marker.write_text('original', encoding='utf-8')
    with pytest.raises(FileExistsError):
        probe.run_probe(output, model=ScriptModel(probe.fixture(868)), seed=868)
    assert marker.read_text(encoding='utf-8') == 'original'
