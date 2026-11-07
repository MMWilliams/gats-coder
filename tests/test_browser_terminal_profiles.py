"""Normal terminal-profile wiring and post-stop grading; no inference."""
from contextlib import contextmanager
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
from types import SimpleNamespace

import pytest

from experiments import browser_directory_greetings_probe as probe
from experiments.browser_lab.server import LabStore
from experiments.browser_login_probe import Journal
from ledger import browser_chat, cli
from ledger.browser import LocalOllama, function_tool
from ledger.browser_chat import BrowserChat, ROUTE_SCHEMA, ROUTE_SYSTEM


PROTOCOL = 'task_finish-v1'
DECISION = {'status': 'completed', 'summary': 'No outreach action was observed.'}


@pytest.mark.parametrize('bad', [None, False, True, 0, 1, '', 'task_finish', 'legacy ', [], {}])
def test_terminal_protocol_invalid_before_all_side_effects(tmp_path, monkeypatch, bad):
    class Unresolved:
        def __fspath__(self): pytest.fail('Protocol must validate before root resolution')
    started = []
    monkeypatch.setattr(probe, 'serve_lab', lambda *a, **k: started.append(True))
    with pytest.raises(ValueError, match='completion[_ ]protocol'):
        BrowserChat(Unresolved(), completion_protocol=bad, model_factory=lambda **k: started.append(True))
    with pytest.raises(ValueError, match='completion[_ ]protocol'):
        cli._browser_session(tmp_path, {'browser': {'completion_protocol': bad}})
    with pytest.raises(ValueError, match='completion[_ ]protocol'):
        probe.run_probe(tmp_path / 'not-created', completion_protocol=bad)
    assert started == [] and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('selection', ['omitted', 'legacy', PROTOCOL])
def test_terminal_cli_normal_selection_keeps_legacy_kwargs(tmp_path, monkeypatch, selection):
    seen = []
    monkeypatch.setattr(browser_chat, 'BrowserChat', lambda *a, **k: seen.append((a, k)))
    config = {} if selection == 'omitted' else {'browser': {'completion_protocol': selection}}
    cli._browser_session(tmp_path, config)
    expected = {'headless': False, 'output': None, 'max_tools': 1000, 'actor_thinking': None}
    if selection != 'omitted': expected['completion_protocol'] = selection
    assert seen == [((tmp_path,), expected)]


@pytest.mark.parametrize('selection', ['omitted', 'legacy'])
def test_terminal_legacy_custom_model_and_agent_signatures_unchanged(tmp_path, monkeypatch, selection):
    seen = []
    class Model:
        __slots__ = ('json_tools',)
        def preflight(self): seen.append(('preflight', self.json_tools))
    class Agent:
        def __init__(self, model, browser, *, max_tools, context_chars):
            seen.append(('agent', max_tools, context_chars))
    class UI:
        def close(self): seen.append(('close',))
    def factory(*, thinking=None):
        seen.append(('factory', thinking)); return Model()
    monkeypatch.setattr(browser_chat, 'BrowserAgent', Agent)
    selected = {} if selection == 'omitted' else {'completion_protocol': selection}
    controller = BrowserChat(tmp_path, model_factory=factory, browser_factory=lambda *a, **k: UI(), **selected)
    controller._start(); controller.close()
    assert seen == [('factory', None), ('preflight', False), ('agent', 1000, 120000), ('close',)]


@contextmanager
def terminal_http(decision, *, json_mode, retry=False, fail_after_rejection=False):
    requests, responses, order = [], [], []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args): pass
        def do_POST(self):
            value = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path, deepcopy(value)))
            status = 200
            if self.path == '/api/show':
                response = {'details': {'format': 'gguf'}, 'capabilities': ['tools']}
            elif value.get('format') == ROUTE_SCHEMA:
                response = {'message': {'content': json.dumps({'intent': 'browser', 'task': '', 'needs_login': False})}}
            else:
                index = len(responses)
                arguments = {'status': 'invalid-status', 'summary': 'Invalid first attempt.'} if retry and index == 0 else decision
                if fail_after_rejection and index == 1:
                    status = 503
                    response = {'error': 'Scripted provider unavailable'}
                    order.append('actor_stop')
                elif json_mode:
                    message = {'content': '  ' + json.dumps({'tool': 'task_finish', 'arguments': arguments}) + '\n'}
                else:
                    # Raw native JSON-string arguments and ID must survive audit.
                    message = {'content': '', 'tool_calls': [{'id': f'finish-{index}', 'function': {
                        'name': 'task_finish', 'arguments': json.dumps(arguments, separators=(', ', ': '))}}]}
                if status == 200: response = {'message': message}
                responses.append(deepcopy(response))
                if not retry or index == 1: order.append('actor_stop')
            response.update(done=True, done_reason='stop', prompt_eval_count=1200, eval_count=40)
            body = json.dumps(response).encode('utf-8')
            self.send_response(status); self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler); server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        yield 'http://127.0.0.1:' + str(server.server_port), requests, responses, order
    finally:
        server.shutdown(); thread.join(timeout=5); server.server_close()


