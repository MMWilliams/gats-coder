"""Current Ledger actor profiles: real local HTTP, scripted replies, no inference.

These checks prove profile/collector plumbing, not autonomous task completion.
Acceptance matrix: docs/browser-actor-profile-verification.md.
"""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import time

import pytest

from experiments import browser_directory_greetings_probe as probe
from experiments.browser_login_probe import Journal
from ledger import cli
from ledger.browser import DEFAULT_MODEL, LocalOllama, function_tool
from ledger.browser_chat import BrowserChat, ROUTE_SCHEMA, ROUTE_SYSTEM


@pytest.fixture
def provider():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path, payload))
            if self.path == '/api/show':
                response = {'details': {'format': 'gguf'},
                            'capabilities': ['tools', 'thinking'],
                            'template': '{{ message.thinking }}'}
            elif payload.get('format') == ROUTE_SCHEMA:
                response = {'done': True, 'done_reason': 'stop', 'message': {
                    'content': json.dumps({'intent': 'browser', 'task': '', 'needs_login': False})}}
            elif any(message['role'] == 'tool' for message in payload['messages']):
                response = {'done': True, 'done_reason': 'stop',
                            'message': {'role': 'assistant', 'content': 'Completed the task.'}}
            else:
                response = {'done': True, 'done_reason': 'stop', 'message': {
                    'role': 'assistant', 'content': '', 'tool_calls': [{
                        'id': 'scripted-observation', 'function': {
                            'name': 'browser_snapshot', 'arguments': {}}}]}}
                if payload['think']:
                    response['message']['thinking'] = 'Read the visible page.'
            body = json.dumps(response).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}', requests
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


class ReadOnlyBrowser:
    """UI double; model transport and controller/agent remain real."""
    logins = None
    server = None
    redact = staticmethod(lambda text: text)
    tools = [function_tool('browser_snapshot', 'Read the visible page', {}, [])]

    def __init__(self, output, **kwargs):
        self.scratch = Path(output) / 'scratch'
        self.scratch.mkdir(parents=True)
        self.calls = []
        self.closed = False

    def call(self, name, arguments):
        self.calls.append((name, deepcopy(arguments)))
        return {'text': 'Visible page only. No form or message was submitted.'}

    def close(self):
        self.closed = True


@pytest.mark.parametrize('requested,resolved', [(None, True), (False, False), (True, True)])
def test_production_controller_profile_reaches_real_http_and_keeps_router_fixed(
        tmp_path, provider, requested, resolved):
    origin, requests = provider
    models, browsers = [], []

    def factory(purpose):
        def create(**kwargs):
            model = LocalOllama(base_url=origin, **kwargs)
            models.append((purpose, model))
            return model
        return create

    def browser_factory(*args, **kwargs):
        browser = ReadOnlyBrowser(*args, **kwargs)
        browsers.append(browser)
        return browser

    controller = BrowserChat(tmp_path, model_factory=factory('actor'),
                             router_model_factory=factory('router'),
                             actor_thinking=requested, browser_factory=browser_factory,
                             output=tmp_path / 'artifacts')
    task = 'Read the visible webpage and report the result.'
    try:
        assert controller.route(task) == ('browser', task)
        assert controller.ask(task) == 'Completed the task.'
        assert [(purpose, model.thinking) for purpose, model in models] == [
            ('router', False), ('actor', resolved)]
        chats = [payload for path, payload in requests if path == '/api/chat']
        assert len(chats) == 3
        router, first, second = chats
        assert router['think'] is False and router['format'] == ROUTE_SCHEMA
        assert router['messages'][0] == {'role': 'system', 'content': ROUTE_SYSTEM}
        assert router['options'] == {'temperature': 0.7, 'top_p': 0.8, 'top_k': 20,
                                     'min_p': 0, 'num_ctx': 32768, 'num_predict': 512}
        expected_options = {'temperature': 0.6 if resolved else 0.7,
                            'top_p': 0.95 if resolved else 0.8, 'top_k': 20,
                            'min_p': 0, 'num_ctx': 32768, 'num_predict': 8192}
        for actor in (first, second):
            assert actor['think'] is resolved and actor['options'] == expected_options
            assert actor['model'] == DEFAULT_MODEL
            assert actor['truncate'] is False and actor['shift'] is False
            assert actor['stream'] is False
            assert [m['content'] for m in actor['messages'] if m['role'] == 'user'] == [task]
        assert second['messages'][:2] == first['messages']
        assert second['messages'][-1]['content'] == 'Visible page only. No form or message was submitted.'
        assert second['messages'][-1]['tool_call_id'] == 'scripted-observation'
        assert browsers[0].calls == [('browser_snapshot', {})]
    finally:
        controller.close()
    assert browsers[0].closed


def test_default_factory_remains_shared_and_actor_capability_selected(tmp_path, provider):
    origin, requests = provider
    requested = []

    def factory(**kwargs):
        requested.append(kwargs)
        return LocalOllama(base_url=origin, **kwargs)

    controller = BrowserChat(tmp_path, model_factory=factory, browser_factory=ReadOnlyBrowser,
                             output=tmp_path / 'artifacts')
    try:
        assert controller.ask('Read the page') == 'Completed the task.'
        assert requested == [{'thinking': False}, {'thinking': None}]
        chats = [p for path, p in requests if path == '/api/chat']
        assert [p['think'] for p in chats] == [False, True, True]
    finally:
        controller.close()


