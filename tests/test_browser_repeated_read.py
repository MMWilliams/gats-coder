"""Bounded empty-read regression matrix (scripted model, no browser/network IO).

Live failure: 98 unchanged successful empty reads exhausted a 100-tool request.
Check: remind after 3, pause after 6, only after complete tool-call batches.
Progress invariant: changed arguments/output, non-read tools, or records reset it.
Continuity invariant: resume retains exact task/receipts/pins/provider budget.
Run: python -B -m pytest tests/test_browser_repeated_read.py -q --tb=short -W error
"""
from copy import deepcopy
import json
import re
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, BrowserAgent, LocalOllama, function_tool
from ledger.browser_work import WORK_TOOLS


EMPTY = json.dumps({'records': [], 'total': 0, 'offset': 0, 'next_offset': 0,
                    'has_more': False, 'authored_by': 'model', 'verified': False})


def decision(index, *, name='work_read', arguments=None, count=1):
    return {'content': '', 'tool_calls': [
        {'id': f'{index}-{item}', 'function': {'name': name, 'arguments': deepcopy(arguments or {})}}
        for item in range(count)]}


class Notebook:
    logins = None
    tools = deepcopy(WORK_TOOLS) + [function_tool('browser_snapshot', 'Observe', {}, [])]
    def __init__(self, results=None):
        self.calls = []
        self.results = iter(results) if results is not None else None
    def call(self, name, arguments):
        self.calls.append((name, deepcopy(arguments)))
        return {'text': next(self.results) if self.results else EMPTY}


class Model:
    vision = False
    def __init__(self, decisions):
        self.decisions = iter(decisions)
        self.histories = []
    def chat(self, messages, tools, **kwargs):
        self.histories.append(deepcopy(messages))
        return next(self.decisions)
    def new_context_epoch(self):
        raise AssertionError('A repeated read must not reset provider accounting')


def reminders(messages):
    return [m for m in messages if m['role'] == 'user'
            and m['content'].startswith('[LEDGER HOST NOTICE -')]


def assert_template_compatible_notices(messages):
    assert [i for i, m in enumerate(messages) if m['role'] == 'system'] == [0]
    for message in reminders(messages):
        marker, payload = message['content'].split('\n', 1)
        assert 'not a new user request' in marker
        notice = json.loads(payload)
        assert notice['original_task_unchanged'] is True and notice['host_notice'] == 'repeated_read'


def test_identical_empty_reads_remind_once_then_pause_without_finishing():
    notebook = Notebook()
    model = Model([decision(i) for i in range(20)])
    actor = BrowserAgent(model, notebook, max_tools=20, completion_protocol='task_finish-v1')
    reply = actor.ask('Read the original fixture heading.')
    assert len(notebook.calls) == len(model.histories) == 6
    assert actor.context_status['reason'] == 'repeated_read' and actor.context_status['can_resume']
    assert actor.paused and actor.exhausted and 'paused' in reply.lower()
    assert actor.terminal_decision is None and actor.terminal_events == []
    assert len(reminders(actor.messages)) == 1
    assert_template_compatible_notices(actor.messages)
    assert not reminders(model.histories[2]) and len(reminders(model.histories[3])) == 1
    assert 'matching' in reminders(actor.messages)[0]['content'].lower()
    results = [m for m in actor.messages if m['role'] == 'tool']
    assert [m['tool_call_id'] for m in results] == [f'{i}-0' for i in range(6)]
    assert all(m['content'] == EMPTY for m in results)
    assert sum(m['content'] == 'Read the original fixture heading.' for m in actor.messages) == 1
    assert actor.messages[0] == model.histories[0][0]


def test_guard_runs_after_complete_batch_and_keeps_all_actual_receipts():
    notebook = Notebook()
    model = Model([decision(0, count=4), decision(1, count=4), decision(2)])
    actor = BrowserAgent(model, notebook, max_tools=20)
    actor.ask('Read the fixture.')
    assert actor.pause_reason == 'repeated_read' and len(model.histories) == 2
    assert len(notebook.calls) == 8
    assert [m['tool_call_id'] for m in actor.messages if m['role'] == 'tool'] == [
        f'{i}-{j}' for i in range(2) for j in range(4)]
    reminder_index = actor.messages.index(reminders(actor.messages)[0])
    assert actor.messages[reminder_index - 1]['tool_call_id'] == '0-3'
    assert actor.messages[reminder_index + 1]['role'] == 'assistant'


def test_model_can_choose_its_own_honest_finish_after_reminder():
    notebook = Notebook()
    finish = decision(3, name='task_finish', arguments={'status': 'incomplete', 'summary': 'No matching stored records.'})
    model = Model([decision(i) for i in range(3)] + [finish])
    actor = BrowserAgent(model, notebook, completion_protocol='task_finish-v1')
    actor.ask('Read the chosen stored record.')
    assert len(notebook.calls) == 3 and len(model.histories) == 4
    assert not actor.paused and actor.terminal_decision == finish['tool_calls'][0]['function']['arguments']
    assert len(reminders(actor.messages)) == 1


def test_progress_later_in_same_batch_resets_streak_before_pause_boundary():
    notebook = Notebook()
    batch = decision(1, count=3)
    batch['tool_calls'].extend(decision(2, name='browser_snapshot')['tool_calls'])
    model = Model([decision(0, count=3), batch, {'content': 'New observation received.'}])
    actor = BrowserAgent(model, notebook, max_tools=20)
    assert actor.ask('Observe current state.') == 'New observation received.'
    assert not actor.paused and len(notebook.calls) == 7