class NoOutreachUI:
    logins = None
    server = None
    redact = staticmethod(lambda value: value)
    tools = [function_tool('browser_snapshot', 'Observe the visible page.', {}, []),
             function_tool('browser_navigate', 'Visit a page.', {'url': {'type': 'string'}}, ['url'])]
    def __init__(self, output, **kwargs):
        self.scratch = Path(output) / 'scratch'; self.scratch.mkdir(parents=True)
        self.calls = []; self.closed = False
    def call(self, name, args):
        self.calls.append((name, deepcopy(args)))
        return {'text': 'No outreach actions have been performed.'}
    def close(self): self.closed = True


@pytest.mark.parametrize('json_mode', [False, True])
def test_terminal_normal_controller_real_wire_and_exact_authorship(tmp_path, json_mode):
    with terminal_http(DECISION, json_mode=json_mode) as (origin, requests, responses, _order):
        created, preflight = [], []
        def factory(role):
            def create(*, thinking=None):
                class Model(LocalOllama):
                    def preflight(self):
                        preflight.append((role, self.completion_protocol)); return super().preflight()
                model = Model(base_url=origin, thinking=thinking); created.append((role, thinking, model)); return model
            return create
        controller = BrowserChat(tmp_path, model_factory=factory('actor'), router_model_factory=factory('router'),
            browser_factory=NoOutreachUI, output=tmp_path / 'files', actor_thinking=False,
            actor_json_tools=json_mode, completion_protocol=PROTOCOL)
        try:
            answer = controller.ask('Inspect this public test page and report what happened.')
            assert answer == json.dumps(DECISION, ensure_ascii=False)
            agent = controller._agent
            assert agent.completion_channel == 'task_finish' and agent.terminal_decision == DECISION
            assert agent.terminal_receipt == {'protocol': PROTOCOL, 'tool': 'task_finish', 'decision': DECISION}
            assert len(agent.terminal_events) == 1 and agent.terminal_events[0]['accepted'] is True
            assert agent.terminal_events[0]['call'] == agent.terminal_call
            assert json.loads(agent.terminal_events[0]['result']['text']) == agent.terminal_receipt
            assert controller._browser.calls == []
            assert preflight == [('router', 'legacy'), ('actor', PROTOCOL)]
            assert [(role, thinking) for role, thinking, _ in created] == [('router', False), ('actor', False)]
            chats = [p for path, p in requests if path == '/api/chat']
            assert len(chats) == 2 and chats[0]['format'] == ROUTE_SCHEMA
            assert chats[0]['messages'][0]['content'] == ROUTE_SYSTEM and chats[0]['options']['num_predict'] == 512
            assert chats[1]['options']['num_predict'] == 8192
            if json_mode:
                assert all('answer' not in branch.get('properties', {}) for branch in chats[1]['format']['oneOf'])
                assert any(branch['properties']['tool']['enum'] == ['task_finish'] for branch in chats[1]['format']['oneOf'])
                assert any(m.get('_ledger_json_content') == responses[0]['message']['content'] for m in agent.messages)
            else:
                assert 'task_finish' in [t['function']['name'] for t in chats[1]['tools']]
                assert agent.terminal_call == responses[0]['message']['tool_calls'][0]
        finally:
            controller.close()


@pytest.mark.parametrize('json_mode,status,retry', [(False, 'completed', False), (True, 'completed', False),
    (False, 'blocked', False), (True, 'incomplete', False), (False, 'completed', True)])
