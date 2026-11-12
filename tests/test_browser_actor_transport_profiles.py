"""Normal actor JSON opt-in: real loopback HTTP with scripted model responses."""
from contextlib import contextmanager
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from types import SimpleNamespace

import pytest

from ledger import cli
from ledger.browser import Browser, BrowserAgent, LocalOllama, function_tool
from ledger.browser_chat import BrowserChat, ROUTE_SCHEMA, ROUTE_SYSTEM
from ledger.browser_work import WORK_TOOLS


@contextmanager
def scripted_http():
    requests, raw_decisions = [], []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args): pass
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path, payload))
            if self.path == '/api/show':
                response = {'details': {'format': 'gguf'}, 'capabilities': ['tools', 'thinking'],
                            'template': '{{ message.thinking }}'}
            elif payload.get('format') == ROUTE_SCHEMA:
                response = {'message': {'content': json.dumps({'intent': 'browser', 'task': '', 'needs_login': False})}}
            else:
                step = len([p for path, p in requests if path == '/api/chat' and p.get('format') != ROUTE_SCHEMA])
                decision = ({'tool': 'browser_click', 'arguments': {'ref': 'visible-' + str(step)}}
                            if step <= 2 else {'answer': 'Observed two control receipts.'})
                if 'format' in payload:
                    raw = '  ' + json.dumps(decision, separators=(', ', ': ')) + '\n'
                    raw_decisions.append(raw)
                    message = {'content': raw}
                elif step <= 2:
                    message = {'content': '', 'tool_calls': [{'id': 'native-' + str(step),
                        'function': {'name': decision['tool'], 'arguments': decision['arguments']}}]}
                else:
                    message = {'content': decision['answer']}
                response = {'message': message}
            response.update(done=True, done_reason='stop', prompt_eval_count=1000, eval_count=40)
            body = json.dumps(response).encode('utf-8')
            self.send_response(200); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        yield 'http://127.0.0.1:' + str(server.server_port), requests, raw_decisions
    finally:
        server.shutdown(); thread.join(timeout=5); server.server_close()


class DynamicControls:
    """UI double only; transport, declaration, controller and agent are actual."""
    logins = None
    redact = staticmethod(lambda value: value)
    def __init__(self, output, *, headless=False):
        self.calls = []; self.closed = False
    @property
    def tools(self):
        return [] if len(self.calls) == 2 else [function_tool('browser_click', 'Click a visible control.',
            {'ref': {'type': 'string', 'enum': ['visible-' + str(len(self.calls)+1)]}}, ['ref'])]
    def call(self, name, args):
        assert name == 'browser_click' and args == {'ref': 'visible-' + str(len(self.calls)+1)}
        self.calls.append((name, deepcopy(args))); return {'text': 'Control receipt ' + str(len(self.calls))}
    def close(self): self.closed = True


