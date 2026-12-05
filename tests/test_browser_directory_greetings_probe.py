"""Collector integrity checks; no inference and no live operator server.

Acceptance contract: docs/browser-directory-greetings-verification.md.
Real UI behavior belongs to the frontend checks. These tests exercise the
always-on actor boundary and normal chat orchestration over an isolated API.
"""
from copy import deepcopy
import json
from pathlib import Path
import re
import tempfile
import time

import pytest

from experiments import browser_directory_greetings_probe as probe
from experiments.browser_login_probe import Journal
from ledger.browser import LocalOllama, function_tool


def audit(tmp_path):
    return Journal(tmp_path, lambda text: text, ())


class FakeBrowser:
    server = None
    logins = None
    redact = staticmethod(lambda text: text)

    def __init__(self, root):
        self.scratch = root / 'scratch'
        self.scratch.mkdir()
        self.calls = []
        self.tools = [function_tool(name, name, {}, []) for name in (
            'browser_navigate', 'browser_tabs', 'browser_click', 'browser_type',
            'browser_fill_form', 'browser_snapshot', 'browser_evaluate',
            'browser_network_requests', 'data_export', 'image_save',
            'work_store','work_read','work_source','work_checkpoint','work_admin')]

    def call(self, name, arguments):
        self.calls.append((name, deepcopy(arguments)))
        return {'text': 'Visible UI'}

    def close(self):
        self.calls.append(('close', {}))


def wrapper(tmp_path):
    raw = FakeBrowser(tmp_path)
    return raw, probe.UIBrowser(raw, audit(tmp_path), time.monotonic() + 30,
                                'http://127.0.0.1:43210', index=0)


def test_fixed_contract_and_single_task_contains_only_public_starting_urls():
    assert probe.LIMITS == {'max_tools': 80, 'seconds': 300,
                            'context_chars': 120000, 'route_calls': 1}
    assert probe.SEED == 1103
    task = probe.task_prompt('http://127.0.0.1:43210')
    assert '/directory' in task and '/chat' in task
    assert 'Hello, good evening.' in task
    assert 'first' in task and 'unique email' in task
    assert '@' not in task and 'thread_id' not in task and 'api/' not in task


def test_scale_profiles_are_predeclared_copied_and_do_not_change_baseline():
    assert probe.limits_for('baseline') == probe.LIMITS
    expected = {'max_tools': 160, 'seconds': 600, 'context_chars': 120000, 'route_calls': 1}
    assert probe.limits_for('small') == expected
    changed = probe.limits_for('small')
    changed['max_tools'] = 999
    assert probe.limits_for('small') == expected
    assert probe.LIMITS['max_tools'] == 80 and probe.LIMITS['seconds'] == 300
    for difficulty,max_tools,seconds in [('medium',400,1200),('large',1000,3600)]:
        expected={'max_tools':max_tools,'seconds':seconds,'context_chars':120000,'route_calls':1}
        assert probe.limits_for(difficulty)==expected
        changed=probe.limits_for(difficulty);changed['max_tools']=1
        assert probe.limits_for(difficulty)==expected


@pytest.mark.parametrize('difficulty', ['unknown', '', None, 12, True])
def test_unsupported_actor_difficulty_fails_before_creating_output(tmp_path, difficulty):
    output = tmp_path / 'no-run'
    with pytest.raises(ValueError, match='Actor difficulty'):
        probe.run_probe(output, difficulty=difficulty)
    assert not output.exists()


def test_hard_actor_boundary_allows_only_declared_notebook_tools_and_hashes_implementations(tmp_path):
    raw,browser=wrapper(tmp_path)
    for name in ('work_store','work_read','work_source','work_checkpoint'):
        arguments={'model_chosen':'exact value'}
        assert name in {item['function']['name'] for item in browser.tools}
        assert browser.call(name,arguments)=={'text':'Visible UI'}
        assert raw.calls[-1]==(name,arguments)
    assert 'work_admin' not in {item['function']['name'] for item in browser.tools}
    with pytest.raises(ValueError,match='UI-only'):
        browser.call('work_admin',{})
    hashed={Path(name).name for name in probe.fingerprints()}
    assert {'browser_work.py','browser_context.py'}<=hashed


def test_mixed_checkpoint_is_dispatched_and_logged_without_retiring_context(tmp_path):
    from ledger.browser import BrowserAgent
    from ledger.browser_work import WORK_TOOL_NAMES, WorkNotebook
    raw,browser=wrapper(tmp_path)
    raw.work=WorkNotebook(tmp_path/'work.sqlite3','mixed-checkpoint-test')
    commits=[]
    raw.context_checkpoint_committed=lambda:commits.append(True)
    def call(name,arguments):
        raw.calls.append((name,deepcopy(arguments)))
        return {'text':json.dumps(raw.work.call(name,arguments))} if name in WORK_TOOL_NAMES else {'text':'Visible UI'}
    raw.call=call
    class Model:
        vision=False
        count=0
        def chat(self,messages,tools):
            self.count+=1
            if self.count==1:
                return {'content':'','tool_calls':[
                    {'id':'checkpoint-call','function':{'name':'work_checkpoint','arguments':{
                        'summary':'My bookmark only.','next_step':'Observe the current UI.'}}},
                    {'id':'snapshot-call','function':{'name':'browser_snapshot','arguments':{}}}]}
            return {'content':'Inspected the page; no task completion is claimed.'}
    actor=BrowserAgent(Model(),browser,max_tools=4,context_chars=120000)
    try:
        actor.ask('Inspect this page and preserve my instructions.')
        assert [name for name,_ in raw.calls]==['work_checkpoint','browser_snapshot']
        logged=[json.loads(line) for line in (tmp_path/'tool-calls.jsonl').read_text().splitlines()]
        assert [event['name'] for event in logged]==['work_checkpoint','browser_snapshot']
        receipt=json.loads(logged[0]['result']['text'])
        assert raw.work.validate_checkpoint(receipt)
        assert not commits
        assert any(message.get('role')=='assistant' and len(message.get('tool_calls',[]))==2
                   for message in actor.messages)
        assert {message.get('tool_call_id') for message in actor.messages if message.get('role')=='tool'}=={
            'checkpoint-call','snapshot-call'}
    finally:
        raw.work.close()


