"""Provider pressure, model-authored checkpoint recovery and exact readback.

Scripted model decisions are control-plane checks, not autonomy evidence.
"""
from copy import deepcopy
import json
import re
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, BrowserAgent, function_tool, json_tool_schema
from ledger.browser import _matches_tool_schema, _tool_parameters
from ledger.browser_work import WORK_TOOLS


UI = ('### Page\n- Page URL: https://example.test/work\n### Snapshot\n'
      '- paragraph [ref=e1]: observed item\n')


@pytest.fixture
def browser(tmp_path):
    value = Browser.__new__(Browser)
    value.logins = None
    value._credential_mode = False
    value.data = SimpleNamespace(output=tmp_path)
    value._work = None
    value._work_scope = 'provider-recovery'
    value._work_observations = value._work_observation_chars = 0
    value.tools = deepcopy(WORK_TOOLS) + [function_tool('browser_snapshot', 'Observe.', {}, [])]
    value.native_calls = []
    value.dispatches = []
    value._call = lambda name, args: value.native_calls.append((name, deepcopy(args))) or {'text': UI}
    original = value.call
    def call(name, args):
        value.dispatches.append((name, deepcopy(args)))
        return original(name, args)
    value.call = call
    yield value
    if value._work is not None:
        value.work.close()


def decision(name, arguments, *, identifier='model-call'):
    return {'content': '', 'tool_calls': [{'id': identifier, 'function': {
        'name': name, 'arguments': deepcopy(arguments)}}]}


def names(tools):
    return {tool['function']['name'] for tool in tools}


def observed_source(messages):
    return re.search(r'^source_id: (\S+)$', messages[-1]['content'], re.M).group(1)


def prior_notebook_history(actor, browser):
    # The measured high prompt represents accumulated notebook history, as in
    # SMALL12, not a 21k-token claim about a nearly empty initial conversation.
    # Use actual notebook receipts; checkpoint retirement can remove these
    # complete non-UI groups while keeping the saved records and user text.
    records = [{'key': 'earlier-' + str(i), 'note': 'Earlier unverified work note. '*25,
                'status': 'pending', 'fields': [], 'evidence': []} for i in range(10)]
    receipt = browser.work.store(records)
    actor.messages += [
        {'role': 'assistant', **decision('work_store', {'records': records}, identifier='prior')},
        {'role': 'tool', 'tool_name': 'work_store', 'tool_call_id': 'prior',
         'content': json.dumps(receipt)}]


class BudgetModel:
    vision = False
    def __init__(self):
        self.calls = []
        self.assessments = []
        self.epochs = 0
        self.recovery_calls = 0

    def context_assessment(self, messages, tools, *, recovery=False):
        self.assessments.append((deepcopy(messages), deepcopy(tools), recovery))
        if self.epochs or not self.calls:
            return {'state': 'normal', 'admitted': True, 'telemetry': {'epoch': self.epochs}}
        if self.recovery_calls >= 2:
            return {'state': 'insufficient', 'admitted': False, 'telemetry': {'epoch': 0}}
        return {'state': 'normal' if recovery else 'recovery', 'admitted': recovery,
                'telemetry': {'last_measured_prompt_tokens': 22900, 'epoch': 0}}

    def new_context_epoch(self):
        self.epochs += 1
        self.recovery_calls = 0

    def remember(self, messages, tools, recovery):
        self.calls.append((deepcopy(messages), deepcopy(tools), recovery))
        if recovery:
            self.recovery_calls += 1