def test_terminal_probe_real_sqlite_never_accepts_false_completion_and_keeps_attempts(
        tmp_path, monkeypatch, json_mode, status, retry):
    decision = {**DECISION, 'status': status}
    with terminal_http(decision, json_mode=json_mode, retry=retry) as (origin, requests, responses, order):
        original_init, original_grade = LocalOllama.__init__, LabStore.grade
        def init(self, *args, **kwargs): original_init(self, *args, base_url=origin, **kwargs)
        class UI(NoOutreachUI):
            def close(self): super().close(); order.append('browser_closed')
        def grade(store): order.append('grade'); return original_grade(store)
        monkeypatch.setattr(LocalOllama, '__init__', init)
        monkeypatch.setattr(probe, 'Browser', UI)
        monkeypatch.setattr(LabStore, 'grade', grade)
        output = tmp_path / 'trial'
        result = probe.run_probe(output, difficulty='small', actor_thinking=False,
            actor_json_tools=json_mode, completion_protocol=PROTOCOL)
    assert result['error'] is None and result['completion_protocol'] == PROTOCOL
    assert result['completion_channel'] == result['stop_reason'] == 'task_finish'
    assert result['terminal_decision'] == decision
    assert result['terminal_receipt'] == {'protocol': PROTOCOL, 'tool': 'task_finish', 'decision': decision}
    assert result['terminal_calls_match_receipt'] and result['model_actions_match_dispatch']
    assert len(result['terminal_events']) == len(result['model_terminal_calls']) == (2 if retry else 1)
    assert [x['accepted'] for x in result['terminal_events']] == ([False, True] if retry else [True])
    assert result['terminal_call'] == result['terminal_events'][-1]['call']
    assert result['model_final'] is None and result['model_finals'] == []
    assert result['answers'] == [json.dumps(decision, ensure_ascii=False)]
    assert result['passed'] is result['grade']['passed'] is False
    assert result['outgoing_messages'] == [] and result['outreach_summary']['completed'] == 0
    assert result['outreach_summary']['missing'] == result['outreach_summary']['targets'] == 12
    assert result['grade_calls'] == order.count('grade') == 1
    assert order.index('actor_stop') < order.index('browser_closed') < order.index('grade')
    assert result['dispatched_tool_calls'] == 0
    assert result['source_unchanged'] and result['browsers_closed'] and result['session_metadata_only']
    assert result['main_backend_calls'] == 0 and result['main_context_empty']
    assert result['private_prompt_calls'] == []
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['completion_protocol'] == PROTOCOL and manifest['completion_callback'] is False
    assert manifest['limits'] == {'max_tools': 160, 'seconds': 600, 'context_chars': 120000, 'route_calls': 1}
    assert manifest['typed_inputs'] == result['consumed_inputs'] == [manifest['prompt'], '/exit']
    if not json_mode:
        assert [e['call'] for e in result['terminal_events']] == [r['message']['tool_calls'][0] for r in responses]


def test_terminal_dispatch_hook_checks_deadline_and_preserves_ui_boundary(tmp_path):
    raw = NoOutreachUI(tmp_path)
    wrapper = probe.UIBrowser(raw, Journal(tmp_path, lambda text: text, ()), time.monotonic()+30,
        'http://127.0.0.1:43210', index=0)
    wrapper.before_tool_dispatch('task_finish', DECISION)
    assert raw.calls == []
    with pytest.raises(ValueError, match='UI-only'): wrapper.call('task_finish', DECISION)
    with pytest.raises(ValueError, match='UI-only'): wrapper.before_tool_dispatch('browser_evaluate', {})
    with pytest.raises(ValueError, match='declared lab'): wrapper.before_tool_dispatch('browser_navigate', {'url': 'https://example.test'})
    wrapper.deadline = time.monotonic()-1
    with pytest.raises(TimeoutError, match='deadline'): wrapper.before_tool_dispatch('task_finish', DECISION)
    assert raw.calls == []


@pytest.mark.parametrize('flags,selected', [([], {}), (['--completion-protocol', 'legacy'], {}),
    (['--completion-protocol', PROTOCOL], {'completion_protocol': PROTOCOL})])
def test_terminal_probe_cli_only_forwards_opt_in(tmp_path, monkeypatch, capsys, flags, selected):
    import sys
    seen = []
    def run(output, **kwargs):
        seen.append((output, kwargs)); return {'stop_reason': 'test', 'passed': False,
            'source_unchanged': True, 'seconds': 0, 'outreach_summary': {}}
    monkeypatch.setattr(probe, 'run_probe', run)
    monkeypatch.setattr(sys, 'argv', ['probe', '--output', str(tmp_path), *flags])
    probe.main()
    assert seen == [(tmp_path, {'difficulty': 'baseline', **selected})]
    assert json.loads(capsys.readouterr().out)['passed'] is False