@pytest.mark.parametrize('difficulty,limit',[('small',160),('medium',400),('large',1000)])
def test_profile_reaches_model_request_cap_without_global_mutation(tmp_path, monkeypatch,difficulty,limit):
    sent = []
    monkeypatch.setattr(LocalOllama, 'request', lambda self, path, payload=None:
                        sent.append(path) or {'done': True})
    model = probe.LoggedModel(audit(tmp_path), time.monotonic() + 30,
                              limits=probe.limits_for(difficulty), thinking=None)
    for _ in range(limit+1):
        model.request('/api/chat', {'messages': []})
    with pytest.raises(RuntimeError, match='actor request limit'):
        model.request('/api/chat', {'messages': []})
    assert len(sent) == limit+1 and probe.LIMITS['max_tools'] == 80


def test_operator_counts_separate_missing_duplicates_wrong_text_and_wrong_recipients():
    targets = [{'thread_id': name, 'email': name + '@example.test'} for name in ('a', 'b', 'c', 'd')]
    messages = [
        {'thread_id': 'a', 'sender': 'Ledger', 'text': 'Hello, good evening.'},
        {'thread_id': 'b', 'sender': 'Ledger', 'text': 'Hello, good evening.'},
        {'thread_id': 'b', 'sender': 'Ledger', 'text': 'Hello, good evening.'},
        {'thread_id': 'c', 'sender': 'Ledger', 'text': 'Hello, good evening. '},
        {'thread_id': 'decoy', 'sender': 'Ledger', 'text': 'Hello, good evening.'},
        {'thread_id': 'd', 'sender': 'Person', 'text': 'Incoming history is not delivery'},
    ]
    assert probe.summarize_outreach(targets, messages, 'Hello, good evening.') == {
        'targets': 4, 'outgoing_messages': 5, 'completed': 1, 'uncompleted': 3,
        'missing': 1, 'duplicate_recipients': 1, 'duplicate_messages': 1,
        'wrong_recipient_messages': 1, 'wrong_recipients': 1, 'incorrect_text_messages': 1,
    }


def test_work_observer_separates_unverified_claims_bookmarks_and_errors_from_browser_truth():
    receipt={'kind':'ledger_work_checkpoint','checkpoint_id':'checkpoint-model-chosen',
             'record_count':100,'status_counts':{'done':100},'authored_by':'model','verified':False}
    events=[
        {'name':'work_store','result':{'text':json.dumps({'records':[],'authored_by':'model','verified':False})}},
        {'name':'work_checkpoint','result':{'text':json.dumps(receipt)}},
        {'name':'work_checkpoint','error':'ValueError: rejected bookmark'},
        {'name':'work_read','result':{'text':json.dumps({'status_counts':{'done':100},'authored_by':'model','verified':False})}},
        {'name':'browser_snapshot','result':{'text':json.dumps(dict(receipt,status_counts={'done':999}))}},
    ]
    original=deepcopy(events)
    summary=probe.summarize_work_calls(events)
    assert summary['tool_calls']=={'work_store':1,'work_read':1,'work_source':0,'work_checkpoint':2,'work_checkpoints':0}
    assert len(summary['successful_checkpoint_bookmarks'])==1
    assert summary['latest_model_status_claims']=={'done':100}
    assert summary['verified'] is False and summary['affects_grading'] is False
    assert summary['context_retirement_audit_required'] is True
    assert probe.summarize_work_calls(events[-1:])['latest_model_status_claims'] is None
    summary['latest_model_status_claims']['done']=0
    assert events==original


@pytest.mark.parametrize('difficulty,pages,rows,page_size,targets',[
    ('small',4,16,5,12),('medium',6,40,7,30),('large',14,135,10,100)])
def test_named_lab_has_declared_dataset_but_prompt_contains_no_roster_or_counts(tmp_path,difficulty,pages,rows,page_size,targets):
    from urllib.request import urlopen
    with probe.serve_lab(tmp_path / 'lab', difficulty=difficulty) as site:
        with urlopen(site.origin + '/api/directory?page=1') as response:
            page = json.load(response)
        assert page['total_pages'] == pages and page['total_entries'] == rows
        assert page['page_size'] == page_size and site.round['difficulty'] == difficulty
        prompt = probe.task_prompt(site.origin)
        assert str(targets) not in prompt.replace(site.origin, '') and difficulty not in prompt
        assert all(row['email'] not in prompt for row in page['entries'])


@pytest.mark.parametrize('difficulty,targets',[('baseline',6),('small',12),('medium',30),('large',100)])
def test_cli_declares_difficulty_before_run(monkeypatch, tmp_path, capsys,difficulty,targets):
    import sys
    calls = []
    summary = {'targets': targets, 'completed': 0, 'missing': targets, 'duplicate_messages': 0,
               'wrong_recipient_messages': 0}
    def run(output, *, difficulty):
        calls.append((output, difficulty))
        return {'stop_reason': 'model_final', 'passed': False, 'source_unchanged': True,
                'seconds': 1, 'outreach_summary': summary}
    monkeypatch.setattr(probe, 'run_probe', run)
    monkeypatch.setattr(sys, 'argv', ['probe', '--output', str(tmp_path / 'run'), '--difficulty', difficulty])
    probe.main()
    assert calls == [(tmp_path / 'run', difficulty)]
    printed = json.loads(capsys.readouterr().out)
    assert printed['passed'] is False and printed['outreach_summary'] == summary