def test_measured_pressure_forces_model_checkpoint_then_exact_readback(browser):
    class Model(BudgetModel):
        def chat(self, messages, tools, *, recovery=False):
            self.remember(messages, tools, recovery)
            step = len(self.calls)
            if step == 1:
                return decision('browser_snapshot', {}, identifier='observe')
            if step == 2:
                assert names(tools) == {'work_checkpoint', 'work_store'} and recovery
                self.source = observed_source(messages)
                self.arguments = {'summary': 'My chosen observation.', 'next_step': 'Read it back.',
                                  'source_ids': [self.source]}
                return decision('work_checkpoint', self.arguments, identifier='checkpoint')
            if step == 3:
                assert self.epochs == 1
                assert names(tools) == {'work_source'} and not recovery
                receipt = json.loads(messages[-1]['content'])
                assert receipt['source_ids'] == [self.source]
                assert messages[-2]['tool_calls'][0]['function']['arguments'] == self.arguments
                return decision('work_source', {'source_id': self.source,
                                               'checkpoint_id': receipt['checkpoint_id']})
            if step == 4:
                assert 'browser_snapshot' in names(tools) and not recovery
                return {'content': 'Read my retained source; no external task completion claimed.'}
            raise AssertionError('Unexpected provider request')
    model = Model()
    actor = BrowserAgent(model, browser, max_tools=8, context_chars=120000)
    answer = actor.ask('Inspect the page and preserve the observation.')
    assert answer.startswith('Read my retained source') and not actor.exhausted
    assert model.epochs == 1 and len(model.calls) == 4
    assert browser.native_calls == [('browser_snapshot', {})]
    assert not browser._work_readback_due()
    assert browser.work.read_checkpoint(browser._work_readback_checkpoint)['source_ids'] == [model.source]


@pytest.mark.parametrize('mode', ['mixed', 'invalid', 'ignored'])
def test_failed_or_mixed_recovery_is_bounded_without_mutation_or_epoch(browser, mode):
    class Model(BudgetModel):
        def chat(self, messages, tools, *, recovery=False):
            self.remember(messages, tools, recovery)
            if len(self.calls) == 1:
                return decision('browser_snapshot', {}, identifier='observe')
            assert recovery and names(tools) == {'work_checkpoint', 'work_store'}
            if len(self.calls) == 2:
                self.source = observed_source(messages)
            args = {'summary': 'My checkpoint.', 'next_step': 'Read.', 'source_ids': [self.source]}
            if mode == 'invalid':
                args['source_ids'] = []
            if mode == 'ignored':
                return decision('browser_snapshot', {}, identifier='ignored')
            reply = decision('work_checkpoint', args, identifier='checkpoint')
            if mode == 'mixed':
                reply['tool_calls'] += decision('browser_snapshot', {}, identifier='second')['tool_calls']
            return reply
    model = Model()
    actor = BrowserAgent(model, browser, max_tools=10, context_chars=120000)
    answer = actor.ask('Inspect the page.')
    assert actor.exhausted and 'incomplete' in answer.lower()
    assert len(model.calls) == 3 and model.epochs == 0 and model.recovery_calls == 2
    assert browser.native_calls == [('browser_snapshot', {})]
    assert browser.work.checkpoint_references()['checkpoint_ids'] == []
    assert any('### Snapshot' in m.get('content', '') for m in actor.messages)
    last = actor.messages[-2:] if mode == 'mixed' else actor.messages[-1:]
    assert all(m['role'] == 'tool' and m['content'].startswith('TOOL ERROR') for m in last)


def test_recovery_answer_does_not_turn_into_completion(browser):
    class Model(BudgetModel):
        def chat(self, messages, tools, *, recovery=False):
            self.remember(messages, tools, recovery)
            return (decision('browser_snapshot', {}) if len(self.calls) == 1 else
                    {'content': 'Everything is complete.'})
    model = Model()
    actor = BrowserAgent(model, browser, context_chars=120000)
    answer = actor.ask('Inspect the page.')
    assert actor.exhausted and 'incomplete' in answer.lower()
    assert answer != 'Everything is complete.' and model.epochs == 0
    assert actor.messages[-1]['content'] == 'Everything is complete.'


def test_checkpoint_schema_requires_selection_and_preserves_caller_restrictions(browser):
    browser.set_context_usage(0, 120000)
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    original = deepcopy(browser.tools)
    checkpoint = next(t for t in original if t['function']['name'] == 'work_checkpoint')
    checkpoint['function']['parameters']['properties']['summary']['const'] = 'Caller-approved summary.'
    checkpoint['function']['parameters']['properties']['source_ids']['maxItems'] = 1
    browser.set_provider_context_pressure(True)
    offered = browser.bind_context_tools([checkpoint])
    json_tool_schema(offered)
    schema = _tool_parameters(offered[0]['function']['parameters'])
    good = {'summary': 'Caller-approved summary.', 'next_step': 'Read.', 'source_ids': [source]}
    assert _matches_tool_schema(good, schema)
    assert not _matches_tool_schema({k:v for k,v in good.items() if k != 'source_ids'}, schema)
    assert not _matches_tool_schema({**good, 'source_ids': []}, schema)
    assert not _matches_tool_schema({**good, 'summary': 'Different'}, schema)
    assert not _matches_tool_schema({**good, 'source_ids': [source, 'another']}, schema)
    with pytest.raises(ValueError, match='contract'):
        browser.call('work_checkpoint', {**good, 'summary': 'Different'})
    assert not browser.work.path.exists()
    assert checkpoint == original[next(i for i,t in enumerate(original) if t['function']['name']=='work_checkpoint')]


