"""Reference namespace and capability regressions derived from failed SMALL09."""
from copy import deepcopy
from contextlib import closing
import json
import sqlite3
from types import SimpleNamespace

import pytest

from ledger import browser as runtime
from ledger import browser_work as notebook


UI = ('### Page\n- Page URL: https://example.test/tasks\n### Snapshot\n'
      '- paragraph [ref=e1]: public item\n')


def browser_stub(tmp_path):
    browser = runtime.Browser.__new__(runtime.Browser)
    browser.logins = None
    browser._credential_mode = False
    browser.data = SimpleNamespace(output=tmp_path)
    browser._work = None
    browser._work_scope = 'task-scope-not-checkpoint'
    browser._work_observations = 0
    browser._work_observation_chars = 0
    browser.tools = deepcopy(notebook.WORK_TOOLS) + [
        runtime.function_tool('browser_snapshot', 'Observe.', {}, []),
        runtime.function_tool('browser_close', 'Close.', {}, [])]
    browser._call = lambda *_args: {'text': UI}
    return browser


def save(work, count=1):
    source = work.observe(UI, 'browser_snapshot', 'https://example.test')
    work.store([{'key': 'chosen-key', 'note': 'unverified private note', 'status': 'pending',
                 'fields': [{'name': 'literal', 'value': 'public item', 'source_id': source}],
                 'evidence': []}])
    return [work.checkpoint('My summary', 'My next step', ['chosen-key'])
            for _ in range(count)]


def parameters(tools, name='work_read'):
    return next(t['function']['parameters'] for t in tools if t['function']['name'] == name)


def test_empty_metadata_is_lazy_and_current_reads_stay_compatible(tmp_path):
    path = tmp_path/'absent'/'work.sqlite3'
    with notebook.WorkNotebook(path, 'scope') as work:
        result = work.checkpoint_references()
        assert result['checkpoint_ids'] == [] and result['total'] == 0
        assert result['next_offset'] == 0 and result['has_more'] is False
        assert work.call('work_checkpoints', {}) == result
        assert work.read()['records'] == []
    assert not path.parent.exists()


def test_metadata_pages_are_scoped_bounded_and_do_not_expose_records(tmp_path):
    path = tmp_path/'work.sqlite3'
    with notebook.WorkNotebook(path, 'one') as work:
        receipts = save(work, 23)
        legacy = work.checkpoint('Legacy summary', 'Legacy next step')
        with notebook.WorkNotebook(path, 'two') as peer:
            foreign = save(peer)[0]['checkpoint_id']
        first = work.checkpoint_references()
        assert first['checkpoint_ids'] == [r['checkpoint_id'] for r in reversed(receipts[3:])]
        assert first['total'] == 23 and first['next_offset'] == 20 and first['has_more']
        second = work.call('work_checkpoints', {'offset': 20})
        assert second['checkpoint_ids'] == [r['checkpoint_id'] for r in reversed(receipts[:3])]
        assert second['next_offset'] == 23 and not second['has_more']
        assert first['catalog_version'] == second['catalog_version']
        assert set(first) == {'kind', 'checkpoint_ids', 'offset', 'next_offset', 'has_more',
                              'total', 'catalog_version', 'included_checkpoint_id'}
        text = json.dumps(first)
        for forbidden in ('chosen-key', 'unverified private note', 'public item',
                          'pending', 'My summary', 'My next step', foreign, legacy['checkpoint_id']):
            assert forbidden not in text
        assert work.read_checkpoint(legacy['checkpoint_id']) == legacy


def test_pending_reference_is_explicit_and_does_not_change_page_cursor(tmp_path):
    with notebook.WorkNotebook(tmp_path/'work.sqlite3', 'scope') as work:
        receipts = save(work, 21)
        old = receipts[0]['checkpoint_id']
        result = work.checkpoint_references(include_checkpoint_id=old)
        assert len(result['checkpoint_ids']) == 21 and old in result['checkpoint_ids']
        assert result['included_checkpoint_id'] == old and result['next_offset'] == 20
        assert work.checkpoint_references()['included_checkpoint_id'] is None
        with pytest.raises(ValueError):
            work.call('work_checkpoints', {'include_checkpoint_id': old})