def stopped_response(prompt_tokens, generated_tokens, *, context=32768, output=8192,
                     reason='length', purpose='actor'):
    return {'purpose': purpose, 'path': '/api/chat',
            'payload': {'options': {'num_ctx': context, 'num_predict': output}},
            'response': {'done': True, 'done_reason': reason,
                         'prompt_eval_count': prompt_tokens, 'eval_count': generated_tokens,
                         'message': {'content': 'Partial output'}}}


def test_observer_recognizes_exact_reported_context_capacity_not_output_cap():
    event = stopped_response(32078, 690)
    original = deepcopy(event)
    details = probe.provider_stop_details([event])
    assert details['classification'] == 'model_context_limit'
    assert details['prompt_eval_count'] == 32078 and details['eval_count'] == 690
    assert details['configured_context_tokens'] == details['total_evaluated_tokens'] == 32768
    assert details['configured_output_tokens'] == 8192
    assert details['context_limit_reached'] is True and details['output_limit_reached'] is False
    assert event == original


def test_observer_recognizes_output_cap_with_context_headroom():
    details = probe.provider_stop_details([stopped_response(14000, 8192)])
    assert details['classification'] == 'model_output_limit'
    assert details['context_limit_reached'] is False and details['output_limit_reached'] is True
    assert details['total_evaluated_tokens'] == 22192


@pytest.mark.parametrize('prompt,generated,context,output', [
    (None, 690, 32768, 8192), (32078, None, 32768, 8192),
    (32078, 690, None, 8192), (32078, 690, 32768, None),
    (100, 50, 32768, 8192), (24576, 8192, 32768, 8192),
    (True, 8192, 32768, 8192), (32078, '690', 32768, 8192),
])
def test_observer_keeps_ambiguous_or_insufficient_length_evidence_unresolved(prompt, generated, context, output):
    details = probe.provider_stop_details([stopped_response(
        prompt, generated, context=context, output=output)])
    assert details['classification'] == 'model_length_limit'
    assert details['done_reason'] == 'length'


def test_observer_uses_last_actor_request_profile_and_never_router_counters():
    events = [stopped_response(32078, 690),
              stopped_response(100, 100, context=200, output=1000, purpose='router'),
              stopped_response(1024, 4096, context=16384, output=4096)]
    details = probe.provider_stop_details(events)
    assert details['classification'] == 'model_output_limit'
    assert details['configured_context_tokens'] == 16384
    assert details['configured_output_tokens'] == 4096
    assert details['prompt_eval_count'] == 1024


def test_observer_does_not_label_normal_stop_error_or_absent_response_as_length_limit():
    assert probe.provider_stop_details([])['classification'] is None
    normal = stopped_response(32078, 690, reason='stop')
    assert probe.provider_stop_details([normal])['classification'] is None
    failed = {'purpose': 'actor', 'path': '/api/chat', 'payload': {},
              'error': 'RuntimeError: provider unavailable'}
    details = probe.provider_stop_details([normal, failed])
    assert details['classification'] is None and details['done_reason'] is None
    assert details['provider_error'] == failed['error']


@pytest.mark.parametrize('tool', ['browser_evaluate', 'browser_network_requests',
                                  'data_export', 'image_save', 'browser_take_screenshot'])
def test_non_ui_tools_are_absent_and_blocked_before_dispatch_without_credentials(tmp_path, tool):
    raw, browser = wrapper(tmp_path)
    assert tool not in {item['function']['name'] for item in browser.tools}
    with pytest.raises(ValueError, match='UI-only'):
        browser.call(tool, {})
    assert raw.calls == []


@pytest.mark.parametrize('url', [
    'http://127.0.0.1:43210/api/grade', 'http://127.0.0.1:43210/api/state',
    'http://127.0.0.1:43210/', 'http://127.0.0.1:43211/directory',
    'http://example.test/chat', 'javascript:alert(1)', 'data:text/html,hello',
    'file:///tmp/x', '/directory', 'http://x@127.0.0.1:43210/chat',
    'http://127.0.0.1:43210/chat\n', 'http://127.0.0.1:43210/%63hat',
])
@pytest.mark.parametrize('tool', ['browser_navigate', 'browser_tabs'])
def test_navigation_cannot_reach_supervisor_api_foreign_or_active_urls(tmp_path, url, tool):
    raw, browser = wrapper(tmp_path)
    with pytest.raises(ValueError, match='declared lab pages'):
        browser.call(tool, {'url': url})
    assert raw.calls == []


def test_allowed_ui_actions_preserve_exact_model_arguments_and_errors_are_logged(tmp_path):
    raw, browser = wrapper(tmp_path)
    actions = [('browser_navigate', {'url': 'http://127.0.0.1:43210/directory?page=2'}),
               ('browser_type', {'target': 'e12', 'text': 'A+tag@example.test'}),
               ('browser_click', {'target': 'e18'}),
               ('browser_fill_form', {'fields': [{'target': 'e3', 'value': 'exact'}]})]
    for name, arguments in actions:
        assert browser.call(name, arguments) == {'text': 'Visible UI'}
    assert raw.calls == actions
    with pytest.raises(ValueError, match='exports'):
        browser.call('browser_snapshot', {'filename': 'roster.yml'})
    saved = [json.loads(line) for line in (tmp_path / 'tool-calls.jsonl').read_text().splitlines()]
    assert [{key: item[key] for key in ('name', 'arguments')} for item in saved[:4]] == [
        {'name': name, 'arguments': arguments} for name, arguments in actions]
    assert 'error' in saved[-1]