def test_pending_readback_overrides_provider_checkpoint_pressure(browser):
    browser.set_context_usage(0, 120000)
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    receipt = json.loads(browser.call('work_checkpoint', {'summary': 'Chosen.', 'next_step': 'Read.',
                                                        'source_ids': [source]})['text'])
    browser.context_checkpoint_committed(receipt)
    browser.set_provider_context_pressure(True)
    assert names(browser.context_tools()) == {'work_source'}
    for name in ('work_checkpoint', 'work_store', 'browser_snapshot', 'browser_close'):
        with pytest.raises(ValueError, match='Readback'):
            browser.call(name, {})
    browser.call('work_source', {'source_id': source, 'checkpoint_id': receipt['checkpoint_id'], 'limit': 5})
    assert browser._work_readback_due()
    browser.call('work_source', {'source_id': source, 'checkpoint_id': receipt['checkpoint_id']})
    assert not browser._work_readback_due()


def test_absent_caller_checkpoint_stops_before_another_provider_request(browser):
    browser.tools = [t for t in browser.tools if t['function']['name'] != 'work_checkpoint']
    class Model(BudgetModel):
        def chat(self, messages, tools, *, recovery=False):
            self.remember(messages, tools, recovery)
            assert len(self.calls) == 1
            return decision('browser_snapshot', {})
    model = Model()
    actor = BrowserAgent(model, browser, context_chars=120000)
    answer = actor.ask('Observe the page.')
    assert actor.exhausted and 'incomplete' in answer.lower()
    assert len(model.calls) == 1 and model.epochs == 0


def test_impossible_caller_selection_is_not_widened_to_make_recovery_possible(browser):
    browser.set_context_usage(0, 120000)
    browser.call('browser_snapshot', {})
    browser.set_provider_context_pressure(True)
    restricted = deepcopy(WORK_TOOLS)
    checkpoint = next(t for t in restricted if t['function']['name'] == 'work_checkpoint')
    for field in ('record_keys', 'source_ids'):
        checkpoint['function']['parameters']['properties'][field]['maxItems'] = 0
    before = deepcopy(restricted)
    assert 'work_checkpoint' not in names(browser.bind_context_tools(restricted))
    assert restricted == before
    with pytest.raises(ValueError, match='contract'):
        browser.call('work_checkpoint', {'summary': 'My note.', 'next_step': 'Continue.',
                                        'source_ids': ['model-attempt']})
    assert not browser.work.path.exists()


def test_complex_caller_root_constraints_remain_conjunctive(browser):
    browser.set_context_usage(0, 120000)
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    checkpoint = deepcopy(next(t for t in WORK_TOOLS if t['function']['name']=='work_checkpoint'))
    checkpoint['function']['parameters']['anyOf'] = [
        {'properties': {'summary': {'const': 'Keep this.'}}},
        {'properties': {'next_step': {'const': 'Read now.'}}}]
    before = deepcopy(checkpoint)
    schema = _tool_parameters(browser.bind_context_tools([checkpoint])[0]['function']['parameters'])
    permitted = {'summary': 'Keep this.', 'next_step': 'Read.', 'source_ids': [source]}
    assert _matches_tool_schema(permitted, schema)
    assert not _matches_tool_schema({**permitted, 'summary': 'Not allowed.'}, schema)
    assert not _matches_tool_schema({k:v for k,v in permitted.items() if k != 'source_ids'}, schema)
    assert checkpoint == before
    json_tool_schema(browser.bind_context_tools([checkpoint]))


