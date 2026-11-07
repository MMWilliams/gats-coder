"""Production browser capture, local notebook and explicit checkpoint integration."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import closing
import json
import re
import threading
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, BrowserAgent, json_tool_schema, runtime_ready
from ledger.browser_credentials import SessionCredentials


def payload(result):
    return json.loads(result['text'])


@pytest.fixture
def observed_site():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            body = b'''<!doctype html><title>Notebook source</title><main>
              <p>Avery Noor: avery@example.test</p>
              <p>private.user@example.test</p>
              <label>Message<textarea></textarea></label>
              <button>Save</button></main>'''
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def cited_record(source):
    return {'key': 'observed-email', 'note': 'Observed source email', 'status': 'pending',
            'fields': [{'name': 'email', 'value': 'avery@example.test',
                        'source_id': source, 'quote': 'avery@example.test'}], 'evidence': []}


@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_production_browser_sources_and_notebook_reopen_are_exact(tmp_path, observed_site):
    from ledger.browser_work import WORK_TOOL_NAMES, WorkNotebook
    with Browser(tmp_path, headless=True) as browser:
        assert WORK_TOOL_NAMES <= {tool['function']['name'] for tool in browser.tools}
        assert len(json_tool_schema(browser.tools)['oneOf']) == len(browser.tools) + 1
        observed = browser.call('browser_navigate', {'url': observed_site})['text']
        source = re.search(r'^source_id: (\S+)$', observed, re.MULTILINE).group(1)
        scope = browser.work.scope
        browser.call('work_store', {'records': [cited_record(source)]})
        second = browser.call('browser_snapshot', {})['text']
        uncited = re.search(r'^source_id: (\S+)$', second, re.MULTILINE).group(1)
        checkpoint = payload(browser.call('work_checkpoint', {
            'summary': 'Stored the observed email.', 'next_step': 'Read the stored email.'}))
        assert browser.work.validate_checkpoint(checkpoint)
    with closing(WorkNotebook(tmp_path / 'browser-work.sqlite3', scope)) as reopened:
        record = reopened.call('work_read', {'key': 'observed-email'})
        assert 'avery@example.test' in json.dumps(record)
        saved = reopened.call('work_source', {'source_id': source})
        assert 'Avery Noor' in json.dumps(saved) and 'avery@example.test' in json.dumps(saved)
        with pytest.raises(ValueError):
            reopened.call('work_source', {'source_id': uncited})
        assert not reopened.validate_checkpoint(checkpoint), 'Persisted receipt alone must not retire new history'


@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_actual_agent_retains_source_then_reads_all_pages_before_resuming_ui(tmp_path, observed_site):
    class SourceModel:
        vision = False
        json_tools = False

        def __init__(self):
            self.phase, self.source, self.checkpoint, self.offset = 0, None, None, 0

        def chat(self, messages, tools):
            def call(name, args):
                return {'content': '', 'thinking': 'My explicit source-retention step.',
                        'tool_calls': [{'id': 'source-step-'+str(len(messages)),
                                        'function': {'name': name, 'arguments': args}}]}
            if self.phase == 0:
                self.phase = 1
                return call('browser_navigate', {'url': observed_site})
            if self.phase == 1:
                self.source = re.search(r'^source_id: (\S+)$', messages[-1]['content'], re.MULTILINE).group(1)
                self.phase = 2
                return call('work_checkpoint', {'summary': 'Retain the actual page input.',
                    'next_step': 'Read my saved source before interacting.', 'source_ids': [self.source]})
            if self.phase == 2:
                self.checkpoint = json.loads(messages[-1]['content'])['checkpoint_id']
                self.phase = 3
                return call('work_source', {'source_id': self.source, 'checkpoint_id': self.checkpoint, 'limit': 25})
            if self.phase == 3:
                self.offset = json.loads(messages[-1]['content'])['next_offset']
                self.phase = 4
                return call('browser_navigate', {'url': observed_site})
            if self.phase == 4:
                assert 'Readback required' in messages[-1]['content']
                self.phase = 5
                return call('work_source', {'source_id': self.source, 'checkpoint_id': self.checkpoint,
                                           'offset': self.offset})
            if self.phase == 5:
                page = json.loads(messages[-1]['content'])
                if page['has_more']:
                    self.offset = page['next_offset']
                    return call('work_source', {'source_id': self.source, 'checkpoint_id': self.checkpoint,
                                               'offset': self.offset})
                self.phase = 6
                return call('browser_navigate', {'url': observed_site})
            assert '### Snapshot' in messages[-1]['content']
            return {'content': 'Read the preserved input and revisited the page.'}

    with Browser(tmp_path, headless=True) as browser:
        agent = BrowserAgent(SourceModel(), browser, max_tools=12)
        assert agent.ask('Preserve and reread this page before returning to it.') == (
            'Read the preserved input and revisited the page.')
        assert not browser._work_readback_due()
        assert not browser.work.read()['records'], 'No facts or record keys were selected by the controller'


@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_private_session_memory_uses_only_redacted_same_origin_ui(tmp_path, observed_site):
    from ledger.browser_work import WORK_TOOL_NAMES
    credentials = SessionCredentials()
    credentials.add('practice', observed_site, 'private.user@example.test', 'private-secret-phrase')
    with Browser(tmp_path, headless=True, logins=credentials) as browser:
        assert WORK_TOOL_NAMES <= {tool['function']['name'] for tool in browser.tools}
        text = browser.call('browser_navigate', {'url': observed_site})['text']
        assert 'private.user@example.test' not in text
        source = re.search(r'^source_id: (\S+)$', text, re.MULTILINE).group(1)
        browser.call('work_store', {'records': [cited_record(source)]})
        saved = browser.call('work_source', {'source_id': source})['text']
        assert 'private.user@example.test' not in saved
        assert 'private-secret-phrase' not in saved
        with pytest.raises(ValueError):
            browser.call('data_export', {'dataset': 'x', 'filename': 'x.csv'})
    assert b'private.user@example.test' not in (tmp_path / 'browser-work.sqlite3').read_bytes()
    assert b'private-secret-phrase' not in (tmp_path / 'browser-work.sqlite3').read_bytes()


def test_actual_agent_retires_only_after_its_explicit_notebook_checkpoint(tmp_path):
    from ledger.browser_work import WORK_TOOLS, WorkNotebook
    from ledger.browser import function_tool

    notebook = WorkNotebook(tmp_path / 'notes.sqlite3', 'integration')
    class BrowserDouble:
        work = notebook
        tools = [function_tool('browser_snapshot', 'Observe UI', {}, [])] + WORK_TOOLS
        def call(self, name, args):
            if name == 'browser_snapshot':
                text = '### Page\n- Page URL: https://example.test\n### Snapshot\n- paragraph: Avery Noor avery@example.test'
                source = notebook.observe(text, name, 'https://example.test')
                return {'text': text + '\n\n### Ledger observation\nsource_id: ' + source + '\nobservations_since_checkpoint: 1\n'}
            return {'text': json.dumps(notebook.call(name, args))}

    class Model:
        vision = False
        step = 0
        def chat(self, messages, _tools):
            def call(name, args):
                return {'content': '', 'thinking': 'Keep the observed fact in my explicit notebook.',
                        'tool_calls': [{'id': 'call-' + str(self.step),
                                        'function': {'name': name, 'arguments': args}}]}
            self.step += 1
            if self.step == 1:
                return call('browser_snapshot', {})
            if self.step == 2:
                source = re.search(r'^source_id: (\S+)$', messages[-1]['content'], re.MULTILINE).group(1)
                return call('work_store', {'records': [cited_record(source)]})
            if self.step == 3:
                return call('work_checkpoint', {'summary': 'Stored one observed email.', 'next_step': 'Retrieve it.'})
            if self.step == 4:
                assert any(m.get('role') == 'user' and m.get('content') == 'Store and retrieve the visible email.' for m in messages)
                assert not any(m.get('tool_name') == 'work_store' for m in messages), 'Explicit checkpoint should retire old tool groups'
                return call('work_read', {'key': 'observed-email'})
            assert 'avery@example.test' in messages[-1]['content']
            return {'content': 'Stored and retrieved the exact observed email.'}
    try:
        agent = BrowserAgent(Model(), BrowserDouble(), max_tools=20)
        assert agent.ask('Store and retrieve the visible email.') == 'Stored and retrieved the exact observed email.'
    finally:
        notebook.close()


def test_large_observations_get_early_cue_and_exact_bounded_sources(tmp_path):
    browser = Browser.__new__(Browser)
    browser.logins = None
    browser._credential_mode = False
    browser.data = SimpleNamespace(output=tmp_path)
    browser._work = None
    browser._work_scope = 'large-observations'
    browser._work_observations = 0
    browser._work_observation_chars = 0
    text = '### Page\n- Page URL: https://example.test\n### Snapshot\n- paragraph: ' + 'x' * 25000
    try:
        first = browser._observe_for_work('browser_snapshot', {'text': text})['text']
        assert len(first) < 18000 and 'Checkpoint due:' not in first
        second = browser._observe_for_work('browser_snapshot', {'text': text})['text']
        assert len(second) < 18000 and 'observations_since_checkpoint: 2' in second
        assert 'Checkpoint due:' in second
        source = re.search(r'^source_id: (\S+)$', second, re.MULTILINE).group(1)
        raw = browser.work._observations[source]['text']
        assert second.startswith(raw) and '[Truncated:' in raw
        receipt = payload(browser._work_call('work_checkpoint', {'summary': 'Explicit state.', 'next_step': 'Continue.'}))
        assert browser.work.validate_checkpoint(receipt)
        assert browser._work_observations == 2, 'A stored bookmark alone cannot imply history retirement'
        browser.context_checkpoint_committed()
        assert browser._work_observations == browser._work_observation_chars == 0
    finally:
        browser.work.close()


def test_historical_source_reads_do_not_age_current_structured_controls():
    from copy import deepcopy
    observation = {'role': 'tool', 'tool_name': 'browser_snapshot', 'content': json.dumps({
        'observation': {'url': 'https://example.test', 'text': 'Current UI',
                        'controls': [{'ref': 'actual-current'}]}, 'incoming_source_citations': []})}
    source = {'role': 'tool', 'tool_name': 'work_source', 'content': json.dumps({
        'text': '### Snapshot\n- textbox "Historical field" [ref=stale]'})}
    agent = BrowserAgent(SimpleNamespace(), SimpleNamespace(tools=[]))
    agent.messages += [deepcopy(observation), deepcopy(source), deepcopy(source)]
    agent._compact_observations()
    assert agent.messages[1] == observation


@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_managed_browser_pauses_before_rpc_until_explicit_checkpoint_retirement(tmp_path, observed_site):
    with Browser(tmp_path, headless=True) as browser:
        browser.set_context_usage(1000, 120000)
        observed = browser.call('browser_navigate', {'url': observed_site})['text']
        source = re.search(r'^source_id: (\S+)$', observed, re.MULTILINE).group(1)
        for _ in range(7):
            browser.call('browser_snapshot', {})
        calls = []
        native = browser.server.call_result
        def record(name, args):
            calls.append(name)
            return native(name, args)
        browser.server.call_result = record
        assert {tool['function']['name'] for tool in browser.context_tools()} <= {
            'work_store', 'work_read', 'work_source', 'work_checkpoint', 'work_checkpoints'}
        with pytest.raises(ValueError, match='checkpoint'):
            browser.call('browser_click', {'target': 'button'})
        assert calls == [], 'No UI operation can run during context maintenance'
        assert browser.call('work_read', {})['text']
        with pytest.raises(ValueError, match='record_keys'):
            browser.call('work_checkpoint', {'summary': 'Prose only.', 'next_step': 'Act.'})
        browser.call('work_store', {'records': [cited_record(source)]})
        receipt = payload(browser.call('work_checkpoint', {
            'summary': 'I observed the current form.', 'next_step': 'Continue from fresh UI.',
            'record_keys': ['observed-email']}))
        assert browser.work.validate_checkpoint(receipt)
        with pytest.raises(ValueError, match='checkpoint'):
            browser.call('browser_snapshot', {})
        browser.context_checkpoint_committed(receipt)
        with pytest.raises(ValueError, match='Readback'):
            browser.call('browser_snapshot', {})
        browser.call('work_read', {'key': 'observed-email'})
        assert any(tool['function']['name'] == 'browser_click' for tool in browser.context_tools())
        browser.call('browser_snapshot', {})
        assert calls == ['browser_snapshot']
        browser.set_context_usage(100000, 120000)
        with pytest.raises(ValueError, match='checkpoint'):
            browser.call('browser_snapshot', {})


@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_actual_agent_recovers_from_real_browser_context_pause(tmp_path, observed_site):
    class Model:
        vision = False
        step = 0
        source = None
        def chat(self, messages, _tools):
            self.step += 1
            def call(name, args):
                return {'content': '', 'tool_calls': [{'id': 'step-' + str(self.step),
                        'function': {'name': name, 'arguments': args}}]}
            if self.step == 1:
                return call('browser_navigate', {'url': observed_site})
            if self.step <= 8:
                return call('browser_snapshot', {})
            if self.step == 9:
                self.source = re.search(r'^source_id: (\S+)$', messages[-1]['content'], re.MULTILINE).group(1)
                return call('browser_click', {'target': 'button'})
            if self.step == 10:
                assert 'Checkpoint required' in messages[-1]['content']
                assert all(tool['function']['name'] in {'work_store', 'work_read', 'work_source', 'work_checkpoint', 'work_checkpoints'} for tool in _tools)
                return call('work_store', {'records': [cited_record(self.source)]})
            if self.step == 11:
                return call('work_checkpoint', {'summary': 'I inspected the form; the paused click did not execute.',
                                                'next_step': 'Read fresh current UI.', 'record_keys': ['observed-email']})
            if self.step == 12:
                assert messages[-1]['tool_name'] == 'work_checkpoint'
                assert len(messages) < 10, 'Explicit checkpoint must retire the old tool groups'
                assert not any(tool['function']['name'] == 'browser_snapshot' for tool in _tools)
                return call('work_read', {'key': 'observed-email'})
            if self.step == 13:
                assert any(tool['function']['name'] == 'browser_snapshot' for tool in _tools)
                return call('browser_snapshot', {})
            assert '### Snapshot' in messages[-1]['content'] and not messages[-1]['content'].startswith('TOOL ERROR')
            return {'content': 'Resumed after my explicit checkpoint.'}
    with Browser(tmp_path, headless=True) as browser:
        agent = BrowserAgent(Model(), browser, max_tools=20)
        assert agent.ask('Inspect this form and maintain your working state.') == 'Resumed after my explicit checkpoint.'
        assert browser._work_observations == 1


@pytest.mark.parametrize('json_mode', [False, True])
@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_actual_browser_reference_catalog_and_readback_across_transports(tmp_path, observed_site, json_mode):
    """Real Chromium/SQLite and real client encoding; scripted provider, no inference."""
    from copy import deepcopy
    from ledger.browser import LocalOllama, _matches_tool_schema, _tool_parameters

    client = LocalOllama()
    client.json_tools = json_mode
    requests = []
    selected = None

    def request(path, body):
        nonlocal selected
        assert path == '/api/chat'
        requests.append(deepcopy(body))
        step = len(requests)
        messages = body['messages']
        if json_mode:
            branches = body['format']['oneOf'][:-1]
            menu = {branch['properties']['tool']['enum'][0]: branch['properties']['arguments']
                    for branch in branches}
        else:
            menu = {t['function']['name']: t['function']['parameters'] for t in body['tools']}
        if step == 1:
            assert 'checkpoint_id' not in menu['work_read']['properties']
            decision = {'tool': 'browser_navigate', 'arguments': {'url': observed_site}}
        elif step == 2:
            source = re.search(r'^source_id: (\S+)$', messages[-1]['content'], re.MULTILINE).group(1)
            decision = {'tool': 'work_store', 'arguments': {'records': [cited_record(source)]}}
        elif step == 3:
            decision = {'tool': 'work_checkpoint', 'arguments': {
                'summary': 'Stored one observed field.', 'next_step': 'Read the chosen record.',
                'record_keys': ['observed-email']}}
        elif step == 4:
            selected = json.loads(messages[-1]['content'])['checkpoint_id']
            assert set(menu) == {'work_read', 'work_source'}
            assert menu['work_read']['properties']['checkpoint_id']['enum'] == [selected]
            decision = {'tool': 'work_read', 'arguments': {'checkpoint_id': selected}}
        elif step == 5:
            assert 'browser_snapshot' in menu and 'work_checkpoints' in menu
            assert json.loads(messages[-1]['content'])['records'][0]['fields']['email'] == 'avery@example.test'
            decision = {'tool': 'work_checkpoints', 'arguments': {}}
        elif step == 6:
            metadata = json.loads(messages[-1]['content'])
            assert metadata['checkpoint_ids'] == [selected]
            assert 'avery@example.test' not in messages[-1]['content']
            decision = {'tool': 'work_read', 'arguments': {'checkpoint_id': selected}}
        else:
            decision = {'answer': 'Read the explicitly selected historical record.'}
        if 'tool' in decision:
            assert _matches_tool_schema(decision['arguments'], _tool_parameters(menu[decision['tool']]))
        if json_mode:
            return {'message': {'content': json.dumps(decision), 'thinking': 'Scripted protocol state.'}}
        if 'answer' in decision:
            return {'message': {'content': decision['answer']}}
        return {'message': {'content': '', 'tool_calls': [{'id': 'reference-' + str(step),
            'function': {'name': decision['tool'], 'arguments': decision['arguments']}}]}}

    client.request = request
    with Browser(tmp_path, headless=True) as browser:
        agent = BrowserAgent(client, browser, max_tools=10)
        assert agent.ask('Inspect this local form and retain the observed email.') == 'Read the explicitly selected historical record.'
        assert len(requests) == 7 and not browser._work_readback_pending
        assert browser.work.read(checkpoint_id=selected)['records'][0]['key'] == 'observed-email'
        assert [m['content'] for m in agent.messages if m['role'] == 'user'] == [
            'Inspect this local form and retain the observed email.']


def test_dynamic_admission_cannot_expand_a_callers_filtered_tool_roster():
    from ledger.browser import function_tool
    ui = function_tool('browser_snapshot', 'Read UI', {}, [])
    forbidden = function_tool('browser_evaluate', 'Unfiltered inner tool', {}, [])
    class FilteredBrowser:
        tools = [ui]
        def context_tools(self):
            return [ui, forbidden]
    class Model:
        vision = False
        def chat(self, _messages, tools):
            assert tools == [ui]
            return {'content': 'Only the caller-authorized UI tool was available.'}
    assert BrowserAgent(Model(), FilteredBrowser()).ask('Inspect the UI.') == 'Only the caller-authorized UI tool was available.'


@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_actual_agent_recovers_citation_errors_before_sole_checkpoint_resumes_ui(tmp_path, observed_site):
    class Model:
        vision = False
        step = 0
        source = None

        def chat(self, messages, tools):
            self.step += 1
            names = {tool['function']['name'] for tool in tools}

            def call(name, args):
                return {'content': '', 'tool_calls': [{'id': 'recovery-' + str(self.step),
                        'function': {'name': name, 'arguments': args}}]}

            if self.step == 1:
                return call('browser_navigate', {'url': observed_site})
            if self.step <= 8:
                return call('browser_snapshot', {})
            if self.step == 9:
                self.source = re.search(r'^source_id: (\S+)$', messages[-1]['content'], re.MULTILINE).group(1)
            if self.step in (9, 10):
                invalid = cited_record(self.source)
                invalid['fields'][0]['quote'] = 'invented evidence'
                return call('work_store', {'records': [invalid]})
            if self.step == 11:
                assert 'work_store' not in names
                assert 'records[0].fields[0]' in messages[-1]['content']
                return call('work_store', {'records': [cited_record(self.source)]})
            if self.step == 12:
                assert 'recovery required' in messages[-1]['content']
                return call('work_source', {'source_id': 'not-a-source'})
            if self.step == 13:
                assert 'work_store' not in names and 'browser_snapshot' not in names
                return call('work_source', {'source_id': self.source})
            if self.step == 14:
                assert 'work_store' in names and 'browser_snapshot' not in names
                assert 'avery@example.test' in messages[-1]['content']
                item = cited_record(self.source)
                del item['fields'][0]['quote']
                return call('work_store', {'records': [item]})
            if self.step == 15:
                # Saving a checkpoint in a mixed call batch must not retire or resume.
                return {'content': '', 'tool_calls': [
                    {'id': 'mixed-checkpoint', 'function': {'name': 'work_checkpoint',
                     'arguments': {'summary': 'Model stored the observed email.', 'next_step': 'Read fresh UI.',
                                   'record_keys': ['observed-email']}}},
                    {'id': 'mixed-read', 'function': {'name': 'work_read', 'arguments': {'key': 'observed-email'}}}]}
            if self.step == 16:
                assert 'browser_snapshot' not in names
                assert any('invented evidence' in str(message) for message in messages)
                return call('work_checkpoint', {'summary': 'Model stored its chosen email; failed writes changed nothing.',
                                                'next_step': 'Read fresh UI before acting.',
                                                'record_keys': ['observed-email']})
            if self.step == 17:
                assert 'browser_snapshot' not in names
                assert not any('invented evidence' in str(message) for message in messages)
                assert len(messages) < 12
                return {'content': '', 'tool_calls': [
                    {'id': 'premature-ui', 'function': {'name': 'browser_snapshot', 'arguments': {}}},
                    {'id': 'retained-read', 'function': {'name': 'work_read', 'arguments': {'key': 'observed-email'}}}]}
            if self.step == 18:
                assert 'Readback required' in messages[-2]['content']
                assert 'browser_snapshot' in names
                return call('browser_snapshot', {})
            assert '### Snapshot' in messages[-1]['content']
            return {'content': 'Recovered using the exact source and my explicit checkpoint.'}

    with Browser(tmp_path, headless=True) as browser:
        agent = BrowserAgent(Model(), browser, max_tools=25)
        assert agent.ask('Store the observed email and keep explicit progress.') == (
            'Recovered using the exact source and my explicit checkpoint.')
        assert browser._work_observations == 1
        saved = payload(browser.call('work_read', {'key': 'observed-email'}))['records'][0]
        assert saved['fields']['email'] == 'avery@example.test'
        assert saved['verified'] is False and saved['revision'] == 1


@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_actual_agent_cannot_repeat_close_in_one_batch_during_maintenance(tmp_path, observed_site):
    class Model:
        vision = False
        step = 0

        def chat(self, messages, tools):
            self.step += 1
            names = {tool['function']['name'] for tool in tools}

            def call(name, args, identity=None):
                return {'id': identity or 'close-' + str(self.step),
                        'function': {'name': name, 'arguments': args}}

            if self.step == 1:
                return {'tool_calls': [call('browser_navigate', {'url': observed_site})]}
            if self.step <= 8:
                return {'tool_calls': [call('browser_snapshot', {})]}
            if self.step == 9:
                self.source = re.search(r'^source_id: (\S+)$', messages[-1]['content'], re.MULTILINE).group(1)
                assert 'browser_close' not in names and 'browser_snapshot' not in names
                return {'tool_calls': [call('browser_close', {}, 'first-close'),
                                       call('browser_close', {}, 'second-close')]}
            if self.step == 10:
                assert 'browser_close' not in names
                assert 'checkpoint' in messages[-1]['content']
                assert native_closes == [], 'Both paused close attempts must fail before RPC'
                return {'tool_calls': [call('work_store', {'records': [cited_record(self.source)]})]}
            if self.step == 11:
                return {'tool_calls': [call('work_checkpoint', {
                    'summary': 'Both closes were denied; the observed page remains open.',
                    'next_step': 'Navigate again to inspect the requested site.',
                    'record_keys': ['observed-email']})]}
            if self.step == 12:
                assert 'browser_navigate' not in names
                # Calls within one batch are admitted serially: readback first,
                # then fresh navigation, with no hidden operation by the harness.
                return {'tool_calls': [call('work_read', {'key': 'observed-email'}, 'read-first'),
                                       call('browser_navigate', {'url': observed_site}, 'navigate-after-read')]}
            assert '### Snapshot' in messages[-1]['content']
            return {'content': 'I resumed navigation after my explicit checkpoint.'}

    with Browser(tmp_path, headless=True) as browser:
        native_closes = []
        native = browser.server.call_result

        def observed_call(name, args):
            if name == 'browser_close':
                native_closes.append(True)
            return native(name, args)

        browser.server.call_result = observed_call
        agent = BrowserAgent(Model(), browser, max_tools=25)
        assert agent.ask('Inspect this local page and keep explicit progress.') == (
            'I resumed navigation after my explicit checkpoint.')
        assert native_closes == []
        assert browser._work_observations == 1
