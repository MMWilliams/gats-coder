"""Pending raw source arguments are model-authored and caller-constrained."""
from copy import deepcopy
from contextlib import closing
import json
import re
import sqlite3
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, BrowserAgent, LocalOllama, function_tool
from ledger.browser import _matches_tool_schema, _tool_parameters, json_tool_schema
from ledger.browser_work import WORK_TOOLS

UI = '### Page\n- Page URL: https://example.test/items\n### Snapshot\n- paragraph [ref=e1]: literal item\n'


@pytest.fixture
def browser(tmp_path):
    b = Browser.__new__(Browser)
    b.logins = None
    b._credential_mode = False
    b._work = None
    b._work_scope = 'pinned-source-contract'
    b._work_observations = b._work_observation_chars = 0
    b.data = SimpleNamespace(output=tmp_path)
    b.tools = deepcopy(WORK_TOOLS) + [function_tool('browser_snapshot', 'Observe UI.', {}, [])]
    b._call = lambda *_: {'text': UI}
    b.set_context_usage(0, 120000)
    yield b
    if b._work is not None:
        b.work.close()


def setup_pins(b, *, two=False, records=False):
    sources = []
    for _ in range(3):
        text = b.call('browser_snapshot', {})['text']
        sources.append(re.search(r'^source_id: (\S+)$', text, re.M).group(1))
    selected = sources[:2] if two else sources[:1]
    if records:
        b.call('work_store', {'records': [{'key': 'chosen', 'note': 'My claim.', 'status': 'pending',
            'fields': [{'name': 'literal', 'value': 'literal item', 'source_id': sources[0]}], 'evidence': []}]})
    arguments = {'summary': 'Retain my inputs.', 'next_step': 'Read their pinned views.', 'source_ids': selected}
    if records:
        arguments['record_keys'] = ['chosen']
    receipt = json.loads(b.call('work_checkpoint', arguments)['text'])
    b.context_checkpoint_committed(receipt)
    return sources, receipt['checkpoint_id']


def source_tool(tools):
    return next(t for t in tools if t['function']['name'] == 'work_source')


def valid(source, cp, **extra):
    return {'source_id': source, 'checkpoint_id': cp, **extra}


@pytest.mark.parametrize('bad', ['missing_cp', 'wrong_cp', 'missing_source', 'unrelated_source', 'canonical', 'null_view'])
def test_pending_source_rejects_bad_args_inside_call_before_notebook(browser, monkeypatch, bad):
    sources, cp = setup_pins(browser)
    args = valid(sources[0], cp)
    if bad == 'missing_cp': args.pop('checkpoint_id')
    elif bad == 'wrong_cp': args['checkpoint_id'] = 'checkpoint-not-current'
    elif bad == 'missing_source': args.pop('source_id')
    elif bad == 'unrelated_source': args['source_id'] = sources[-1]
    elif bad == 'canonical': args['view'] = 'canonical'
    else: args['view'] = None
    original_args = deepcopy(args)
    accesses, dispatches = [], []
    original = browser.work.call
    def notebook(name, values):
        accesses.append((name, deepcopy(values)))
        return original(name, values)
    monkeypatch.setattr(browser.work, 'call', notebook)
    def wrapper(name, values):
        dispatches.append((name, deepcopy(values)))
        return browser.call(name, values)
    with pytest.raises(ValueError, match='[Pp]inned.*[Rr]eadback|[Rr]eadback.*checkpoint_id'):
        wrapper('work_source', args)
    assert accesses == [] and dispatches == [('work_source', original_args)]
    assert args == original_args and browser._work_source_readback_pending