@pytest.mark.parametrize('change', ['arguments', 'output', 'nonread', 'records', 'tool_error'])
def test_changed_read_or_actual_progress_starts_a_new_streak(change):
    middle = decision(3)
    middle_result = EMPTY
    if change == 'arguments':middle = decision(3, arguments={'query': 'different'})
    elif change == 'output':middle_result = EMPTY + ' '
    elif change == 'nonread':middle = decision(3, name='browser_snapshot')
    elif change == 'records':middle_result = json.dumps({'records': [{'key': 'found'}], 'total': 1, 'has_more': False})
    elif change == 'tool_error':middle_result = 'TOOL ERROR: temporary read failure'
    notebook = Notebook([EMPTY] * 3 + [middle_result] + [EMPTY] * 5)
    model = Model([decision(i) for i in range(3)] + [middle] +
                  [decision(i) for i in range(4, 9)] + [{'content': 'Observed blocker.'}])
    actor = BrowserAgent(model, notebook, max_tools=20)
    assert actor.ask('Keep working when observations change.') == 'Observed blocker.'
    assert not actor.paused and len(notebook.calls) == 9
    assert len(reminders(actor.messages)) == 2


@pytest.mark.parametrize('result', [
    json.dumps({'records': [], 'total': 5, 'has_more': False}),
    json.dumps({'records': [], 'total': 0, 'has_more': True}),
    json.dumps({'records': [], 'total': False, 'has_more': False}),
    'not a notebook receipt',
])
def test_only_successful_zero_matching_record_pages_trigger_guard(result):
    notebook = Notebook([result] * 7)
    model = Model([decision(i) for i in range(7)] + [{'content': 'No usable observation.'}])
    actor = BrowserAgent(model, notebook, max_tools=20)
    assert actor.ask('Read the selected record.') == 'No usable observation.'
    assert not actor.paused and not reminders(actor.messages)


def test_explicit_resume_retains_history_and_gets_one_new_bounded_attempt():
    notebook = Notebook()
    model = Model([decision(i) for i in range(12)])
    actor = BrowserAgent(model, notebook, max_tools=20)
    actor.ask('Original task.')
    assert len(model.histories) == 6 and actor.pause_reason == 'repeated_read'
    retained = deepcopy(actor.messages)
    actor.resume()
    assert len(model.histories) == 12 and actor.pause_reason == 'repeated_read'
    assert actor.messages[:len(retained)] == retained
    assert len(reminders(actor.messages)) == 2
    assert_template_compatible_notices(actor.messages)
    assert sum(m['content'] == 'Original task.' for m in actor.messages) == 1


def test_real_pinned_readback_and_budget_remain_enforced_after_empty_read_pause(tmp_path):
    browser = Browser.__new__(Browser)
    browser.logins = None; browser._credential_mode = False
    browser._work = None; browser._work_scope = 'empty-read-pins'
    browser._work_observations = browser._work_observation_chars = 0
    browser.data = SimpleNamespace(output=tmp_path)
    browser.tools = deepcopy(Notebook.tools)
    browser._call = lambda *args: {'text': '### Page\n- Page URL: https://example.test\n### Snapshot\n- paragraph [ref=e1]: Original exact evidence\n'}
    browser.set_context_usage(0, 120000)
    try:
        text = browser.call('browser_snapshot', {})['text']
        source = re.search(r'^source_id: (\S+)$', text, re.M).group(1)
        browser.call('work_store', {'records': [{'key': 'chosen', 'status': 'pending', 'note': 'Observed',
            'fields': [{'name': 'text', 'value': 'Original exact evidence', 'source_id': source}], 'evidence': []}]})
        receipt = json.loads(browser.call('work_checkpoint', {'summary': 'Retained evidence.',
            'next_step': 'Read exact pins.', 'source_ids': [source], 'record_keys': ['chosen']})['text'])
        browser.context_checkpoint_committed(receipt)
        pins = deepcopy((browser._work_readback_pending, browser._work_source_readback_pending))
        args = {'checkpoint_id': receipt['checkpoint_id'], 'query': 'does-not-match-any-record'}
        model = Model([decision(i, arguments=args) for i in range(10)])
        provider = LocalOllama(thinking=False, output_tokens=2048, context_headroom=2048)
        provider.json_tools = True
        prepared = provider.prepare_request([{'role': 'user', 'content': 'Original task.'}], [])
        budget = provider._budget()
        budget.observe(prepared, {'prompt_eval_count': 100, 'eval_count': 5})
        budget.recovery_attempts = 1; budget.recovery_spent = 100
        before = deepcopy(budget.__dict__)
        model.context_assessment = provider.context_assessment
        actor = BrowserAgent(model, browser, max_tools=20, context_chars=120000)
        actor.ask('Original task.')
        assert actor.pause_reason == 'repeated_read' and len(model.histories) == 6
        assert (browser._work_readback_pending, browser._work_source_readback_pending) == pins
        assert browser._work_readback_checkpoint == receipt['checkpoint_id']
        assert {k: v for k, v in budget.__dict__.items() if k != 'last_assessment'} == {
            k: v for k, v in before.items() if k != 'last_assessment'}
        assert browser.context_readback_required()
        with pytest.raises(ValueError, match='Readback required'):
            browser.call('browser_snapshot', {})
        results = [json.loads(m['content']) for m in actor.messages if m['role'] == 'tool']
        assert len(results) == 6 and all(r['records'] == [] and r['checkpoint_readback']['remaining_count'] == 1 for r in results)
    finally:
        if browser._work is not None:browser.work.close()