@pytest.mark.parametrize('bad,code', [('scope', 'scope_is_not_checkpoint'),
                                     ('missing', 'checkpoint_unavailable')])
def test_invalid_references_are_typed_no_alias_no_archive(tmp_path, bad, code):
    with notebook.WorkNotebook(tmp_path/'absent'/'work.sqlite3', 'scope') as work:
        with pytest.raises(ValueError) as caught:
            work.call('work_read', {'checkpoint_id': bad})
        error = caught.value
        assert type(error).__name__ == 'WorkReferenceError'
        assert error.code == code and error.parameter == 'checkpoint_id'
        assert error.reference_kind == 'checkpoint' and error.deterministic is True
        detail = json.loads(str(error))
        assert detail['kind'] == 'work_reference_error' and detail['code'] == code
        assert 'reference_value' not in detail and len(str(error)) < 800
    assert not (tmp_path/'absent').exists()


def test_foreign_reference_is_indistinguishable_from_unknown(tmp_path):
    with notebook.WorkNotebook(tmp_path/'work.sqlite3', 'one') as first:
        actual = save(first)[0]['checkpoint_id']
        with notebook.WorkNotebook(first.path, 'two') as other:
            errors = []
            for value in (actual, 'invented'):
                with pytest.raises(ValueError) as caught:
                    other.checkpoint_references(include_checkpoint_id=value)
                errors.append(str(caught.value))
            assert errors[0] == errors[1]


def test_no_checkpoints_omits_and_prohibits_argument_without_mutation(tmp_path):
    browser = browser_stub(tmp_path)
    original = deepcopy(browser.tools)
    try:
        schema = parameters(browser.context_tools())
        assert 'checkpoint_id' not in schema.get('properties', {})
        assert runtime._matches_tool_schema({}, runtime._tool_parameters(schema))
        assert not runtime._matches_tool_schema({'checkpoint_id': browser.work.scope},
                                                 runtime._tool_parameters(schema))
        assert browser.tools == original
        assert not (tmp_path/'browser-work.sqlite3').exists()
    finally:
        if browser._work:
            browser._work.close()