@pytest.mark.parametrize('bad', [{'function': None}, {'function': 'invalid'}, [], 'invalid-call'])
def test_terminal_poststop_malformed_envelope_is_preserved_as_failed_reconciliation(bad):
    finish = {'id': 'finish-exact', 'function': {'name': 'task_finish', 'arguments': DECISION}}
    events = [{'purpose': 'actor', 'path': '/api/chat', 'payload': {},
               'response': {'message': {'content': '', 'tool_calls': [bad, finish]}}}]
    authored = probe._terminal_model_calls(events)
    assert authored == [{'transport': 'native', 'call': finish, 'raw_content': ''}]
    actions = probe._terminal_model_actions(events)
    assert actions == [{'malformed_call': bad, 'name': None, 'arguments': None},
                       {'name': 'task_finish', 'arguments': DECISION}]
    assert [action for action in actions if action['name'] != 'task_finish'] != []
    assert events[0]['response']['message']['tool_calls'] == [bad, finish]


def test_terminal_rejected_receipt_survives_internal_clear_after_provider_error(tmp_path, monkeypatch):
    with terminal_http(DECISION, json_mode=False, retry=True, fail_after_rejection=True) as (origin, requests, responses, order):
        original_init, original_grade = LocalOllama.__init__, LabStore.grade
        def init(self, *args, **kwargs): original_init(self, *args, base_url=origin, **kwargs)
        class UI(NoOutreachUI):
            def close(self): super().close(); order.append('browser_closed')
        def grade(store): order.append('grade'); return original_grade(store)
        monkeypatch.setattr(LocalOllama, '__init__', init)
        monkeypatch.setattr(probe, 'Browser', UI)
        monkeypatch.setattr(LabStore, 'grade', grade)
        result = probe.run_probe(tmp_path / 'trial', difficulty='small', actor_thinking=False,
                                 completion_protocol=PROTOCOL)
    assert result['completion_channel'] is result['terminal_decision'] is result['terminal_receipt'] is None
    assert result['terminal_call'] is None and result['answers'] == []
    assert len(result['terminal_events']) == len(result['model_terminal_calls']) == 1
    event = result['terminal_events'][0]
    assert event['accepted'] is False and event['result']['text'].startswith('TOOL ERROR')
    assert event['call'] == responses[0]['message']['tool_calls'][0]
    assert result['terminal_calls_match_receipt'] and result['model_actions_match_dispatch']
    assert result['outgoing_messages'] == [] and result['grade']['passed'] is result['passed'] is False
    assert result['grade_calls'] == order.count('grade') == 1
    assert order.index('actor_stop') < order.index('browser_closed') < order.index('grade')
    assert result['browsers_closed'] and result['source_unchanged']


@pytest.mark.parametrize('mode', ['legacy', PROTOCOL])
def test_terminal_cleanup_observer_failure_cannot_preserve_private_context(tmp_path, mode):
    controller = BrowserChat(tmp_path, completion_protocol=mode)
    raw = NoOutreachUI(tmp_path)
    agent = SimpleNamespace(completion_channel=None, terminal_decision=None, terminal_receipt=None,
        terminal_call=None, terminal_events=[{'call': {'function': {'name': 'task_finish'}},
                                            'accepted': False, 'result': {'text': 'TOOL ERROR: invalid'}}])
    before = deepcopy(vars(agent)); seen = []
    controller._browser = raw; controller._agent = agent
    def observe(state):
        seen.append(deepcopy(state))
        state['terminal_events'][0]['call'].clear()
        raise RuntimeError('Scripted observer failure')
    controller._terminal_observer = observe
    if mode == PROTOCOL:
        with pytest.raises(RuntimeError, match='observer failure'): controller.clear()
        assert seen == [before]
    else:
        controller.clear(); assert seen == []
    assert raw.closed and controller._agent is controller._browser is controller._model is None
    assert vars(agent) == before


@pytest.mark.parametrize('operation', ['clear', 'close'])
def test_terminal_wrapped_observer_failure_still_delegates_private_cleanup(tmp_path, operation):
    controller = BrowserChat(tmp_path, completion_protocol=PROTOCOL)
    raw = NoOutreachUI(tmp_path)
    controller._browser = raw
    controller._agent = SimpleNamespace(completion_channel=None, terminal_decision=None,
        terminal_receipt=None, terminal_call=None, terminal_events=[])
    def fail_clean(_state): raise RuntimeError('observer-clean failure')
    wrapper = probe.TerminalLoggedController(controller, SimpleNamespace(clean=fail_clean))
    with pytest.raises(RuntimeError, match='observer-clean failure'):
        getattr(wrapper, operation)()
    assert raw.closed and controller._agent is controller._browser is controller._model is None
    if operation == 'close': assert controller._terminal_observer is None
    controller.close()
    assert controller._terminal_observer is None
