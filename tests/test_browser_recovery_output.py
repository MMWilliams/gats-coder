"""small25 (2026-11-11): a rejected store in provider recovery spent the
recovery output pool, the retry was clamped to the leftover 306 tokens, cut at
that limit, and the cut ended the task. Fixes: no recovery output pool (1), a
cut JSON decision is a recoverable error (2), and a checkpoint keeps records,
not raw sources those records already cite (3)."""
from copy import deepcopy
import json
import re

import pytest

from ledger.browser import BrowserAgent, LocalOllama
from test_browser_provider_recovery import browser, observed_source, prior_notebook_history  # noqa: F401


def reply(name, arguments, *, prompt=1000, output=100, cut=False):
    content = json.dumps({'tool': name, 'arguments': arguments})
    if cut:
        content = content[:len(content) // 2]
    return {'message': {'content': content}, 'prompt_eval_count': prompt, 'eval_count': output,
            'done_reason': 'length' if cut else 'stop'}


def test_rejected_recovery_store_does_not_starve_or_end_the_retry(browser):
    client = LocalOllama(thinking=False, output_tokens=2048, context_headroom=2048)
    client.json_tools = True
    requests, chosen = [], {}

    def request(path, payload):
        requests.append(deepcopy(payload))
        step = len(requests)
        if step == 1:
            return reply('browser_snapshot', {}, prompt=21000)
        if step == 2:
            chosen['source'] = observed_source(payload['messages'])
            bad = {'records': [{'key': 'people', 'note': 'All people.', 'status': 'pending', 'evidence': [],
                                'fields': [{'name': 'person', 'value': 'not on the page',
                                            'source_id': chosen['source']}]}]}
            return reply('work_store', bad, output=1742)
        if step == 3:
            return reply('work_store', {'records': []}, output=payload['options']['num_predict'], cut=True)
        if step == 4:
            chosen['notice'] = payload['messages'][-1]['content']
            return reply('work_checkpoint', {'summary': 'Keep my page.', 'next_step': 'Read it back.',
                                             'source_ids': [chosen['source']]})
        if step == 5:
            receipt = json.loads(payload['messages'][-1]['content'])
            return reply('work_source', {'source_id': chosen['source'], 'checkpoint_id': receipt['checkpoint_id']})
        return {'message': {'content': json.dumps({'answer': 'Kept the page.'})},
                'prompt_eval_count': 1000, 'eval_count': 20}

    client.request = request
    actor = BrowserAgent(client, browser, max_tools=10, context_chars=120000)
    prior_notebook_history(actor, browser)
    answer = actor.ask('Inspect this page and keep it.')
    # Fix 1: the retry gets the normal output limit, not 2048 - 1742 = 306.
    assert requests[2]['options']['num_predict'] == 2048
    # Fix 2: the cut decision went back to the model; nothing ran for it.
    assert 'cut at 2048' in chosen['notice'] and 'fewer records' in chosen['notice']
    assert [name for name, _ in browser.dispatches] == ['browser_snapshot', 'work_store', 'work_checkpoint',
                                                        'work_source']
    assert answer == 'Kept the page.' and not actor.exhausted, (answer, client.budget_telemetry())


def test_three_cut_decisions_pause_resumably_without_dispatch(browser):
    client = LocalOllama(thinking=False, output_tokens=2048)
    client.json_tools = True
    client.request = lambda path, payload: reply('browser_snapshot', {}, output=2048, cut=True)
    actor = BrowserAgent(client, browser, context_chars=120000)
    actor.ask('Inspect this page.')
    assert actor.paused and actor.pause_reason == 'invalid_decision'
    assert browser.dispatches == []


def store(browser, source, key='person', value='observed item'):
    browser.call('work_store', {'records': [{'key': key, 'note': 'Seen.', 'status': 'pending', 'evidence': [],
                                             'fields': [{'name': 'item', 'value': value, 'source_id': source}]}]})


def forced(browser):
    browser.set_context_usage(0, 120000)
    browser.set_provider_context_pressure(True)


def test_ordinary_checkpoint_may_keep_a_record_with_its_source(browser):
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    store(browser, source)
    browser.call('work_checkpoint', {'summary': 'Keep.', 'next_step': 'Go on.', 'record_keys': ['person'],
                                     'source_ids': [source]})
    assert len(browser.work.checkpoint_references()['checkpoint_ids']) == 1


def test_forced_checkpoint_rejects_raw_source_already_cited_by_a_record(browser):
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    store(browser, source)
    forced(browser)
    with pytest.raises(ValueError, match=r'%s is cited by stored record\(s\) person' % re.escape(source)):
        browser.call('work_checkpoint', {'summary': 'Keep.', 'next_step': 'Go on.', 'source_ids': [source]})
    assert browser.work.checkpoint_references()['checkpoint_ids'] == []
    browser.call('work_checkpoint', {'summary': 'Keep.', 'next_step': 'Go on.', 'record_keys': ['person']})
    assert len(browser.work.checkpoint_references()['checkpoint_ids']) == 1


def test_notes_only_checkpoint_points_to_cited_store(browser):
    browser.call('browser_snapshot', {})
    browser.call('work_store', {'records': [{'key': 'page1', 'note': 'Page 1 has 5 people.', 'status': 'pending',
                                             'evidence': [], 'fields': []}]})
    with pytest.raises(ValueError, match='work_store'):
        browser.call('work_checkpoint', {'summary': 'Keep.', 'next_step': 'Go on.', 'record_keys': ['page1']})


def test_forced_checkpoint_rejects_raw_source_cited_as_evidence(browser):
    text = browser.call('browser_snapshot', {})['text']
    source = re.search(r'^source_id: (\S+)$', text, re.M).group(1)
    browser.call('work_store', {'records': [{'key': 'seen', 'note': 'Seen.', 'status': 'pending', 'fields': [],
                                             'evidence': [{'source_id': source, 'quote': 'observed item'}]}]})
    forced(browser)
    with pytest.raises(ValueError, match='cited by stored record'):
        browser.call('work_checkpoint', {'summary': 'Keep.', 'next_step': 'Go on.', 'source_ids': [source]})
    assert browser.work.checkpoint_references()['checkpoint_ids'] == []


def native(name, arguments, step, *, prompt=1000):
    return {'message': {'content': '', 'tool_calls': [{'id': 'call-%d' % step, 'function': {
        'name': name, 'arguments': arguments}}]}, 'prompt_eval_count': prompt, 'eval_count': 100}


def test_storing_on_every_recovery_attempt_still_ends_in_a_checkpoint(browser):
    # small26 (2026-11-12): the model chose work_store on all 3 recovery
    # attempts, never checkpointed, and the envelope ran out. Fix B: the last
    # attempt offers only work_checkpoint.
    client = LocalOllama(thinking=False, output_tokens=2048, context_headroom=2048)
    menus, keys, chosen = [], [], {}

    def request(path, payload):
        tools = {tool['function']['name'] for tool in payload['tools']}
        menus.append(tools)
        step = len(menus)
        if step == 1:
            return native('browser_snapshot', {}, step, prompt=26000)
        if step == 2:
            chosen['source'] = observed_source(payload['messages'])
        if 'browser_snapshot' in tools:
            return {'message': {'content': 'Done.'}, 'prompt_eval_count': 1000, 'eval_count': 20}
        if 'work_store' in tools:
            keys.append('person%d' % step)
            return native('work_store', {'records': [{
                'key': keys[-1], 'note': 'Seen.', 'status': 'pending', 'evidence': [],
                'fields': [{'name': 'item', 'value': 'observed item', 'source_id': chosen['source']}]}]}, step)
        if 'work_checkpoint' in tools:
            return native('work_checkpoint', {'summary': 'Keep people.', 'next_step': 'Read them back.',
                                              'record_keys': list(keys)}, step)
        if 'work_read' in tools:
            receipt = next(json.loads(m['content']) for m in reversed(payload['messages'])
                           if m.get('tool_name') == 'work_checkpoint')
            chosen['reads'] = chosen.get('reads', 0) + 1
            return native('work_read', {'key': keys[chosen['reads'] - 1],
                                        'checkpoint_id': receipt['checkpoint_id']}, step)
        raise AssertionError(sorted(tools))

    client.request = request
    actor = BrowserAgent(client, browser, max_tools=12, context_chars=120000)
    prior_notebook_history(actor, browser)
    answer = actor.ask('Inspect this page and keep it.')
    assert 'work_store' in menus[1] and 'work_store' in menus[2], menus
    assert menus[3] == {'work_checkpoint'}, menus
    assert len(browser.work.checkpoint_references()['checkpoint_ids']) == 1
    assert answer == 'Done.' and not actor.exhausted, (answer, menus, client.budget_telemetry())


def test_final_recovery_attempt_rejects_work_store(browser):
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    browser.set_context_usage(0, 120000)
    browser.set_provider_context_pressure(True, final=True)
    with pytest.raises(ValueError, match='work_checkpoint'):
        store(browser, source)
    browser.set_provider_context_pressure(False)
    store(browser, source)