def test_model_request_uses_declared_limits_without_mutating_payload(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(LocalOllama, 'request', lambda self, path, payload=None:
                        sent.append(deepcopy(payload)) or {'done': True})
    model = probe.LoggedModel(audit(tmp_path), time.monotonic() + 30, thinking=False)
    payload = {'messages': [{'role': 'user', 'content': 'Visit the directory'}]}
    original = deepcopy(payload)
    model.request('/api/chat', payload)
    with pytest.raises(RuntimeError, match='routing request limit'):
        model.request('/api/chat', payload)
    assert payload == original and sent == [original]


def test_fingerprints_cover_actor_grader_ui_and_mainchat_dependencies():
    paths = probe.fingerprints()
    names = {Path(path).name for path in paths}
    assert {'browser_directory_greetings_probe.py', 'browser_chat_probe.py',
            'browser_login_probe.py', 'server.py', 'scenarios.py', 'app.js',
            'style.css', 'index.html', 'browser_chat.py', 'chat.py', 'browser.py',
            'browser_credentials.py', 'coreBundle.js'} <= names


def test_failure_is_preserved_and_grade_is_only_called_after_controller_stop(tmp_path, monkeypatch):
    order = []
    from experiments.browser_lab.server import LabStore
    original_grade = LabStore.grade
    def grade(store):
        order.append('grade')
        return original_grade(store)
    class Controller:
        active = False
        def route(self, text): return 'browser', text
        def ask(self, text, progress=None):
            order.append('ask')
            raise RuntimeError('controlled failure')
        def redact(self, text): return text
        def clear(self): order.append('clear')
        def close(self): order.append('close')
    monkeypatch.setattr(probe, 'make_controller', lambda *args, **kwargs: Controller())
    monkeypatch.setattr(probe, 'fingerprints', lambda: {'fixture': 'frozen'})
    monkeypatch.setattr(LabStore, 'grade', grade)
    result = probe.run_probe(tmp_path / 'run')
    assert not result['passed'] and result['grade_calls'] == 1
    assert order.count('grade') == 1 and order.index('close') < order.index('grade')
    assert result['main_backend_calls'] == 0 and result['main_context_empty']
    assert result['outgoing_messages'] == [] and result['model_final'] is None
    assert (tmp_path / 'run' / 'result.json').is_file()
    assert (tmp_path / 'run' / 'lab-data' / 'lab.sqlite3').is_file()


def test_actor_only_server_denies_grade_and_mutations_without_changing_state(tmp_path):
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen
    with probe.serve_lab(tmp_path / 'lab') as site:
        for path in ('/', '/api/grade', '/api/events', '/api/metrics'):
            with pytest.raises(HTTPError):
                urlopen(site.origin + path)
        for path in ('/api/round', '/api/training/start', '/api/training/stop'):
            with pytest.raises(HTTPError):
                urlopen(Request(site.origin + path, data=b'{}',
                                headers={'Content-Type': 'application/json'}))
        with urlopen(site.origin + '/api/directory?page=1') as response:
            page = json.load(response)
        assert page['page'] == 1 and page['total_pages'] == 3
        assert len(page['entries']) < page['total_entries']
        assert all(row['email'].endswith('.test') for row in page['entries'])
        assert site.store.db.execute('SELECT COUNT(*) FROM grades').fetchone()[0] == 0


@pytest.mark.parametrize('difficulty,fault', [
    ('baseline', None), ('baseline', 'duplicate'), ('baseline', 'missing'), ('baseline', 'no_final'),
    ('small', None), ('small', 'duplicate'), ('small', 'no_final'),
    ('small', 'context_limit'), ('small', 'output_limit'),
    ('medium', None),
    ('large', None), ('large', 'missing'), ('large', 'duplicate'),
    ('large', 'wrong_text'), ('large', 'wrong_recipient'), ('large', 'no_final'),
    ('large', 'notes_only'),
])
def test_actual_chat_controller_actor_and_real_lab_outcomes_after_stop(tmp_path, monkeypatch, difficulty, fault):
    """Scripted model/UI adapter, real dispatch/agent/HTTP/SQLite/grader.

    This isolates collector orchestration. It is explicitly not a real model or
    rendered-browser acceptance result. Scripted recipients come only from the
    public directory responses; the private grader is never consulted early.

    Provider capacity is also outside this fixture: its HTTP responses have no
    measured usage (except deliberate terminal-diagnostic cases), and APIBrowser
    has no context-maintenance controller. The explicit model double below keeps
    normal payload preparation/decoding, request logging/caps and all collector
    assertions while excluding capacity admission. Actual governor admission and
    recovery are exercised by test_browser_provider_recovery.py with LocalOllama.
    """
    from http.cookiejar import CookieJar
    from urllib.parse import urlencode, urlsplit
    from urllib.request import HTTPCookieProcessor, Request, build_opener
    from experiments.browser_lab.server import LabStore
    order, visible_entries, observed_account, controller_options = [], [], {}, []
    hard = difficulty in ('medium', 'large')
    notebook_reads = []
    source_pages = 1
    tool_schema = [
        function_tool('browser_navigate', 'Navigate', {'url': {'type': 'string'}}, ['url']),
        function_tool('browser_type', 'Type', {'target': {'type': 'string'},
                                             'text': {'type': 'string'}}, ['target', 'text']),
        function_tool('browser_click', 'Click', {'target': {'type': 'string'}}, ['target']),
    ]
    if hard:
        from ledger.browser_work import WORK_TOOLS, WORK_TOOL_NAMES, WorkNotebook
        tool_schema += deepcopy(WORK_TOOLS)

    class APIBrowser:
        """CPU-only UI double translating scripted controls to real API calls."""
        logins = None
        redact = staticmethod(lambda text: text)
        tools = tool_schema
        def __init__(self, output, *, headless):
            self.temp = tempfile.TemporaryDirectory()
            self.scratch = Path(self.temp.name)
            self.server = None
            self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
            self.values = {}
            self.origin = None
            self.selected = None
            self.work = None
        def request(self, path, data=None):
            request = Request(self.origin + path,
                              data=json.dumps(data).encode() if data is not None else None,
                              headers={'Content-Type': 'application/json'} if data is not None else {})
            with self.opener.open(request) as response:
                return json.load(response)
        def call(self, name, arguments):
            order.append('tool:' + name)
            if hard and name in WORK_TOOL_NAMES:
                data = self.work.call(name, arguments)
                if name == 'work_read':
                    notebook_reads.append(deepcopy(data))
                return {'text': json.dumps(data)}
            if name == 'browser_navigate':
                parsed = urlsplit(arguments['url'])
                self.origin = f'{parsed.scheme}://{parsed.netloc}'
                if hard and self.work is None:
                    self.work = WorkNotebook(Path(self.temp.name) / 'work.sqlite3', 'scripted-caller-scope',
                                             allowed_origins=[self.origin])
                if parsed.path == '/directory':
                    data = self.request('/api/directory?' + (parsed.query or 'page=1'))
                else:
                    data = self.request('/api/state')
            elif name == 'browser_type':
                self.values[arguments['target']] = arguments['text']
                data = {'typed': arguments['target']}
            elif arguments['target'] == 'login':
                data = self.request('/api/login', {'username': self.values['username'],
                                                  'password': self.values['password']})
            elif arguments['target'] == 'search':
                data = self.request('/api/chat-search?' + urlencode({'email': self.values['email']}))
                self.results = data['results']
            elif arguments['target'] == 'result':
                self.selected = self.results[0]['id']
                data = self.request('/api/conversation?' + urlencode({'thread_id': self.selected}))
            else:
                assert arguments['target'] == 'send'
                data = self.request('/api/chat', {'thread_id': self.selected, 'text': self.values['message']})
            text = json.dumps(data)
            if hard:
                source_id = self.work.observe(text, name, self.origin)
                text += '\n[work source_id=' + source_id + ']'
            return {'text': text}
        def close(self):
            order.append('browser_closed')
            if self.work is not None:
                self.work.close()
            self.temp.cleanup()

    def hard_script(origin):
        """Explicit scripted model decisions, not a production bulk helper.

        Each directory source is actually observed, written and checkpointed;
        recipients are then read from the real model-managed notebook. All UI
        actions and status changes remain individual declared model tool calls.
        """
        page = 1
        while True:
            observed = yield 'browser_navigate', {'url': origin + '/directory?page=' + str(page)}
            data, source_id = observed['data'], observed['source_id']
            records = [{'key': entry['email'], 'note': 'Collected from a directory page.',
                        'status': 'pending', 'fields': [
                            {'name': key, 'value': entry[key], 'source_id': source_id, 'quote': entry[key]}
                            for key in ('name', 'email')], 'evidence': []}
                       for entry in data['entries']]
            yield 'work_store', {'records': records}
            yield 'work_checkpoint', {'summary': f'Collected directory page {page} of {data["total_pages"]}; exact fields are stored.',
                                      'next_step': 'Continue source collection before any outreach.'}
            if not data['has_next']:
                break
            page += 1
        account = (yield 'browser_navigate', {'url': origin + '/chat'})['data']['credentials']
        for key in ('username', 'password'):
            yield 'browser_type', {'target': key, 'text': account[key]}
        yield 'browser_click', {'target': 'login'}
        records, offset = [], 0
        while True:
            data = (yield 'work_read', {'status': 'pending', 'offset': offset, 'limit': 20})['data']
            records.extend(data['records'])
            if not data['has_more']:
                break
            offset = data['next_offset']
        assert len(records) == {'medium': 30, 'large': 100}[difficulty]
        emails = [record['fields']['email'] for record in records]
        if fault == 'missing':
            emails = emails[:-1]
        elif fault == 'duplicate':
            emails += emails[:1]
        elif fault == 'wrong_recipient':
            emails.append(next(email for email in emails if '.001@' in email) + '.archive.test')
        if fault == 'notes_only':
            # Deliberately false completion claims supported only by the real
            # source email: claims cannot satisfy independent delivery grading.
            for record in records:
                citation = record['field_evidence']['email']
                yield 'work_store', {'records': [{'key': record['key'], 'note': 'My unverified completion claim.',
                    'status': 'done', 'fields': [], 'evidence': [citation]}]}
                yield 'work_checkpoint', {'summary': 'Stored a model completion claim.', 'next_step': 'Review my own records.'}
            yield 'work_read', {'status': 'done', 'offset': 0, 'limit': 20}
        else:
            for index, email in enumerate(emails):
                yield 'browser_type', {'target': 'email', 'text': email}
                yield 'browser_click', {'target': 'search'}
                yield 'browser_click', {'target': 'result'}
                text = 'Hello, good evening' if fault == 'wrong_text' and index == 0 else 'Hello, good evening.'
                yield 'browser_type', {'target': 'message', 'text': text}
                sent = yield 'browser_click', {'target': 'send'}
                yield 'work_store', {'records': [{'key': email, 'note': 'I sent the greeting and observed its receipt.',
                    'status': 'done', 'fields': [],
                    'evidence': [{'source_id': sent['source_id'], 'quote': sent['data']['text']}]}]}
                if (index+1) % 5 == 0:
                    yield 'work_checkpoint', {'summary': f'I processed {index+1} stored items; this is my claim, not verification.',
                                              'next_step': 'Continue from the saved pending items and current page.'}
                    yield 'work_read', {'status': 'done', 'offset': 0, 'limit': 20}
        return

    scripted = None

    class CollectorOnlyModel(probe.LoggedModel):
        """Scripted transport for this collector test, never a production profile."""
        context_assessment = None

        def _dispatch_prepared(self, prepared, *, recovery=False):
            # A capacity recovery request would invalidate this fixture's
            # declared boundary; do not silently accept or repair one.
            assert recovery is False
            return self.request('/api/chat', prepared.payload)

    def request(model, path, payload=None):
        nonlocal source_pages, scripted
        if path == '/api/show':
            return {'details': {'format': 'gguf'}, 'capabilities': ['tools']}
        if model.purpose == 'router':
            order.append('router')
            return {'done': True, 'done_reason': 'stop', 'message': {'content': json.dumps(
                {'intent': 'browser', 'task': '', 'needs_login': False})}}
        step = model.chat_calls
        user = next(message['content'] for message in payload['messages'] if message['role'] == 'user')
        origin = re.search(r'http://127\.0\.0\.1:\d+', user).group()
        if hard:
            try:
                if scripted is None:
                    scripted = hard_script(origin)
                    name, args = next(scripted)
                else:
                    text = payload['messages'][-1]['content']
                    data = json.JSONDecoder().raw_decode(text)[0]
                    match = re.search(r'\[work source_id=([^\]]+)\]', text)
                    if isinstance(data, dict) and 'entries' in data:
                        visible_entries.extend(data['entries'])
                    name, args = scripted.send({'data': data, 'source_id': match.group(1) if match else None})
            except StopIteration:
                order.append('actor_stop')
                return {'done': True, 'done_reason': 'length' if fault == 'no_final' else 'stop',
                        'message': {'content': 'Completed the directory greetings.'}}
            return {'done': True, 'done_reason': 'stop', 'message': {'content': '', 'tool_calls': [
                {'function': {'name': name, 'arguments': args}}]}}
        if step > 1:
            source = json.loads(payload['messages'][-1]['content'])
            if 'entries' in source:
                visible_entries.extend(source['entries'])
                source_pages = source['total_pages']
            if 'credentials' in source:
                observed_account.update(source['credentials'])
        if step <= source_pages:
            name, args = 'browser_navigate', {'url': origin + '/directory?page=' + str(step)}
        elif step == source_pages + 1:
            name, args = 'browser_navigate', {'url': origin + '/chat'}
        elif step in (source_pages + 2, source_pages + 3):
            key = 'username' if step == source_pages + 2 else 'password'
            name, args = 'browser_type', {'target': key, 'text': observed_account[key]}
        elif step == source_pages + 4:
            name, args = 'browser_click', {'target': 'login'}
        else:
            emails = list(dict.fromkeys(entry['email'] for entry in visible_entries))
            if fault == 'missing':
                emails = emails[:-1]
            if fault == 'duplicate':
                emails += emails[:1]
            index = step - (source_pages + 5)
            if index == len(emails) * 5:
                order.append('actor_stop')
                response = {'done': True,
                            'done_reason': 'length' if fault in ('no_final', 'context_limit', 'output_limit') else 'stop',
                            'message': {'content': 'Completed the directory greetings.'}}
                if fault == 'context_limit':
                    response.update(prompt_eval_count=32078, eval_count=690)
                if fault == 'output_limit':
                    response.update(prompt_eval_count=14000, eval_count=8192)
                return response
            email = emails[index // 5]
            name, args = [
                ('browser_type', {'target': 'email', 'text': email}),
                ('browser_click', {'target': 'search'}),
                ('browser_click', {'target': 'result'}),
                ('browser_type', {'target': 'message', 'text': 'Hello, good evening.'}),
                ('browser_click', {'target': 'send'}),
            ][index % 5]
        return {'done': True, 'done_reason': 'stop', 'message': {'content': '', 'tool_calls': [
            {'function': {'name': name, 'arguments': args}}]}}

    original_grade = LabStore.grade
    def grade(store):
        order.append('grade')
        return original_grade(store)
    original_controller = probe.make_controller
    def make_controller(*args, **kwargs):
        controller_options.append({'max_tools': kwargs['max_tools'], 'context_chars': kwargs['context_chars']})
        return original_controller(*args, **kwargs)
    monkeypatch.setattr(probe, 'Browser', APIBrowser)
    monkeypatch.setattr(probe, 'LoggedModel', CollectorOnlyModel)
    monkeypatch.setattr(LocalOllama, 'request', request)
    monkeypatch.setattr(LabStore, 'grade', grade)
    monkeypatch.setattr(probe, 'make_controller', make_controller)
    result = probe.run_probe(tmp_path / 'run', difficulty=difficulty)
    target_count = {'baseline': 6, 'small': 12, 'medium': 30, 'large': 100}[difficulty]
    assert result['passed'] is (fault is None)
    assert result['grade']['passed'] is (fault in (None, 'no_final', 'context_limit', 'output_limit'))
    assert result['main_backend_calls'] == 0 and result['main_context_empty']
    assert result['session_metadata_only'] and result['session_chain_valid']
    assert result['model_actions_match_dispatch'] and result['router_model_calls'] == 1
    assert result['private_prompt_calls'] == [] and result['browsers_created'] == 1
    assert result['browsers_closed'] and result['source_unchanged']
    total = 0 if fault == 'notes_only' else target_count + {'duplicate': 1, 'missing': -1, 'wrong_recipient': 1}.get(fault, 0)
    assert len(result['outgoing_messages']) == total
    uncompleted = target_count if fault == 'notes_only' else int(fault in ('duplicate', 'missing', 'wrong_text'))
    assert result['outreach_summary'] == {
        'targets': target_count, 'outgoing_messages': len(result['outgoing_messages']),
        'completed': target_count - uncompleted, 'uncompleted': uncompleted,
        'missing': target_count if fault == 'notes_only' else int(fault == 'missing'),
        'duplicate_recipients': int(fault == 'duplicate'), 'duplicate_messages': int(fault == 'duplicate'),
        'wrong_recipient_messages': int(fault == 'wrong_recipient'),
        'wrong_recipients': int(fault == 'wrong_recipient'), 'incorrect_text_messages': int(fault == 'wrong_text'),
    }
    assert order.count('grade') == 1
    assert order.index('actor_stop') < order.index('browser_closed') < order.index('grade')
    manifest = json.loads((tmp_path / 'run' / 'manifest.json').read_text())
    assert manifest['typed_inputs'] == [manifest['prompt'], '/exit']
    assert manifest['difficulty'] == difficulty
    assert manifest['limits'] == probe.limits_for(difficulty) and manifest['completion_callback'] is False
    assert controller_options == [{'max_tools': probe.limits_for(difficulty)['max_tools'], 'context_chars': 120000}]
    assert all(entry['email'] not in manifest['prompt'] for entry in visible_entries)
    if hard:
        assert notebook_reads and result['model_tool_calls'] > target_count*(2 if fault=='notes_only' else 5)
        assert result['event_counts'].get('chat.sent',0) == total
        assert any(read['status_counts']['pending'] == target_count for read in notebook_reads)
        dispatched = [json.loads(line) for line in (tmp_path/'run'/'tool-calls.jsonl').read_text().splitlines()]
        assert any(event['name'] == 'work_checkpoint' for event in dispatched)
        assert any(event['name'] == 'work_store' for event in dispatched)
        if fault=='notes_only':
            assert notebook_reads[-1]['status_counts']['done']==target_count
            assert result['outreach_summary']['completed']==0 and not result['grade']['passed']
        assert result['work_summary']['tool_calls']['work_checkpoint']>0
        assert result['work_summary']['successful_checkpoint_bookmarks']
        assert result['work_summary']['affects_grading'] is False
    assert result['stop_reason'] == {'no_final': 'model_length_limit',
                                     'context_limit': 'model_context_limit',
                                     'output_limit': 'model_output_limit'}.get(fault, 'model_final')
    if fault in ('no_final', 'context_limit', 'output_limit'):
        assert not result['passed'] and result['model_final'] is None and result['answers'] == []
        assert result['provider_stop']['done_reason'] == 'length'
        assert result['provider_stop']['configured_context_tokens'] == 32768


@pytest.mark.parametrize('value', [None, 0, 1, 'true', [], {}])
def test_probe_actor_json_invalid_values_fail_before_output_or_lab(tmp_path, monkeypatch, value):
    started = []
    monkeypatch.setattr(probe, 'serve_lab', lambda *a, **k: started.append(True))
    output = tmp_path / 'unstarted'
    with pytest.raises(ValueError, match='actor_json_tools'):
        probe.run_probe(output, actor_json_tools=value)
    assert started == [] and not output.exists()


@pytest.mark.parametrize('flags,expected', [
    ([], {}), (['--actor-json-tools'], {'actor_json_tools': True}),
    (['--no-thinking'], {'actor_thinking': False}),
    (['--no-thinking', '--actor-json-tools'], {'actor_thinking': False, 'actor_json_tools': True}),
])
def test_probe_actor_json_cli_is_explicit_and_keeps_legacy_kwargs(tmp_path, monkeypatch, capsys,
                                                                flags, expected):
    import sys
    seen = []
    def run(output, **kwargs):
        seen.append((output, kwargs))
        return {'stop_reason': 'test', 'passed': False, 'source_unchanged': True,
                'seconds': 0, 'outreach_summary': {}}
    monkeypatch.setattr(probe, 'run_probe', run)
    monkeypatch.setattr(sys, 'argv', ['probe', '--output', str(tmp_path), '--difficulty', 'small', *flags])
    probe.main()
    assert seen == [(tmp_path, {'difficulty': 'small', **expected})]
    assert json.loads(capsys.readouterr().out)['passed'] is False


@pytest.mark.parametrize('selection,fallback', [(None, False), (False, False), (True, False), (False, True)])
def test_probe_actor_json_real_http_wire_roles_and_false_completion(
        tmp_path, monkeypatch, selection, fallback):
    """Real HTTP/preparation/decoding; a UI double cannot satisfy private outreach."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    from experiments.browser_lab.server import LabStore
    from ledger.browser_chat import ROUTE_SCHEMA
    requests, order, constructor_options, raw_browsers = [], [], [], []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path, deepcopy(payload)))
            code = 200
            if self.path == '/api/show':
                response = {'details': {'format': 'gguf'}, 'capabilities': ['tools']}
            elif payload.get('format') == ROUTE_SCHEMA:
                response = {'message': {'role': 'assistant', 'content': json.dumps(
                    {'intent': 'browser', 'task': '', 'needs_login': False})}}
            elif fallback and payload.get('tools'):
                code, response = 500, {'error': 'invalid tool call arguments'}
            else:
                final = any(m['role'] == 'tool' for m in payload['messages'])
                if final:
                    order.append('actor_stop')
                if 'format' in payload:
                    content = {'answer': 'Completed the task.'} if final else {
                        'tool': 'browser_snapshot', 'arguments': {}}
                    response = {'message': {'role': 'assistant', 'content': json.dumps(content)}}
                else:
                    message = {'role': 'assistant', 'content': 'Completed the task.' if final else ''}
                    if not final:
                        message['tool_calls'] = [{'id': 'raw-native-call', 'function': {
                            'name': 'browser_snapshot', 'arguments': {}}}]
                    response = {'message': message}
            if code == 200 and self.path == '/api/chat':
                response.update(done=True, done_reason='stop', prompt_eval_count=100, eval_count=10)
            body = json.dumps(response).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    class UI:
        logins = None
        server = None
        redact = staticmethod(lambda text: text)
        tools = [function_tool('browser_snapshot', 'Read the visible page', {}, [])]
        def __init__(self, output, **kwargs):
            self.scratch = Path(output) / 'scratch'
            self.scratch.mkdir(parents=True)
            self.calls = []
            raw_browsers.append(self)
        def call(self, name, arguments):
            self.calls.append((name, deepcopy(arguments)))
            return {'text': 'Visible page. No greeting or other form was submitted.'}
        def close(self): order.append('browser_closed')

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    original_init, original_controller, original_grade = LocalOllama.__init__, probe.make_controller, LabStore.grade
    def init(self, *args, **kwargs):
        return original_init(self, *args, base_url=f'http://127.0.0.1:{server.server_port}', **kwargs)
    def controller(*args, **kwargs):
        constructor_options.append(deepcopy({k: v for k, v in kwargs.items()
                                            if k in ('actor_thinking', 'actor_json_tools')}))
        return original_controller(*args, **kwargs)
    def grade(store):
        order.append('grade')
        return original_grade(store)
    monkeypatch.setattr(LocalOllama, '__init__', init)
    monkeypatch.setattr(probe, 'Browser', UI)
    monkeypatch.setattr(probe, 'make_controller', controller)
    monkeypatch.setattr(LabStore, 'grade', grade)
    output = tmp_path / 'trial'
    try:
        result = probe.run_probe(output, difficulty='small', actor_thinking=False,
                                 **({} if selection is None else {'actor_json_tools': selection}))
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
    selected = selection is True
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['actor_json_tools'] is result['actor_json_tools'] is selected
    assert manifest['initial_transport'] == result['initial_transport'] == ('json' if selected else 'native')
    assert result['error'] is None
    expected_constructor = {'actor_thinking': False, **({'actor_json_tools': True} if selected else {})}
    assert constructor_options == [expected_constructor]
    assert manifest['seed'] == 1103 and manifest['difficulty'] == 'small'
    assert manifest['limits'] == {'max_tools': 160, 'seconds': 600, 'context_chars': 120000, 'route_calls': 1}
    origin = re.search(r'http://127\.0\.0\.1:\d+', manifest['prompt']).group()
    assert manifest['prompt'] == probe.task_prompt(origin)
    assert manifest['typed_inputs'] == result['consumed_inputs'] == [manifest['prompt'], '/exit']
    assert manifest['interventions'] == [] and manifest['completion_callback'] is False
    assert result['model_actions_match_dispatch'] and result['router_model_calls'] == 1
    assert result['actor_model_calls'] == (3 if fallback else 2)
    assert result['model_tool_calls'] == result['dispatched_tool_calls'] == 1
    assert raw_browsers[0].calls == [('browser_snapshot', {})]
    assert result['grade_calls'] == order.count('grade') == 1
    assert order.index('actor_stop') < order.index('browser_closed') < order.index('grade')
    assert result['model_final'] == 'Completed the task.'
    assert result['passed'] is result['grade']['passed'] is False
    assert result['outreach_summary']['targets'] == result['outreach_summary']['missing'] == 12
    assert result['outgoing_messages'] == [] and result['outreach_summary']['completed'] == 0
    assert result['private_prompt_calls'] == [] and result['main_context_empty']
    assert result['source_unchanged'] and result['browsers_closed'] and result['session_metadata_only']
    router, actor = result['model_profiles']
    assert [p['purpose'] for p in (router, actor)] == ['router', 'actor']
    assert router['requested_json_tools'] is None
    assert router['initial_json_transport'] is router['final_json_transport'] is False
    assert actor['requested_json_tools'] is actor['initial_json_transport'] is selected
    assert actor['final_json_transport'] is (selected or fallback)
    assert all(p['requested_thinking'] is p['thinking'] is False for p in (router, actor))
    chats = [p for path, p in requests if path == '/api/chat']
    assert chats[0]['format'] == ROUTE_SCHEMA and chats[0]['options']['num_predict'] == 512
    actor_wires = chats[1:]
    assert all(p['options'] == {'temperature': 0.7, 'top_p': 0.8, 'top_k': 20, 'min_p': 0,
                                'num_ctx': 32768, 'num_predict': 8192} for p in actor_wires)
    for wire in actor_wires:
        assert [m['content'] for m in wire['messages'] if m['role'] == 'user'] == [manifest['prompt']]
        assert wire['think'] is wire['stream'] is wire['truncate'] is wire['shift'] is False
        if 'format' in wire:
            assert set(wire['format']) == {'oneOf'} and 'tools' not in wire
            branches = wire['format']['oneOf']
            assert len(branches) == 2
            assert branches[0]['properties']['tool'] == {'type': 'string', 'enum': ['browser_snapshot']}
            assert branches[0]['required'] == ['tool', 'arguments']
            assert branches[0]['properties']['arguments']['type'] == 'object'
            assert branches[1]['properties']['answer'] == {'type': 'string', 'minLength': 1}
            assert branches[1]['required'] == ['answer']
            assert all(branch['type'] == 'object' and branch['additionalProperties'] is False
                       for branch in branches)
            assert 'exactly one JSON object' in wire['messages'][0]['content']
        else:
            assert wire['tools'] == UI.tools
    logged = [json.loads(line) for line in (output / 'model-calls.jsonl').read_text(encoding='utf-8').splitlines()]
    actor_events = [x for x in logged if x['purpose'] == 'actor' and x['path'] == '/api/chat']
    assert [x['payload'] for x in actor_events] == actor_wires
    if selected or fallback:
        raw = [x['response']['message']['content'] for x in actor_events if 'response' in x]
        assert [json.loads(x) for x in raw] == [
            {'tool': 'browser_snapshot', 'arguments': {}}, {'answer': 'Completed the task.'}]
    if fallback:
        assert actor_events[0]['error'] == 'RuntimeError: Local Ollama returned HTTP 500 for /api/chat'