@pytest.mark.parametrize('transport', ['omitted', False, True])
@pytest.mark.parametrize('thinking', [None, False])
def test_actor_transport_normal_controller_wire_router_and_history(tmp_path, transport, thinking):
    selected = transport is True
    with scripted_http() as (origin, requests, raw):
        created, preflights, browsers = [], [], []
        def factory(role):
            # Strict existing signature proves no new model-factory keyword.
            def create(*, thinking=None):
                class Model(LocalOllama):
                    def preflight(self):
                        preflights.append((role, self.json_tools)); return super().preflight()
                model = Model(base_url=origin, thinking=thinking)
                created.append((role, thinking, model)); return model
            return create
        def browser_factory(*args, **kwargs):
            browser = DynamicControls(*args, **kwargs); browsers.append(browser); return browser
        kwargs = {} if transport == 'omitted' else {'actor_json_tools': transport}
        controller = BrowserChat(tmp_path, model_factory=factory('actor'), router_model_factory=factory('router'),
            browser_factory=browser_factory, actor_thinking=thinking, **kwargs)
        assert created == [] and browsers == []
        task = 'Click the two visible test controls and report their receipts.'
        try:
            assert controller.ask(task) == 'Observed two control receipts.'
            assert [(role, requested) for role, requested, _ in created] == [('router', False), ('actor', thinking)]
            assert preflights == [('router', False), ('actor', selected)]
            chats = [p for path, p in requests if path == '/api/chat']
            assert len(chats) == 4
            route, *actors = chats
            assert route['format'] == ROUTE_SCHEMA and route['messages'][0]['content'] == ROUTE_SYSTEM
            assert route['think'] is False and route['options'] == {
                'temperature': 0.7, 'top_p': 0.8, 'top_k': 20, 'min_p': 0, 'num_ctx': 32768, 'num_predict': 512}
            resolved = thinking is not False
            for payload in actors:
                assert payload['think'] is resolved
                assert payload['options'] == {'temperature': 0.6 if resolved else 0.7,
                    'top_p': 0.95 if resolved else 0.8, 'top_k': 20, 'min_p': 0, 'num_ctx': 32768, 'num_predict': 8192}
                assert payload['truncate'] is False and payload['shift'] is False
                assert [m['content'] for m in payload['messages'] if m['role'] == 'user'] == [task]
                assert ('format' in payload) is selected and ('tools' in payload) is not selected
            if selected:
                for i, payload in enumerate(actors[:2], 1):
                    branch = next(row for row in payload['format']['oneOf'] if 'tool' in row['properties'])
                    assert branch['properties']['arguments']['properties']['ref']['enum'] == ['visible-' + str(i)]
                replay = [m for m in actors[2]['messages'] if m['role'] == 'assistant']
                assert [m['content'] for m in replay] == raw[:2]
                assert all('tool_calls' not in m for m in replay)
                stored = [m for m in controller._agent.messages if m['role'] == 'assistant']
                assert [m['_ledger_json_content'] for m in stored] == raw
                assert stored[0]['tool_calls'][0]['function'] == {'name': 'browser_click', 'arguments': {'ref': 'visible-1'}}
            else:
                assert actors[0]['tools'][0]['function']['parameters']['properties']['ref']['enum'] == ['visible-1']
                assert actors[1]['tools'][0]['function']['parameters']['properties']['ref']['enum'] == ['visible-2']
                assert actors[1]['messages'][-1]['tool_call_id'] == 'native-1'
            assert browsers[0].calls == [('browser_click', {'ref': 'visible-1'}), ('browser_click', {'ref': 'visible-2'})]
        finally:
            controller.close()
        assert browsers[0].closed


@pytest.mark.parametrize('value', [None, 0, 1, 'false', 'true', '', [], {}])
def test_actor_transport_strict_bool_before_root_or_factory_side_effects(tmp_path, value):
    class UnresolvedRoot:
        def __fspath__(self): pytest.fail('Invalid profile must reject before root resolution')
    calls = []
    with pytest.raises(ValueError, match='actor_json_tools'):
        BrowserChat(UnresolvedRoot(), actor_json_tools=value,
            model_factory=lambda **kwargs: calls.append(kwargs), output=tmp_path / 'unused')
    assert calls == [] and list(tmp_path.iterdir()) == []
    with pytest.raises(ValueError, match='actor_json_tools'):
        cli._browser_session(tmp_path, {'browser': {'actor_json_tools': value}})
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('value', ['omitted', False, True])
def test_actor_transport_cli_only_forwards_explicit_selection(tmp_path, monkeypatch, value):
    seen = []
    from ledger import browser_chat
    monkeypatch.setattr(browser_chat, 'BrowserChat', lambda *args, **kwargs: seen.append((args, kwargs)))
    cfg = {} if value == 'omitted' else {'browser': {'actor_json_tools': value}}
    cli._browser_session(tmp_path, cfg)
    expected = {'headless': False, 'output': None, 'max_tools': 1000, 'actor_thinking': None}
    if value != 'omitted': expected['actor_json_tools'] = value
    assert seen == [((tmp_path,), expected)]