def test_pending_source_schema_requires_exact_current_pin_without_defaults(browser):
    sources, cp = setup_pins(browser, two=True)
    tools = browser.bind_context_tools(browser.context_tools())
    schema = _tool_parameters(source_tool(tools)['function']['parameters'])
    assert {'source_id', 'checkpoint_id'} <= set(schema['required'])
    assert schema['properties']['checkpoint_id']['enum'] == [cp]
    assert schema['properties']['source_id']['enum'] == sources[:2]
    for source in sources[:2]:
        assert _matches_tool_schema(valid(source, cp), schema)
        assert _matches_tool_schema(valid(source, cp, view='raw'), schema)
    assert not _matches_tool_schema({'source_id': sources[0]}, schema)
    assert not _matches_tool_schema(valid(sources[-1], cp), schema)
    assert not _matches_tool_schema(valid(sources[0], cp, view='canonical'), schema)
    assert not any('default' in schema['properties'][k] for k in ('source_id', 'checkpoint_id', 'view'))
    compiled = json_tool_schema(tools)
    assert _matches_tool_schema({'tool': 'work_source', 'arguments': valid(sources[0], cp)}, compiled)
    assert not _matches_tool_schema({'tool': 'work_source', 'arguments': {'source_id': sources[0]}}, compiled)


@pytest.mark.parametrize('restriction', ['cp_const', 'source_enum', 'cp_absent', 'required_canonical', 'required_false_view', 'allof_cp', 'false_root'])
def test_pending_source_obvious_caller_exclusion_omits_reader(browser, restriction):
    sources, cp = setup_pins(browser)
    tool = deepcopy(source_tool(browser.tools))
    schema = tool['function']['parameters']
    if restriction == 'cp_const': schema['properties']['checkpoint_id']['const'] = 'other'
    elif restriction == 'source_enum': schema['properties']['source_id']['enum'] = [sources[-1]]
    elif restriction == 'cp_absent': schema['properties'].pop('checkpoint_id')
    elif restriction in ('required_canonical', 'required_false_view'):
        schema['properties']['view'] = {'const': 'canonical'} if restriction == 'required_canonical' else False
        schema['required'].append('view')
    elif restriction == 'allof_cp':
        schema['allOf'] = [{'properties': {'checkpoint_id': {'const': 'other'}}}]
    else: tool['function']['parameters'] = False
    before = deepcopy(tool)
    assert browser.bind_context_tools([tool]) == []
    assert tool == before
    with pytest.raises(ValueError):
        browser.call('work_source', valid(sources[0], cp))


@pytest.mark.parametrize('view_constraint', [{'const': 'canonical'}, False])
def test_pending_source_optional_caller_view_can_remain_omitted(browser, monkeypatch, view_constraint):
    sources, cp = setup_pins(browser)
    tool = deepcopy(source_tool(browser.tools))
    tool['function']['parameters']['properties']['view'] = view_constraint
    before = deepcopy(tool)
    projected = browser.bind_context_tools([tool])
    schema = _tool_parameters(source_tool(projected)['function']['parameters'])
    args = valid(sources[0], cp)
    assert _matches_tool_schema(args, schema)
    assert not _matches_tool_schema({**args, 'view': 'raw'}, schema)
    assert not _matches_tool_schema({**args, 'view': 'canonical'}, schema)
    seen = []
    original = browser.work.call
    def notebook(name, values):
        seen.append(deepcopy(values)); return original(name, values)
    monkeypatch.setattr(browser.work, 'call', notebook)
    result = json.loads(browser.call('work_source', args)['text'])
    assert seen == [args] and 'view' not in seen[0] and result['view'] == 'raw'
    assert not browser._work_source_readback_pending and tool == before


def test_pending_source_preserves_refs_allof_limits_and_exact_args(browser):
    sources, cp = setup_pins(browser, two=True)
    tool = deepcopy(source_tool(browser.tools)); schema = tool['function']['parameters']
    schema['$defs'] = {'source': {'type': 'string', 'enum': [sources[1]]}}
    schema['properties']['source_id'] = {'$ref': '#/$defs/source'}
    schema['allOf'] = [{'properties': {'limit': {'maximum': 4}}}]
    before = deepcopy(tool)
    projected = _tool_parameters(source_tool(browser.bind_context_tools([tool]))['function']['parameters'])
    assert _matches_tool_schema(valid(sources[1], cp, limit=4), projected)
    assert not _matches_tool_schema(valid(sources[0], cp, limit=4), projected)
    assert not _matches_tool_schema(valid(sources[1], cp, limit=5), projected)
    assert tool == before
    with pytest.raises(ValueError): browser.call('work_source', valid(sources[1], cp, limit=5))
    args = valid(sources[1], cp, offset=2, limit=4)
    result = json.loads(browser.call('work_source', args)['text'])
    assert result['text'] == UI[2:6] and result['offset'] == 2
    assert args == valid(sources[1], cp, offset=2, limit=4)


