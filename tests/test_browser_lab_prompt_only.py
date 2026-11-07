"""Acceptance boundaries for one prompt, individual UI actions, no task helper."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from ledger.browser import BrowserAgent
from experiments.browser_lab.memory import MemoryStore
from experiments.browser_lab.prompt_only import PrimitiveBrowser, tool_contract

BASE = 'http://127.0.0.1:8877'
ARENA = BASE + '/arena?seed=7102'


@pytest.fixture
def backend(tmp_path, monkeypatch):
    import experiments.browser_lab.prompt_only as module
    calls = []
    obs = {'url': ARENA, 'text': 'Visible page', 'controls': [
        {'ref': 'v1c0', 'tag': 'input', 'type': 'text'},
        {'ref': 'v1c1', 'tag': 'button', 'type': 'submit'},
        {'ref': 'v1c2', 'tag': 'textarea'},
        {'ref': 'v1c3', 'tag': 'select', 'options': [{'value': 'west', 'label': 'Sam West'}]},
        {'ref': 'v1c4', 'tag': 'a', 'href': 'https://example.test/'}]}
    evidence = {'task_id': 'round-1', 'conversation': {'handle': 'sam.west', 'messages': [
        {'id': 'm1', 'text': 'My address is 32 Cedar St.', 'sender': 'Sam', 'index': 0},
        {'id': 'm2', 'text': 'I saved it', 'sender': 'You', 'outgoing': True, 'index': 1}]}}
    monkeypatch.setattr(module, 'observe', lambda *a: deepcopy(obs))
    monkeypatch.setattr(module, 'read_evidence', lambda *a: deepcopy(evidence))
    browser = SimpleNamespace(call=lambda *args: (calls.append(args) or {'text': 'ok'}))
    value = PrimitiveBrowser(browser, BASE, ARENA, MemoryStore(tmp_path/'memory.sqlite3'), tmp_path)
    value.snapshot()
    value.primitive_calls = calls
    return value


def test_fixed_tools_contain_no_workflow_bulk_or_success_helpers():
    names = {t['function']['name'] for t in tool_contract()}
    assert names == {'browser_navigate', 'browser_snapshot', 'browser_click', 'browser_type',
                     'browser_select', 'browser_reload', 'remember', 'commit_memory', 'cancel_memory', 'recall', 'read_source',
                     'write_task_note', 'read_task_note'}
    assert not names & {'plan', 'intent', 'fill_plan', 'send_result', 'scan_chats', 'done', 'browser_evaluate'}


@pytest.mark.parametrize('name,args,expected', [
    ('browser_click', {'target': 'v1c1'}, ('browser_click', {'target': '[data-ledger-ref="v1c1"]'})),
    ('browser_type', {'target': 'v1c2', 'value': 'My own reply'}, ('browser_type', {'target': '[data-ledger-ref="v1c2"]', 'text': 'My own reply'})),
    ('browser_select', {'target': 'v1c3', 'value': 'Sam West'}, ('browser_select_option', {'target': '[data-ledger-ref="v1c3"]', 'values': ['west']})),
])
def test_model_controls_each_individual_mutation(backend, name, args, expected):
    result = backend.call(name, args)
    assert not result['text'].startswith('TOOL ERROR')
    assert backend.primitive_calls == [expected]


@pytest.mark.parametrize('name,args', [
    ('fill_plan', {}), ('send_result', {}), ('browser_evaluate', {'function': 'fetch()'}),
    ('browser_click', {'target': 'v0c1'}), ('browser_click', {'target': 'v1c0'}),
    ('browser_type', {'target': 'v1c1', 'value': 'bad'}),
    ('browser_select', {'target': 'v1c3', 'value': 'guessed'}),
    ('browser_navigate', {'url': BASE+'/api/state'}), ('browser_click', {'target': 'v1c4'}),
])
def test_unknown_stale_or_out_of_arena_calls_cannot_mutate(backend, name, args):
    assert backend.call(name, args)['text'].startswith('TOOL ERROR')
    assert backend.primitive_calls == []


def test_reading_archives_incoming_sources_but_never_stores_facts(backend):
    result = json.loads(backend.call('browser_snapshot', {})['text'])
    citations = result['incoming_source_citations']
    assert len(citations) == 1 and citations[0]['text'] == 'My address is 32 Cedar St.'
    assert backend.store.retrieve(BASE, 'sam.west')['facts'] == []
    assert backend.primitive_calls == []


def test_memory_is_only_written_and_retrieved_by_explicit_model_calls(backend):
    source = json.loads(backend.call('browser_snapshot', {})['text'])['incoming_source_citations'][0]
    proposed = backend.call('remember', {'contact_handle': 'sam.west', 'key': 'address',
        'value': '32 Cedar St.', 'source_id': source['source_id'], 'source_quote': source['text']})
    assert not proposed['text'].startswith('TOOL ERROR')
    candidate = json.loads(proposed['text'])
    assert backend.store.retrieve(BASE, 'sam.west')['facts'] == []
    committed = backend.call('commit_memory', {'contact_handle': 'sam.west', 'candidate_id': candidate['candidate_id'],
        'value': '32 Cedar St.', 'value_kind': 'field_fragment', 'punctuation_role': 'part_of_value',
        'reason': 'St. is a meaningful abbreviation in the address.'})
    assert not committed['text'].startswith('TOOL ERROR')
    wrong = backend.call('remember', {'contact_handle': 'sam.east', 'key': 'address',
        'value': '32 Cedar St.', 'source_id': source['source_id'], 'source_quote': source['text']})
    assert wrong['text'].startswith('TOOL ERROR')
    backend.task_id = 'round-2'
    assert json.loads(backend.call('recall', {'contact_handle': 'sam.west', 'query': 'address', 'history': False})['text'])['facts'] == []
    result = json.loads(backend.call('recall', {'contact_handle': 'sam.west', 'query': 'address', 'history': True})['text'])
    assert result['facts'][0]['value'] == '32 Cedar St.'


def test_memory_contact_is_explicit_and_progress_notes_never_become_facts(backend):
    memory = {t['function']['name']: t['function']['parameters'] for t in backend.tools}
    assert 'contact_handle' in memory['remember']['required']
    assert 'target' not in memory['remember']['properties']
    assert backend.call('remember', {'target': 'address'})['text'].startswith('TOOL ERROR')
    written = json.loads(backend.call('write_task_note', {'note': 'Observed saved receipt R-42; still need to check delivery.'})['text'])
    assert written['verified'] is False and written['authored_by'] == 'model'
    assert backend.store.retrieve(BASE, 'sam.west')['facts'] == []
    assert json.loads(backend.call('read_task_note', {})['text'])['task_note'] == written
    backend.task_id = 'round-new'
    assert json.loads(backend.call('read_task_note', {})['text'])['task_note'] is None


def test_rejected_confirmation_quote_reports_contract_without_writing_or_routing(backend):
    source = json.loads(backend.call('browser_snapshot', {})['text'])['incoming_source_citations'][0]
    result = backend.call('remember', {'contact_handle': 'sam.west', 'key': 'Receipt',
        'value': 'R-42', 'source_id': source['source_id'], 'source_quote': 'I saved request R-42.'})
    assert result['text'].startswith('TOOL ERROR: ')
    detail = json.loads(result['text'].removeprefix('TOOL ERROR: '))
    assert detail['candidate_created'] is False
    assert detail['fact_written_by_this_call'] is False
    assert 'incoming' in detail['memory_contract']['customer_facts']
    assert 'unverified' in detail['memory_contract']['task_notes']
    assert backend.store.retrieve(BASE, 'sam.west')['facts'] == []
    assert backend.store.read_task_note(BASE, backend.task_id) is None
    assert backend.primitive_calls == []


def test_stale_browser_error_returns_current_ui_without_retrying_mutation(backend):
    previous_version = backend.version
    result = backend.call('browser_type', {'target': 'made-up-control', 'value': 'Do not type this'})
    assert result['text'].startswith('TOOL ERROR: ')
    detail = json.loads(result['text'].removeprefix('TOOL ERROR: '))
    assert 'stale' in detail['error']
    assert detail['observation']['controls'][0]['ref'] == 'v1c0'
    assert backend.version == previous_version + 1
    assert backend.primitive_calls == []


def test_actual_ledger_loop_gets_one_user_prompt_and_requires_model_final(backend):
    requests = []
    replies = iter([{'tool_calls': [{'function': {'name': 'browser_click', 'arguments': {'target': 'v1c1'}}}]},
                    {'content': 'My observed final answer'}])
    def chat(messages, tools):
        requests.append(deepcopy(messages))
        return next(replies)
    agent = BrowserAgent(SimpleNamespace(chat=chat, vision=False), backend)
    assert agent.check_complete is None
    assert agent.ask('Complete the task') == 'My observed final answer'
    assert len(requests) == 2
    assert [m['content'] for m in agent.messages if m['role'] == 'user'] == ['Complete the task']
    assert not any('grade' in m.get('content', '').lower() for m in agent.messages)
    assert backend.primitive_calls == [('browser_click', {'target': '[data-ledger-ref="v1c1"]'})]


def test_structured_observation_compaction_preserves_distinct_source_facts():
    agent = BrowserAgent(SimpleNamespace(), SimpleNamespace(tools=[]))
    source = {'source_id': 7, 'handle': 'sam.west', 'text': 'Keep the exact old fact.'}
    def message(text, sources):
        return {'role': 'tool', 'content': json.dumps({'observation': {'url': ARENA, 'text': text,
            'controls': [{'ref': 'stale'}], 'conversation': {'text': text}}, 'incoming_source_citations': sources})}
    agent.messages += [message('Earlier customer details', [source]), message('Form view', []),
                       message('Form view', []), message('Form view', [])]
    latest = deepcopy(agent.messages[-2:])
    agent._compact_observations()
    old = json.loads(agent.messages[1]['content'])
    assert old['observation']['text'] == 'Earlier customer details'
    assert old['incoming_source_citations'] == [source]
    assert 'controls' not in old['observation']
    assert agent.messages[-2:] == latest
    assert 'Identical rendered text' in agent.messages[2]['content']


def test_budget_expiry_never_clicks_or_marks_success(backend):
    backend.deadline = 0
    assert 'BudgetExpired' in backend.call('browser_click', {'target': 'v1c1'})['text']
    assert backend.primitive_calls == []


@pytest.mark.parametrize('json_tools', [False, True])
def test_selected_local_model_is_fixed_in_manifest_and_each_case(tmp_path, monkeypatch, json_tools):
    import experiments.browser_lab.prompt_only as module
    selected = 'local-uncensored-8b:fixture'
    class Model:
        def __init__(self, name, thinking=None):
            assert name == selected
            self.thinking = True
            self.thinking_content_compat = False
        def preflight(self):
            assert self.json_tools is json_tools
            return {'fixture': True}
        def generation_options(self):
            return {'temperature': .6}
    cases = []
    def run_case(output, kind, hashes, **options):
        cases.append(options)
        return {'passed': False, 'clean_pass': False}
    monkeypatch.setattr(module, 'LocalOllama', Model)
    monkeypatch.setattr(module, 'run_case', run_case)
    monkeypatch.setattr(module, 'fingerprints', lambda: {'fixture': 'hash'})
    monkeypatch.setattr('sys.argv', ['prompt_only', '--output', str(tmp_path/'run'), '--kinds', 'intake', '--model', selected]
                        + (['--json-tools'] if json_tools else []))
    module.main()
    manifest = json.loads((tmp_path/'run/manifest.json').read_text())
    assert manifest['model'] == selected
    mode = 'json' if json_tools else 'native'
    assert manifest['transport']['kind'] == mode
    assert manifest['transport']['fixed_profile'] is True
    assert cases == [{'thinking': None, 'model_name': selected, 'transport': mode}]


@pytest.mark.parametrize('mode', ['native', 'json'])
def test_logged_transport_is_selected_before_preflight_and_every_request(tmp_path, monkeypatch, mode):
    from experiments.browser_lab import prompt_only as module
    from ledger.browser import LocalOllama
    seen = []
    def request(self, path, payload):
        assert self.json_tools is (mode == 'json')
        if path == '/api/show':
            return {'details': {'format': 'gguf'}, 'capabilities': ['tools', 'thinking']}
        seen.append(deepcopy(payload))
        return {'message': {'content': '{"answer":"Done"}' if mode == 'json' else 'Done'}}
    monkeypatch.setattr(LocalOllama, 'request', request)
    client = module.LoggedModel(tmp_path, float('inf'), transport=mode)
    client.preflight()
    client.chat([{'role': 'user', 'content': 'One request'}], [])
    assert len(seen) == 1 and ('tools' in seen[0]) is (mode == 'native')
    assert client.transport_status() == {'declared': mode, 'effective': mode,
        'request_modes': [mode], 'unexpected_switch': False}


def test_native_parser_fallback_is_recorded_as_unexpected_transport(tmp_path, monkeypatch):
    import io
    import urllib.error
    from experiments.browser_lab import prompt_only as module
    from ledger.browser import LocalOllama, function_tool
    def request(self, path, payload):
        if 'tools' in payload:
            error = urllib.error.HTTPError('http://127.0.0.1:11434/api/chat', 500, 'error', {},
                io.BytesIO(b'{"error":"invalid tool call arguments"}'))
            raise RuntimeError('Local Ollama returned HTTP 500') from error
        return {'message': {'content': '{"answer":"Done"}'}}
    monkeypatch.setattr(LocalOllama, 'request', request)
    client = module.LoggedModel(tmp_path, float('inf'), transport='native')
    reply = client.chat([{'role': 'user', 'content': 'One request'}],
                        [function_tool('browser_snapshot', 'Read current UI', {}, [])])
    assert reply['content'] == 'Done'
    assert client.transport_status() == {'declared': 'native', 'effective': 'json',
        'request_modes': ['native', 'json'], 'unexpected_switch': True}
    events = [json.loads(x) for x in (tmp_path/'model-calls.jsonl').read_text().splitlines()]
    assert [x['transport'] for x in events] == ['native', 'json']


@pytest.mark.parametrize('mode,fallback,clean', [('native', False, True), ('native', True, False), ('json', False, True)])
def test_case_cannot_clean_pass_after_surprise_transport_switch(tmp_path, monkeypatch, mode, fallback, clean):
    from contextlib import contextmanager
    from experiments.browser_lab import prompt_only as module, server as server_module
    from ledger.browser import LocalOllama
    grade_calls = []
    fake_server = SimpleNamespace(server_port=8877, serve_forever=lambda: None,
        shutdown=lambda: None, server_close=lambda: None, store=SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(server_module, 'create_server', lambda **kwargs: fake_server)
    class Supervisor:
        def __init__(self, base):
            pass
        def api(self, path, args=None):
            if path == '/api/round':
                return {'id': 'round-test'}
            assert path == '/api/grade'
            grade_calls.append(path)
            return {'passed': True}
    @contextmanager
    def lab_browser(*args, **kwargs):
        yield SimpleNamespace()
    class Agent:
        def __init__(self, model, backend, **kwargs):
            self.model = model
            self.messages = [{'role': 'system', 'content': ''}]
            self.exhausted = False
        def ask(self, prompt, progress=None):
            assert not grade_calls
            assert self.model.json_tools is (mode == 'json')
            self.model.transport_requests.append(mode)
            if fallback:
                self.model.json_tools = True
                self.model.transport_requests.append('json')
            return 'Model final answer'
    monkeypatch.setattr(module, 'Supervisor', Supervisor)
    monkeypatch.setattr(module, 'lab_browser', lab_browser)
    monkeypatch.setattr(module, 'BrowserAgent', Agent)
    monkeypatch.setattr(module, 'PrimitiveBrowser', lambda *args: SimpleNamespace(calls=[], tools=[]))
    monkeypatch.setattr(LocalOllama, 'preflight', lambda self: {})
    monkeypatch.setattr(module, 'capture_browser', lambda *args: [])
    monkeypatch.setattr(module, 'operational_summary', lambda *args: {'one_reply_total': True})
    monkeypatch.setattr(module, 'fingerprints', lambda: {'fixture': 'hash'})
    result = module.run_case(tmp_path, 'intake', {'fixture': 'hash'}, transport=mode)
    assert grade_calls == ['/api/grade']
    assert result['passed'] is True and result['clean_pass'] is clean
    assert result['transport']['declared'] == mode
    assert result['transport']['effective'] == ('json' if fallback else mode)
    assert result['transport']['unexpected_switch'] is fallback


def test_real_browser_node_refs_survive_batch_inputs_but_not_node_replacement(tmp_path):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    from ledger.browser import runtime_ready
    from experiments.browser_lab.runner import lab_browser
    if not runtime_ready():
        pytest.skip('optional browser runtime: ledger browser --install')
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'<form><label>Name<input id="name" required></label><label>Email<input id="email"></label><button>Save</button></form>'
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        with lab_browser(tmp_path, headless=True) as browser:
            backend = PrimitiveBrowser(browser, base, base+'/arena', MemoryStore(tmp_path/'refs.sqlite3'), tmp_path)
            initial = json.loads(backend.call('browser_navigate', {'url': base+'/arena'})['text'])['observation']
            refs = {c['label']: c['ref'] for c in initial['controls']}
            name = next(c for c in initial['controls'] if c['label'] == 'Name')
            assert name['valid'] is False and name['required'] is True
            assert name['validation_message'] == ''
            assert name['validation_user_invalid'] is False
            invalid = json.loads(backend.call('browser_click', {'target': refs['Save']})['text'])['observation']
            name = next(c for c in invalid['controls'] if c['label'] == 'Name')
            assert name['validation_user_invalid'] is True
            assert name['validation_message']
            first = backend.call('browser_type', {'target': refs['Name'], 'value': 'Sam'})
            second = backend.call('browser_type', {'target': refs['Email'], 'value': 'sam@example.test'})
            assert not first['text'].startswith('TOOL ERROR')
            assert not second['text'].startswith('TOOL ERROR')
            state = json.loads(second['text'])['observation']
            assert {c['label']: c['ref'] for c in state['controls']} == refs
            browser.call('browser_evaluate', {'function': "() => document.querySelector('#name').replaceWith(document.querySelector('#name').cloneNode(true))"})
            backend.call('browser_snapshot', {})
            assert 'stale' in backend.call('browser_type', {'target': refs['Name'], 'value': 'Wrong'})['text']
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