def test_paged_menu_and_pending_snapshot_keep_older_ids_usable(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        receipts = save(browser.work, 21)
        old, new = receipts[0]['checkpoint_id'], receipts[-1]['checkpoint_id']
        first = runtime._tool_parameters(parameters(browser.context_tools()))
        assert runtime._matches_tool_schema({'checkpoint_id': new}, first)
        assert not runtime._matches_tool_schema({'checkpoint_id': old}, first)
        browser.call('work_checkpoints', {'offset': 20})
        paged = runtime._tool_parameters(parameters(browser.context_tools()))
        assert runtime._matches_tool_schema({'checkpoint_id': old}, paged)
        browser.context_checkpoint_committed(receipts[-1])
        pending = browser.context_tools()
        assert {t['function']['name'] for t in pending} == {'work_read'}
        assert runtime._matches_tool_schema({'checkpoint_id': new},
                                           runtime._tool_parameters(parameters(pending)))
        assert browser._work_readback_pending
        browser.call('work_read', {'checkpoint_id': new})
        assert not browser._work_readback_pending
    finally:
        browser.work.close()


def test_projection_keeps_caller_restrictions_and_resolves_local_refs(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        receipt = save(browser.work)[0]
        selected = receipt['checkpoint_id']
        caller = runtime.function_tool('work_read', 'Caller owns this.', {}, [])
        caller['function']['parameters'] = {
            'type': 'object', 'additionalProperties': False,
            'properties': {'checkpoint_id': {'$ref': '#/$defs/id'},
                           'key': {'const': 'chosen-key'}},
            '$defs': {'id': {'type': 'string', 'const': selected}}, 'required': ['key']}
        original = deepcopy(caller)
        projected = browser.bind_context_tools([caller])
        schema = runtime._tool_parameters(parameters(projected))
        for args, valid in [({'key': 'chosen-key'}, True),
                            ({'key': 'chosen-key', 'checkpoint_id': selected}, True),
                            ({'key': 'other', 'checkpoint_id': selected}, False),
                            ({'key': 'chosen-key', 'query': 'x'}, False), ({}, False)]:
            assert runtime._matches_tool_schema(args, schema) is valid
        assert caller == original and projected[0]['function']['description'] == 'Caller owns this.'
        runtime.json_tool_schema(projected)
    finally:
        browser.work.close()


def test_projection_forbids_unavailable_argument_even_if_caller_allows_extras(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        caller = runtime.function_tool('work_read', 'Caller.', {}, [])
        caller['function']['parameters'] = {'type': 'object'}
        schema = runtime._tool_parameters(parameters(browser.bind_context_tools([caller])))
        assert runtime._matches_tool_schema({'key': 'arbitrary'}, schema)
        assert not runtime._matches_tool_schema({'checkpoint_id': 'scope'}, schema)
        caller['function']['parameters']['required'] = ['checkpoint_id']
        assert browser.bind_context_tools([caller]) == []
    finally:
        browser.work.close()


def test_bound_runtime_rejects_scope_but_primitive_current_read_is_unchanged(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        browser.bind_context_tools(browser.tools)
        with pytest.raises(ValueError) as caught:
            browser.call('work_read', {'checkpoint_id': browser.work.scope})
        assert getattr(caught.value, 'code', None) == 'scope_is_not_checkpoint'
        assert json.loads(browser.call('work_read', {})['text'])['records'] == []
    finally:
        browser.work.close()


@pytest.mark.parametrize('kwargs', [{'offset': -1}, {'offset': False}, {'limit': 0},
                                    {'limit': 21}, {'limit': True}])
def test_invalid_metadata_paging_never_initializes_storage(tmp_path, kwargs):
    with notebook.WorkNotebook(tmp_path/'absent'/'work.sqlite3', 'scope') as work:
        with pytest.raises(ValueError):
            work.checkpoint_references(**kwargs)
    assert not (tmp_path/'absent').exists()


def test_catalog_changes_after_peer_save_but_bound_valid_id_survives(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        selected = save(browser.work)[0]['checkpoint_id']
        version = browser.work.checkpoint_references()['catalog_version']
        browser.bind_context_tools(browser.tools)
        with notebook.WorkNotebook(browser.work.path, browser.work.scope) as peer:
            save(peer, 21)
        assert browser.work.checkpoint_references()['catalog_version'] != version
        assert selected not in browser.work.checkpoint_references()['checkpoint_ids']
        assert json.loads(browser.call('work_read', {'checkpoint_id': selected})['text'])['records']
        browser.bind_context_tools(browser.tools)
        with pytest.raises(ValueError) as caught:
            browser.call('work_read', {'checkpoint_id': selected})
        assert caught.value.code == 'checkpoint_not_offered'
        page = json.loads(browser.call('work_checkpoints', {'offset': 20})['text'])
        assert selected in page['checkpoint_ids']
        browser.bind_context_tools(browser.tools)
        assert json.loads(browser.call('work_read', {'checkpoint_id': selected})['text'])['records']
    finally:
        browser.work.close()


def test_reference_listing_never_credits_pending_records_and_integrity_still_fails(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        receipt = save(browser.work)[0]
        browser.context_checkpoint_committed(receipt)
        before = dict(browser._work_readback_pending)
        browser.work.checkpoint_references()
        assert browser._work_readback_pending == before
        with closing(sqlite3.connect(browser.work.path)) as db, db:
            row = json.loads(db.execute('SELECT payload FROM work_revisions').fetchone()[0])
            row['note'] = 'Changed after checkpoint'
            db.execute('UPDATE work_revisions SET payload=?', (json.dumps(row),))
        with pytest.raises(ValueError, match='hash integrity') as caught:
            browser.call('work_read', {'checkpoint_id': receipt['checkpoint_id']})
        assert not isinstance(caught.value, notebook.WorkReferenceError)
        assert browser._work_readback_pending == before
        assert getattr(browser, '_work_reference_failure', (None, 0))[1] == 0
    finally:
        browser.work.close()


def test_projection_does_not_add_permission_for_property_caller_forbids(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        selected = save(browser.work)[0]['checkpoint_id']
        caller = runtime.function_tool('work_read', 'Current reads only.', {'key': {'type': 'string'}}, [])
        schema = runtime._tool_parameters(parameters(browser.bind_context_tools([caller])))
        assert not runtime._matches_tool_schema({'checkpoint_id': selected}, schema)
        assert runtime._matches_tool_schema({'key': 'chosen-key'}, schema)
        with pytest.raises(ValueError, match='caller-owned'):
            browser.call('work_read', {'checkpoint_id': selected})
        with pytest.raises(ValueError, match='caller-owned'):
            browser.call('work_checkpoints', {})
    finally:
        browser.work.close()


def test_projection_intersects_const_enum_and_original_property_refs(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        selected = save(browser.work)[0]['checkpoint_id']
        caller = runtime.function_tool('work_read', 'Restricted.', {
            'checkpoint_id': {'type': 'string', 'enum': [selected, 'unavailable']},
            'query': {'$ref': '#/properties/checkpoint_id'}}, [])
        schema = runtime._tool_parameters(parameters(browser.bind_context_tools([caller])))
        assert schema['properties']['checkpoint_id']['enum'] == [selected]
        assert runtime._matches_tool_schema({'query': 'unavailable', 'checkpoint_id': selected}, schema)
        assert not runtime._matches_tool_schema({'query': 'other'}, schema)
        assert not runtime._matches_tool_schema({'checkpoint_id': 'unavailable'}, schema)
    finally:
        browser.work.close()


def test_private_session_preserves_safe_reference_error_type_and_hides_values(tmp_path):
    browser = browser_stub(tmp_path)
    browser._credential_mode = True
    browser.logins = SimpleNamespace(listing=lambda: {'credentials': []})
    browser._scrub_login_artifacts = lambda: None
    browser.redact = lambda value: value.replace('secret-token', '[redacted]')
    try:
        browser.bind_context_tools(browser.tools)
        with pytest.raises(notebook.WorkReferenceError) as caught:
            browser.call('work_read', {'checkpoint_id': browser.work.scope})
        assert caught.value.code == 'scope_is_not_checkpoint'
        with pytest.raises(ValueError) as private:
            browser.call('work_read', {'checkpoint_id': 'secret-token'})
        assert not isinstance(private.value, notebook.WorkReferenceError)
        assert 'secret-token' not in str(private.value)
    finally:
        browser.work.close()


class RecordingWrapper:
    def __init__(self, browser, tools=None):
        self.browser = browser
        self.tools = deepcopy(browser.tools if tools is None else tools)
        self.dispatch = []

    def __getattr__(self, name):
        return getattr(self.browser, name)

    def call(self, name, arguments):
        self.dispatch.append((name, deepcopy(arguments)))
        return self.browser.call(name, arguments)


class ScriptedModel:
    vision = False

    def __init__(self, calls, *, json_mode=False):
        self.calls = iter(calls)
        self.menus = []
        self.json_mode = json_mode

    def chat(self, messages, tools):
        self.menus.append(deepcopy(tools))
        step = next(self.calls)
        if step is None:
            return {'role': 'assistant', 'content': 'Script complete.'}
        if self.json_mode:
            decision = runtime.parse_json_decision({'tool': step[0], 'arguments': step[1]}, tools)
            return {'role': 'assistant', 'content': '', '_ledger_json_content': json.dumps(decision),
                    'tool_calls': [{'function': {'name': decision['tool'],
                                                'arguments': decision['arguments']}}]}
        batch = step if isinstance(step, list) else [step]
        return {'role': 'assistant', 'content': '', 'tool_calls': [
            {'id': f'call-{len(self.menus)}-{i}', 'type': 'function',
             'function': {'name': name, 'arguments': deepcopy(args)}}
            for i, (name, args) in enumerate(batch)]}


@pytest.mark.parametrize('json_mode', [False, True])
def test_agent_projects_caller_schema_for_both_transports(tmp_path, json_mode):
    browser = browser_stub(tmp_path)
    try:
        selected = save(browser.work)[0]['checkpoint_id']
        read = deepcopy(next(t for t in browser.tools if t['function']['name'] == 'work_read'))
        read['function']['parameters']['properties']['key'] = {'const': 'chosen-key'}
        read['function']['parameters']['required'] = ['key']
        wrapper = RecordingWrapper(browser, [read])
        model = ScriptedModel([('work_read', {'key': 'chosen-key', 'checkpoint_id': selected}), None],
                              json_mode=json_mode)
        agent = runtime.BrowserAgent(model, wrapper, max_tools=4)
        assert agent.ask('Read my selected record.') == 'Script complete.'
        assert wrapper.dispatch == [('work_read', {'key': 'chosen-key', 'checkpoint_id': selected})]
        assert [t['function']['name'] for t in model.menus[0]] == ['work_read']
        schema = runtime._tool_parameters(parameters(model.menus[0]))
        assert not runtime._matches_tool_schema({'key': 'other', 'checkpoint_id': selected}, schema)
        assert not runtime._matches_tool_schema({'key': 'chosen-key', 'checkpoint_id': browser.work.scope}, schema)
    finally:
        browser.work.close()


def test_native_caller_rejection_occurs_inside_logged_dispatch(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        read = deepcopy(next(t for t in browser.tools if t['function']['name'] == 'work_read'))
        read['function']['parameters']['properties']['key'] = {'const': 'chosen-key'}
        wrapper = RecordingWrapper(browser, [read])
        model = ScriptedModel([('work_read', {'key': 'other'}), None])
        agent = runtime.BrowserAgent(model, wrapper, max_tools=4)
        assert agent.ask('Use the declared contract.') == 'Script complete.'
        assert wrapper.dispatch == [('work_read', {'key': 'other'})]
        assert 'caller-owned' in agent.messages[-2]['content']
    finally:
        browser.work.close()


def test_exact_reference_loop_stops_after_three_complete_logged_errors(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        args = {'checkpoint_id': browser._work_scope}
        wrapper = RecordingWrapper(browser)
        model = ScriptedModel([('work_read', args)]*10)
        agent = runtime.BrowserAgent(model, wrapper, max_tools=10)
        with pytest.raises(RuntimeError, match='repeated identical invalid checkpoint references') as stopped:
            agent.ask('Read my current notes.')
        assert type(stopped.value).__name__ == 'WorkReferenceLoopError'
        assert stopped.value.attempts == 3
        assert wrapper.dispatch == [('work_read', args)]*3
        assert len(model.menus) == 3
        responses = [m for m in agent.messages if m['role'] == 'tool']
        assert len(responses) == 3 and all('scope_is_not_checkpoint' in m['content'] for m in responses)
        assert agent.messages[-1]['role'] == 'tool'
        assert all(m.get('tool_calls') for m in agent.messages if m['role'] == 'assistant')
    finally:
        browser.work.close()


def test_reference_loop_finishes_entire_batch_before_stopping(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        args = {'checkpoint_id': browser._work_scope}
        wrapper = RecordingWrapper(browser)
        model = ScriptedModel([[('work_read', args)]*3 + [('browser_snapshot', {})]])
        agent = runtime.BrowserAgent(model, wrapper, max_tools=10)
        with pytest.raises(runtime.WorkReferenceLoopError):
            agent.ask('Read current notes.')
        assert len(wrapper.dispatch) == 4
        responses = [m for m in agent.messages if m['role'] == 'tool']
        assert len(responses) == 4 and '### Snapshot' in responses[-1]['content']
    finally:
        browser.work.close()


def test_successful_empty_reads_polls_and_timeouts_do_not_count(tmp_path):
    browser = browser_stub(tmp_path)
    def timeout(*_args):
        raise TimeoutError('Temporary transport timeout')
    browser._call = timeout
    try:
        wrapper = RecordingWrapper(browser)
        calls = [('work_read', {})]*4 + [('work_checkpoints', {})]*4 + [('browser_snapshot', {})]*4
        model = ScriptedModel([*calls, None])
        agent = runtime.BrowserAgent(model, wrapper, max_tools=20)
        assert agent.ask('Inspect the declared sources.') == 'Script complete.'
        assert len(wrapper.dispatch) == 12
        assert getattr(browser, '_work_reference_failure', (None, 0))[1] == 0
    finally:
        browser.work.close()


def test_catalog_change_breaks_exact_failure_identity(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        browser.set_context_usage(0, 120000)
        browser.bind_context_tools(browser.tools)
        for _ in range(2):
            with pytest.raises(notebook.WorkReferenceError):
                browser.call('work_read', {'checkpoint_id': browser.work.scope})
        save(browser.work)
        browser.bind_context_tools(browser.tools)
        with pytest.raises(notebook.WorkReferenceError):
            browser.call('work_read', {'checkpoint_id': browser.work.scope})
        assert browser._work_reference_failure[1] == 1
        assert browser.context_tools()
    finally:
        browser.work.close()


def test_new_user_request_resets_only_error_budget_not_pending_gate(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        receipt = save(browser.work)[0]
        browser.context_checkpoint_committed(receipt)
        pending = dict(browser._work_readback_pending)
        wrapper = RecordingWrapper(browser)
        model = ScriptedModel([('work_read', {'checkpoint_id': browser.work.scope})]*3)
        agent = runtime.BrowserAgent(model, wrapper, max_tools=10)
        with pytest.raises(runtime.WorkReferenceLoopError):
            agent.ask('Read selected notes.')
        assert browser._work_readback_pending == pending
        followup = ScriptedModel([('browser_snapshot', {}),
                                  ('work_read', {'checkpoint_id': receipt['checkpoint_id']}), None])
        agent.model = followup
        assert agent.ask('Use the exact saved checkpoint and read it.') == 'Script complete.'
        assert 'Readback required' in [m for m in agent.messages if m['role'] == 'tool'][-2]['content']
        assert not browser._work_readback_pending
        assert browser._work_readback_checkpoint == receipt['checkpoint_id']
        assert browser.work.read()['records'] and browser._work_reference_failure == (None, 0)
    finally:
        browser.work.close()


def test_successful_catalog_result_stays_offered_when_peer_append_shifts_offset(tmp_path):
    browser = browser_stub(tmp_path)
    try:
        receipts = save(browser.work, 21)
        old = receipts[0]['checkpoint_id']
        browser.bind_context_tools(browser.tools)
        result = json.loads(browser.call('work_checkpoints', {'offset': 20})['text'])
        assert result['checkpoint_ids'] == [old]
        with notebook.WorkNotebook(browser.work.path, browser.work.scope) as peer:
            save(peer, 21)
        assert old not in browser.work.checkpoint_references(offset=20)['checkpoint_ids']
        menu = browser.bind_context_tools(browser.tools)
        assert parameters(menu)['properties']['checkpoint_id']['enum'] == [old]
        assert json.loads(browser.call('work_read', {'checkpoint_id': old})['text'])['records']
        # Stale metadata does not weaken the authoritative scoped read check.
        with closing(sqlite3.connect(browser.work.path)) as db, db:
            db.execute('DELETE FROM work_checkpoints WHERE checkpoint_id=?', (old,))
        with pytest.raises(notebook.WorkReferenceError) as caught:
            browser.call('work_read', {'checkpoint_id': old})
        assert caught.value.code == 'checkpoint_unavailable'
    finally:
        browser.work.close()


@pytest.mark.parametrize('recovery', ['work_read', 'work_checkpoints'])
def test_explicit_successful_reference_recovery_resets_identical_error_budget(tmp_path, recovery):
    browser = browser_stub(tmp_path)
    try:
        args = {'checkpoint_id': browser.work.scope}
        wrapper = RecordingWrapper(browser)
        model = ScriptedModel([('work_read', args)]*2 + [(recovery, {})] +
                              [('work_read', args)]*2 + [None])
        agent = runtime.BrowserAgent(model, wrapper, max_tools=10)
        assert agent.ask('Recover using current notebook operations.') == 'Script complete.'
        assert len(wrapper.dispatch) == 5 and browser._work_reference_failure[1] == 2
    finally:
        browser.work.close()