@pytest.mark.parametrize('caller_schema', [True, {}, {'type': ['object', 'array']}])
def test_pending_source_contract_conjoins_object_type(browser, caller_schema):
    sources, cp = setup_pins(browser)
    tool = deepcopy(source_tool(browser.tools))
    tool['function']['parameters'] = caller_schema
    schema = _tool_parameters(source_tool(browser.bind_context_tools([tool]))['function']['parameters'])
    assert _matches_tool_schema(valid(sources[0], cp), schema)
    assert not _matches_tool_schema(7, schema)
    assert not _matches_tool_schema([], schema)


@pytest.mark.parametrize('caller_schema', [{'type': 'array'}, {'allOf': [{'type': 'string'}]}])
def test_pending_source_obvious_nonobject_caller_schema_omits_reader(browser, caller_schema):
    setup_pins(browser)
    tool = deepcopy(source_tool(browser.tools))
    tool['function']['parameters'] = caller_schema
    assert browser.bind_context_tools([tool]) == []


def test_pending_source_completed_pin_rejects_stale_menu_and_keeps_other_pins(browser, monkeypatch):
    sources, cp = setup_pins(browser, two=True, records=True)
    stale = browser.bind_context_tools(browser.context_tools())
    browser.call('work_read', {'key': 'chosen'})  # Current exact record semantics are unchanged.
    browser.call('work_source', valid(sources[0], cp))
    pending = deepcopy(browser._work_source_readback_pending)
    original = browser.work.call; seen = []
    def notebook(name, values): seen.append(name); return original(name, values)
    monkeypatch.setattr(browser.work, 'call', notebook)
    with pytest.raises(ValueError, match='[Pp]inned.*[Rr]eadback|[Rr]eadback.*checkpoint_id'):
        browser.call('work_source', valid(sources[0], cp))
    assert seen == [] and browser._work_source_readback_pending == pending
    current = source_tool(browser.bind_context_tools(stale))['function']['parameters']
    assert current['properties']['source_id']['enum'] == [sources[1]]
    browser.call('work_source', valid(sources[1], cp))
    assert not browser._work_readback_due()
    browser.bind_context_tools(browser.tools)
    assert json.loads(browser.call('work_source', {'source_id': sources[0], 'view': 'canonical'})['text'])['view'] == 'canonical'
    assert json.loads(browser.call('work_source', {'source_id': sources[0]})['text'])['view'] == 'raw'


def test_pending_source_old_valid_checkpoint_rejects_before_reference_lookup(browser, monkeypatch):
    sources, old = setup_pins(browser)
    browser.call('work_source', valid(sources[0], old))
    receipt = json.loads(browser.call('work_checkpoint', {'summary': 'Retain the same bytes again.',
        'next_step': 'Read the new explicit pin.', 'source_ids': [sources[0]]})['text'])
    browser.context_checkpoint_committed(receipt)
    browser.bind_context_tools(browser.context_tools())
    before = deepcopy(browser._work_source_readback_pending)
    def forbidden_lookup(**_kwargs):
        pytest.fail('Invalid current-phase references must reject before metadata lookup')
    monkeypatch.setattr(browser.work, 'checkpoint_references', forbidden_lookup)
    with pytest.raises(ValueError, match='Pinned source readback'):
        browser.call('work_source', valid(sources[0], old))
    assert browser._work_source_readback_pending == before