def test_failed_commit_never_resets_provider_epoch_or_replaces_history(browser):
    class Model(BudgetModel):
        def chat(self, messages, tools, *, recovery=False):
            self.remember(messages, tools, recovery)
            if len(self.calls) == 1:
                return decision('browser_snapshot', {})
            return decision('work_checkpoint', {'summary': 'Chosen source.', 'next_step': 'Read.',
                                               'source_ids': [observed_source(messages)]})
    def reject_commit():
        raise ValueError('Pinned state changed before commit')
    browser.context_checkpoint_committed = reject_commit
    model = Model()
    actor = BrowserAgent(model, browser, context_chars=120000)
    with pytest.raises(ValueError, match='Pinned state changed'):
        actor.ask('Inspect this source.')
    assert model.epochs == 0
    assert len(actor.messages) == 6
    assert actor.messages[2]['tool_calls'][0]['function']['name'] == 'browser_snapshot'
    assert actor.messages[4]['tool_calls'][0]['function']['name'] == 'work_checkpoint'
    assert actor.messages[-1]['role'] == 'tool'


def test_explicit_user_clear_resets_provider_epoch_without_bypassing_readback(browser):
    browser.set_context_usage(0, 120000)
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    receipt = json.loads(browser.call('work_checkpoint', {'summary': 'Chosen.', 'next_step': 'Read.',
                                                        'source_ids': [source]})['text'])
    browser.context_checkpoint_committed(receipt)
    pending = deepcopy(browser._work_source_readback_pending)
    browser.set_provider_context_pressure(True)
    model = BudgetModel()
    model.recovery_calls = 2
    actor = BrowserAgent(model, browser, context_chars=120000)
    actor._provider_recovery = True
    actor.exhausted = True
    actor.messages += [{'role': 'user', 'content': 'Old request.'}]
    actor.clear()
    assert model.epochs == 1 and model.recovery_calls == 0
    assert not actor.exhausted and not actor._provider_recovery
    assert [m['role'] for m in actor.messages] == ['system']
    assert browser._work_source_readback_pending == pending
    assert names(browser.context_tools()) == {'work_source'}
    with pytest.raises(ValueError, match='Readback'):
        browser.call('browser_snapshot', {})


@pytest.mark.parametrize('json_mode', [False, True])
def test_actual_local_provider_budget_recovers_with_native_and_json_receipts(browser, json_mode):
    from ledger.browser import LocalOllama
    client = LocalOllama(thinking=False)
    client.json_tools = json_mode
    requests = []
    chosen = {}

    def request(path, payload):
        assert path == '/api/chat'
        requests.append(deepcopy(payload))
        step = len(requests)
        if step == 1:
            name, arguments = 'browser_snapshot', {}
        elif step == 2:
            assert payload['options']['num_predict'] == 2048
            if not json_mode:
                assert names(payload['tools']) == {'work_checkpoint', 'work_store'}
            chosen['source'] = observed_source(payload['messages'])
            name, arguments = 'work_checkpoint', {
                'summary': 'Preserve my observed source.', 'next_step': 'Read the exact saved view.',
                'source_ids': [chosen['source']]}
            chosen['arguments'] = deepcopy(arguments)
        elif step == 3:
            assert client.budget_telemetry()['assessment']['telemetry']['epoch'] == 1
            receipt = json.loads(payload['messages'][-1]['content'])
            assert receipt['source_ids'] == [chosen['source']]
            if not json_mode:
                assert names(payload['tools']) == {'work_source'}
            name, arguments = 'work_source', {'source_id': chosen['source'],
                                             'checkpoint_id': receipt['checkpoint_id']}
        elif step == 4:
            message = {'content': json.dumps({'answer': 'Retained and read the source.'})
                       if json_mode else 'Retained and read the source.'}
            return {'message': message, 'prompt_eval_count': 1000, 'eval_count': 20}
        else:
            raise AssertionError('No extra provider request authorized by this script')
        message = ({'content': json.dumps({'tool': name, 'arguments': arguments})} if json_mode
                   else decision(name, arguments, identifier='call-' + str(step)))
        return {'message': message, 'prompt_eval_count': 21000 if step == 1 else 1000,
                'eval_count': 100}

    client.request = request
    actor = BrowserAgent(client, browser, max_tools=8, context_chars=120000)
    prior_notebook_history(actor, browser)
    assert client.context_assessment(actor.messages, browser.tools)['state'] == 'normal'
    answer = actor.ask('Inspect this page and preserve its source.')
    assert answer == 'Retained and read the source.' and not actor.exhausted, client.budget_telemetry()
    assert len(requests) == 4
    assert client.budget_telemetry()['assessment']['telemetry']['epoch'] == 1
    assert browser.native_calls == [('browser_snapshot', {})]
    assert not browser._work_readback_due()
    assert browser.dispatches[1] == ('work_checkpoint', chosen['arguments'])
    assert all(p['truncate'] is False and p['shift'] is False for p in requests)
    assert [p['options']['num_predict'] for p in requests] == [8192, 2048, 8192, 8192]