@pytest.mark.parametrize('value', [0, 1, 'false', '', [], {}])
def test_invalid_profile_rejects_before_factories_or_output(tmp_path, value):
    calls = []
    with pytest.raises(ValueError, match='actor_thinking'):
        BrowserChat(tmp_path, actor_thinking=value,
                    model_factory=lambda **kwargs: calls.append(kwargs))
    assert not calls
    output = tmp_path / 'unstarted'
    with pytest.raises(ValueError, match='actor_thinking'):
        probe.run_probe(output, actor_thinking=value)
    assert not output.exists()
    with pytest.raises(ValueError, match='actor_thinking'):
        cli._browser_session(tmp_path, {'browser': {'actor_thinking': value}})


@pytest.mark.parametrize('value', [None, False, True])
def test_cli_profile_uses_normal_controller_without_eager_model(tmp_path, value):
    controller = cli._browser_session(tmp_path, {'browser': {'actor_thinking': value}})
    assert controller.actor_thinking is value
    assert controller._model is None and controller._router is None
    controller.close()


def test_explicit_actor_role_uses_actor_budget_even_without_thinking(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(LocalOllama, 'request', lambda self, path, payload=None:
                        sent.append(deepcopy(payload)) or {'done': True})
    journal = Journal(tmp_path, lambda text: text, ())
    limits = {'route_calls': 1, 'max_tools': 2}
    actor = probe.LoggedModel(journal, time.monotonic()+30, thinking=False,
                              purpose='actor', limits=limits)
    for _ in range(3):
        actor.request('/api/chat', {'messages': []})
    with pytest.raises(RuntimeError, match='actor request limit'):
        actor.request('/api/chat', {'messages': []})
    assert len(sent) == 3 and all(e['purpose'] == 'actor' for e in actor.events)
    router = probe.LoggedModel(journal, time.monotonic()+30, thinking=False,
                               purpose='router', limits=limits)
    router.request('/api/chat', {'messages': []})
    with pytest.raises(RuntimeError, match='routing request limit'):
        router.request('/api/chat', {'messages': []})
    assert len(sent) == 4


@pytest.mark.parametrize('requested,resolved', [(None, True), (False, False)])
def test_probe_profile_preserves_full_task_and_post_stop_grade(tmp_path, provider, monkeypatch,
                                                            requested, resolved):
    origin, requests = provider
    original_init = LocalOllama.__init__
    def local_provider(self, *args, **kwargs):
        original_init(self, *args, base_url=origin, **kwargs)
    monkeypatch.setattr(LocalOllama, '__init__', local_provider)
    monkeypatch.setattr(probe, 'Browser', ReadOnlyBrowser)
    output = tmp_path / 'trial'
    result = probe.run_probe(output, difficulty='small', actor_thinking=requested)
    manifest = json.loads((output / 'manifest.json').read_text())
    assert manifest['actor_thinking'] is requested and result['actor_thinking'] is requested
    assert manifest['seed'] == 1103 and manifest['difficulty'] == 'small'
    assert manifest['limits'] == {'max_tools': 160, 'seconds': 600,
                                  'context_chars': 120000, 'route_calls': 1}
    site_origin = manifest['prompt'].split('/directory')[0].split()[-1]
    assert manifest['prompt'] == probe.task_prompt(site_origin)
    assert manifest['typed_inputs'] == [manifest['prompt'], '/exit']
    assert manifest['interventions'] == [] and manifest['completion_callback'] is False
    assert result['router_model_calls'] == 1 and result['actor_model_calls'] == 2
    assert result['actor_model_instances'] == 1 and result['model_actions_match_dispatch']
    assert result['model_final'] == 'Completed the task.'
    assert not result['passed'] and not result['grade']['passed']
    assert result['outreach_summary']['targets'] == 12
    assert result['outreach_summary']['completed'] == 0 and result['outgoing_messages'] == []
    assert result['grade_calls'] == 1 and result['browsers_closed']
    assert result['main_backend_calls'] == 0 and result['main_context_empty']
    assert result['private_prompt_calls'] == [] and result['source_unchanged']
    assert [(p['purpose'], p['thinking']) for p in result['model_profiles']] == [
        ('router', False), ('actor', resolved)]
    calls = [json.loads(line) for line in (output / 'model-calls.jsonl').read_text().splitlines()]
    actor_calls = [c for c in calls if c['purpose'] == 'actor' and c['path'] == '/api/chat']
    assert len(actor_calls) == 2 and all(c['payload']['think'] is resolved for c in actor_calls)
    assert all(c['payload']['options']['num_predict'] == 8192 for c in actor_calls)
    assert all([m['content'] for m in c['payload']['messages'] if m['role'] == 'user'] ==
               [manifest['prompt']] for c in actor_calls)
    assert len([p for path, p in requests if path == '/api/chat']) == 3


@pytest.mark.parametrize('args,expected', [([], None), (['--no-thinking'], False)])
def test_probe_command_line_is_opt_in(tmp_path, monkeypatch, capsys, args, expected):
    seen = []
    def run(output, **kwargs):
        seen.append((output, kwargs))
        return {'stop_reason': 'test', 'passed': False, 'source_unchanged': True,
                'seconds': 0, 'outreach_summary': {}}
    monkeypatch.setattr(probe, 'run_probe', run)
    monkeypatch.setattr(sys, 'argv', ['probe', '--output', str(tmp_path), '--difficulty', 'small', *args])
    probe.main()
    expected_options = {'difficulty': 'small'}
    if expected is not None:
        expected_options['actor_thinking'] = expected
    assert seen == [(tmp_path, expected_options)]
    assert json.loads(capsys.readouterr().out)['passed'] is False