def test_pending_source_caller_subset_does_not_expand_after_its_pin_completes(browser):
    sources, cp = setup_pins(browser, two=True)
    caller = deepcopy(source_tool(browser.tools))
    caller['function']['parameters']['properties']['source_id']['const'] = sources[0]
    browser.tools = [caller]
    browser.bind_context_tools(browser.tools)
    browser.call('work_source', valid(sources[0], cp))
    before = deepcopy(browser.tools)
    assert browser.bind_context_tools(browser.tools) == []
    assert browser.tools == before and list(browser._work_source_readback_pending) == [sources[1]]
    class Model:
        def chat(self, *_args): pytest.fail('Empty caller intersection must stop before provider')
    actor = BrowserAgent(Model(), browser, context_chars=120000)
    answer = actor.ask('Continue my retained reads.')
    assert actor.exhausted and 'incomplete' in answer.lower()


def test_pending_source_clear_preserves_explicit_ordered_choices_without_reading(browser, monkeypatch):
    sources, cp = setup_pins(browser, two=True)
    calls = []
    monkeypatch.setattr(browser, 'call', lambda *args: calls.append(args))
    actor = BrowserAgent(SimpleNamespace(), browser)
    actor.clear()
    schema = source_tool(browser.bind_context_tools(browser.context_tools()))['function']['parameters']
    assert schema['properties']['source_id']['enum'] == sources[:2]
    assert schema['properties']['checkpoint_id']['enum'] == [cp]
    assert 'checkpoint_id' in schema['required'] and calls == []


def test_pending_source_archive_corruption_keeps_pins_and_coverage_unchanged(browser):
    sources, cp = setup_pins(browser)
    args = valid(sources[0], cp)
    browser.call('work_source', {**args, 'limit': 4})
    pins = deepcopy(browser._work_source_readback_pending)
    pages = deepcopy(browser._work_source_readback_pages)
    with closing(sqlite3.connect(browser.work.path)) as db, db:
        value = json.loads(db.execute('SELECT payload FROM work_sources WHERE source_id=?', (sources[0],)).fetchone()[0])
        value['text'] += 'tampered'
        db.execute('UPDATE work_sources SET payload=? WHERE source_id=?', (json.dumps(value), sources[0]))
    with pytest.raises(ValueError, match='integrity|hash|source'):
        browser.call('work_source', args)
    assert browser._work_source_readback_pending == pins and browser._work_source_readback_pages == pages


@pytest.mark.parametrize('json_mode', [False, True])
def test_pending_source_actual_native_json_agent_authors_full_pin_arguments(browser, json_mode):
    sources, cp = setup_pins(browser)
    client = LocalOllama(thinking=False); client.json_tools = json_mode
    requests, dispatched = [], []
    original = browser.call
    def call(name, args): dispatched.append((name, deepcopy(args))); return original(name, args)
    browser.call = call
    def request(path, payload):
        assert path == '/api/chat'; requests.append(deepcopy(payload)); step = len(requests)
        if step <= 2:
            schema = payload['format'] if json_mode else _tool_parameters(source_tool(payload['tools'])['function']['parameters'])
            args = valid(sources[0], cp, offset=0 if step == 1 else 5)
            if step == 1: args['limit'] = 5
            check = lambda values: _matches_tool_schema({'tool': 'work_source', 'arguments': values}, schema) if json_mode else _matches_tool_schema(values, schema)
            assert check(args) and not check({'source_id': sources[0]})
            assert browser._work_source_readback_pending
            name = 'work_source'
        elif step == 3:
            assert not browser._work_readback_due(); name, args = 'browser_snapshot', {}
        else:
            assert step == 4
            return {'message': {'content': json.dumps({'answer': 'Read retained input.'}) if json_mode else 'Read retained input.'},
                    'prompt_eval_count': 1000, 'eval_count': 10}
        message = {'content': json.dumps({'tool': name, 'arguments': args})} if json_mode else {'content': '', 'tool_calls': [
            {'id': str(step), 'function': {'name': name, 'arguments': args}}]}
        return {'message': message, 'prompt_eval_count': 1000, 'eval_count': 40}
    client.request = request
    actor = BrowserAgent(client, browser, max_tools=4, context_chars=120000)
    assert actor.ask('Read my retained inputs and resume observation.') == 'Read retained input.'
    assert not actor.exhausted and len(requests) == 4
    assert dispatched == [('work_source', valid(sources[0], cp, offset=0, limit=5)),
                          ('work_source', valid(sources[0], cp, offset=5)), ('browser_snapshot', {})]