def test_actual_unknown_recovery_usage_stops_before_checkpoint_dispatch(browser):
    from ledger.browser import LocalOllama
    client = LocalOllama(thinking=False)
    requests = []
    def request(path, payload):
        requests.append(deepcopy(payload))
        if len(requests) == 1:
            return {'message': decision('browser_snapshot', {}),
                    'prompt_eval_count': 21000, 'eval_count': 100}
        assert len(requests) == 2 and payload['options']['num_predict'] == 2048
        return {'message': decision('work_checkpoint', {'summary': 'My source.', 'next_step': 'Read.',
                                                        'source_ids': [observed_source(payload['messages'])]})}
    client.request = request
    actor = BrowserAgent(client, browser, context_chars=120000)
    prior_notebook_history(actor, browser)
    answer = actor.ask('Inspect this page.')
    assert actor.exhausted and 'incomplete' in answer.lower()
    assert len(requests) == 2 and browser.dispatches == [('browser_snapshot', {})], client.budget_telemetry()
    assert browser.work.checkpoint_references()['checkpoint_ids'] == []
    assert client.budget_telemetry()['assessment']['telemetry']['epoch'] == 0


@pytest.mark.parametrize('output_tokens,headroom', [(8192, 0), (2048, 2048)], ids=['probe', 'remote'])
def test_greedy_retention_cannot_livelock_checkpoint_and_readback(browser, output_tokens, headroom):
    # small24 (2026-11-11): a model that retains every source at a forced
    # checkpoint must read them all back, which refills the context, so the
    # next menu is the checkpoint again and no browser action ever runs.
    # Page sizes are small24's snapshots and the filler tools give the
    # prompt its 29-tool weight; token rates are small24's measured ones
    # (0.22 per byte of instructions and tools, 0.35 per byte of conversation).
    from ledger.browser import LocalOllama
    PAGES = 6
    browser.tools += [function_tool('browser_extra_%d' % i, 'Unused browser action. ' * 28, {}, [])
                      for i in range(27)]
    sizes = [10000, 4000, 4000, 4000, 4000, 4000]
    served = []

    def page(name, args):
        index = len(served)
        served.append(index)
        head = ('### Page\n- Page URL: https://example.test/work?page=%d\n### Snapshot\n' % index)
        line = '- listitem [ref=e%d]: person %d on page %d, contact detail\n'
        body = ''.join(line % (i, i, index) for i in range(sizes[index] // 50))
        return {'text': head + body}
    browser._call = page

    client = LocalOllama(thinking=False, output_tokens=output_tokens, context_headroom=headroom)
    sources, dropped, events, prompts = {}, set(), [], []

    def request(path, payload):
        messages, tools = payload['messages'], {t['function']['name']: t for t in payload['tools']}
        last = messages[-1]
        found = re.search(r'^source_id: (\S+)$', str(last.get('content')), re.M)
        if last['role'] == 'tool' and found and found.group(1) not in sources:
            sources[found.group(1)] = len(last['content'])
        fixed = len(json.dumps([messages[0], payload['tools']]).encode())
        usage = {'prompt_eval_count': int(.22 * fixed + .35 * len(json.dumps(messages[1:]).encode())),
                 'eval_count': 80}
        prompts.append(usage['prompt_eval_count'])
        pending = tools.get('work_source', {}).get('function', {}).get('parameters', {}).get('properties', {})
        if 'browser_snapshot' in tools:
            if len(served) == PAGES:
                return {'message': {'content': 'Saw every page.'}, **usage}
            events.append('S')
            name, arguments = 'browser_snapshot', {}
        elif 'enum' in pending.get('checkpoint_id', {}):
            events.append('R')
            name, arguments = 'work_source', {'source_id': pending['source_id']['enum'][0],
                                             'checkpoint_id': pending['checkpoint_id']['enum'][0]}
        elif 'work_read' in tools and 'work_checkpoint' not in tools:
            events.append('R')
            receipt = next(json.loads(m['content']) for m in reversed(messages)
                           if m.get('tool_name') == 'work_checkpoint')
            name, arguments = 'work_read', {'key': 'progress', 'checkpoint_id': receipt['checkpoint_id']}
        else:
            assert 'work_checkpoint' in tools, sorted(tools)
            if ''.join(events).rstrip('R').endswith('C') and events[-1] == 'R':
                events.append('LIVELOCK')
                return {'message': {'content': 'No browser action was possible.'}, **usage}
            arguments = {'summary': 'Keeping every page I saw.', 'next_step': 'Open the next page.'}
            refused = re.search(r'budget (\d+)', str(last.get('content')))
            if events[-1] == 'W':
                arguments['record_keys'] = ['progress']
            elif events[-1] == 'C' and refused:
                # Greedy but responsive: keeps the newest sources that fit the stated
                # budget, or saves a small progress record when none fits.
                # Scale its own size notes to the host's reported total.
                selected = [s for s in sources if s not in dropped]
                total = int(re.search(r'= (\d+) characters', last['content']).group(1))
                scale = total / sum(sources[s] for s in selected)
                room, kept = int(refused.group(1)), []
                for source in reversed(selected):
                    if sources[source] * scale <= room:
                        kept.append(source)
                        room -= sources[source] * scale
                dropped.update(s for s in sources if s not in kept)
                if not kept:
                    events.append('W')
                    name, arguments = 'work_store', {'records': [{
                        'key': 'progress', 'note': 'Read %d pages so far.' % len(served),
                        'status': 'pending', 'evidence': [], 'fields': [{
                            'name': 'last_page', 'value': 'page %d' % (len(served) - 1),
                            'source_id': list(sources)[-1]}]}]}
                    return {'message': decision(name, arguments, identifier='call-%d' % len(events)), **usage}
            if 'record_keys' not in arguments:
                arguments['source_ids'] = [s for s in sources if s not in dropped]
            events.append('C')
            name = 'work_checkpoint'
        return {'message': decision(name, arguments, identifier='call-%d' % len(events)), **usage}

    client.request = request
    actor = BrowserAgent(client, browser, max_tools=60, context_chars=400000)
    answer = actor.ask('Read all six directory pages.')
    trace = ' '.join(events)
    assert 'LIVELOCK' not in events, trace
    assert answer == 'Saw every page.' and not actor.exhausted, (trace, answer)
    assert len(served) == PAGES, trace
    assert max(prompts) + output_tokens <= 32768, (max(prompts), trace)


def test_over_cap_checkpoint_names_sizes_and_commits_nothing(browser):
    actor = BrowserAgent(BudgetModel(), browser, context_chars=120000)
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    arguments = {'summary': 'Keep the page.', 'next_step': 'Continue.', 'source_ids': [source]}
    browser.set_provider_readback_cap(10)
    with pytest.raises(ValueError, match=r'= \d+ characters, budget 10\. Largest selected source: '
                                         + re.escape(source)):
        browser.call('work_checkpoint', arguments)
    assert browser.work.checkpoint_references()['checkpoint_ids'] == []
    browser.set_provider_readback_cap(None)
    receipt = json.loads(browser.call('work_checkpoint', arguments)['text'])
    assert browser.work.checkpoint_references()['checkpoint_ids'] == [receipt['checkpoint_id']]
    assert actor.messages[0]['role'] == 'system'


def test_provider_pressure_admits_work_store_but_no_browser_action(browser):
    source = re.search(r'^source_id: (\S+)$', browser.call('browser_snapshot', {})['text'], re.M).group(1)
    browser.set_context_usage(0, 120000)
    browser.set_provider_context_pressure(True)
    assert names(browser.context_tools()) == {'work_checkpoint', 'work_store'}
    browser.call('work_store', {'records': [{'key': 'seen', 'note': 'Observed item.', 'status': 'pending',
                                             'evidence': [], 'fields': [{'name': 'item', 'value': 'observed item',
                                                                         'source_id': source}]}]})
    with pytest.raises(ValueError, match='only work_store and a sole work_checkpoint'):
        browser.call('browser_snapshot', {})
    assert [name for name, _ in browser.dispatches].count('browser_snapshot') == 2
    assert browser.native_calls == [('browser_snapshot', {})]