@pytest.mark.parametrize('value', [False, True])
def test_actor_transport_cli_is_lazy_and_profile_survives_clear(tmp_path, value):
    controller = cli._browser_session(tmp_path, {'browser': {'actor_json_tools': value, 'actor_thinking': False}})
    assert controller.actor_json_tools is value and controller.actor_thinking is False
    assert controller._model is None and controller._router is None and list(tmp_path.iterdir()) == []
    controller.clear()
    assert controller.actor_json_tools is value and controller.actor_thinking is False
    controller.close()


@pytest.mark.parametrize('measured_prompt', [1000, 24000])
def test_actor_json_bootstrap_planning_checkpoint_uses_existing_governor(tmp_path, measured_prompt):
    requests, checkpoints = [], []
    b = Browser.__new__(Browser)
    b.logins = None; b._credential_mode = False; b._work = None
    b._work_scope = 'transport-bootstrap'; b._work_observations = b._work_observation_chars = 0
    b.data = SimpleNamespace(output=tmp_path)
    b.tools = deepcopy(WORK_TOOLS) + [function_tool('browser_snapshot', 'Synthetic wide declaration. '*1600, {}, [])]
    b.close = lambda: b.work.close()
    b._call = lambda *_: pytest.fail('Planning recovery must not invent a browser action')
    class Model(LocalOllama):
        def preflight(self): return {'capabilities': ['tools']}
        def request(self, path, payload=None):
            assert path == '/api/chat'; requests.append(deepcopy(payload))
            if payload.get('format') == ROUTE_SCHEMA:
                message = {'content': json.dumps({'intent': 'browser', 'task': '', 'needs_login': False})}
                return {'message': message, 'prompt_eval_count': 300, 'eval_count': 30}
            # Provider recovery menu: work_checkpoint and work_store (+ task_finish), nothing else.
            menu = {name for row in payload['format']['oneOf']
                    for name in row.get('properties', {}).get('tool', {}).get('enum', ['task_finish'])}
            only_checkpoint = 'work_checkpoint' in menu and menu <= {'work_checkpoint', 'work_store', 'task_finish'}
            if only_checkpoint:
                assert payload['options']['num_predict'] == 2048
                args = {'summary': 'My planning checkpoint.', 'next_step': 'Review available actions.'}
                checkpoints.append(deepcopy(args))
                return {'message': {'content': json.dumps({'tool': 'work_checkpoint', 'arguments': args})},
                        'prompt_eval_count': measured_prompt, 'eval_count': 50}
            assert measured_prompt == 1000
            return {'message': {'content': json.dumps({'answer': 'Planning checkpoint recorded; task incomplete.'})},
                    'prompt_eval_count': 2000, 'eval_count': 30}
    models = []
    def factory(*, thinking=None):
        model = Model(thinking=thinking); models.append(model); return model
    controller = BrowserChat(tmp_path, model_factory=factory, browser_factory=lambda *_args, **_kwargs: b,
        actor_thinking=False, actor_json_tools=True, max_tools=2)
    try:
        answer = controller.ask('Plan how to inspect this test page.')
        assert checkpoints == [{'summary': 'My planning checkpoint.', 'next_step': 'Review available actions.'}]
        assert models[-1]._budget().epoch == 1
        receipt = b.work.read_checkpoint(b._work_readback_checkpoint)
        assert receipt['summary'] == checkpoints[0]['summary']
        assert 'source_ids' not in receipt and 'record_keys' not in receipt
        assert models[-1].provider_usage.prompt_tokens == (2000 if measured_prompt == 1000 else 24000)
        assert 'incomplete' in answer.lower()
        if measured_prompt == 24000:
            assert controller._agent.exhausted and len(requests) == 2
        else:
            assert not controller._agent.exhausted and len(requests) == 3
    finally:
        controller.close()
