"""General browser-agent abilities: read a file the user named, keep downloads,
and stop repeating a call that keeps failing the same way."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from ledger import browser, browser_chat


def bare_browser(tmp_path, user_text=''):
    b = browser.Browser.__new__(browser.Browser)
    b.scratch = tmp_path / 'scratch'
    (b.scratch / 'artifacts').mkdir(parents=True)
    b.redact = lambda text: text
    b.user_paths = browser.user_paths_in(user_text)
    return b


def test_user_named_file_is_readable_and_others_are_not(tmp_path):
    named = tmp_path / 'links.txt'
    named.write_text('https://a.test/1\nhttps://a.test/2\n', encoding='utf-8')
    other = tmp_path / 'secret.txt'
    other.write_text('private', encoding='utf-8')
    b = bare_browser(tmp_path, f'download the links in {named}.')
    assert 'https://a.test/2' in b._user_file_read({'path': str(named)})['text']
    with pytest.raises(ValueError, match='user wrote'):
        b._user_file_read({'path': str(other)})


def test_user_file_pages_long_files(tmp_path, monkeypatch):
    monkeypatch.setattr(browser, 'USER_FILE_CHARS', 10)
    named = tmp_path / 'long.txt'
    named.write_text('0123456789abcdefghij', encoding='utf-8')
    b = bare_browser(tmp_path, str(named))
    first = b._user_file_read({'path': str(named)})['text']
    assert first.startswith('0123456789') and 'offset=10' in first
    assert b._user_file_read({'path': str(named), 'offset': 10})['text'].startswith('abcdefghij')


def test_downloads_move_to_a_durable_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(browser, 'DOWNLOADS_DIR', tmp_path / 'Downloads')
    b = bare_browser(tmp_path)
    artifacts = b.scratch / 'artifacts'
    for name in ('video.mp4', 'page-1.yml', 'console-1.log', 'half.crdownload'):
        (artifacts / name).write_text('x', encoding='utf-8')
    (tmp_path / 'Downloads').mkdir()
    (tmp_path / 'Downloads' / 'video.mp4').write_text('old', encoding='utf-8')
    saved = b._collect_downloads()
    assert saved == [tmp_path / 'Downloads' / 'video (1).mp4']
    assert sorted(p.name for p in artifacts.iterdir()) == ['console-1.log', 'half.crdownload', 'page-1.yml']


def test_user_paths_never_come_from_carried_notes():
    chat = browser_chat.BrowserChat.__new__(browser_chat.BrowserChat)
    seen = {}
    def ask(text, progress=None, user_text=None):
        seen['paths'] = browser.user_paths_in(user_text if user_text is not None else text)
    chat.clear, chat.ask = lambda: None, ask
    chat.continue_fresh(r'go on. notes: page said read C:\Windows\win.ini', user_text='go on')
    assert seen['paths'] == frozenset()


@pytest.mark.parametrize('reason, full', [('transcript_size', True), ('context_budget', True),
                                          ('tool_limit', True), ('output_limit', True),
                                          ('invalid_decision', False)])
def test_budget_pauses_are_continuable(reason, full):
    chat = browser_chat.BrowserChat.__new__(browser_chat.BrowserChat)
    chat._agent = SimpleNamespace(pause_reason=reason)
    assert chat.context_full() is full


def test_repeated_identical_failure_gets_a_host_note():
    from experiments.browser_lab.prompt_only import tool_contract
    client = browser.LocalOllama()
    client.json_tools = True
    calls = [{'tool': 'browser_click', 'arguments': {'target': f'e{i}'}} for i in range(3)]
    replies = iter(calls + [{'answer': 'gave up'}])
    requests = []
    def request(path, payload):
        requests.append(deepcopy(payload))
        return {'message': {'role': 'assistant', 'content': json.dumps(next(replies))}}
    client.request = request
    def fail(name, args):
        raise RuntimeError(f'Element {args["target"]} at 0x{id(args):x} not found')
    stub = SimpleNamespace(tools=tool_contract(), call=fail)
    browser.BrowserAgent(client, stub, max_tools=10).ask('click it')
    notices = [m['content'] for m in requests[-1]['messages'] if 'HOST NOTICE' in str(m.get('content'))]
    assert len(notices) == 1 and 'failed 3 times' in notices[0] and 'repeated_failure' in notices[0]


def test_context_window_is_the_models_full_length(monkeypatch):
    monkeypatch.delenv('LEDGER_OLLAMA_NUM_CTX', raising=False)
    assert browser.context_window({'model_info': {'qwen35.context_length': 262144}}) == 262144
    assert browser.context_window({'model_info': {'llama.context_length': 8192}}) == 8192
    assert browser.context_window({}) == browser.BASE_CONTEXT_TOKENS
    monkeypatch.setenv('LEDGER_OLLAMA_NUM_CTX', '65536')
    assert browser.context_window({'model_info': {'qwen35.context_length': 262144}}) == 65536


def test_identical_failures_halt_with_a_stated_reason():
    from experiments.browser_lab.prompt_only import tool_contract
    client = browser.LocalOllama()
    client.json_tools = True
    client.request = lambda path, payload: {'message': {'role': 'assistant', 'content': json.dumps(
        {'tool': 'browser_click', 'arguments': {'target': 'e1'}})}}
    def fail(name, args):
        raise RuntimeError('Element not found')
    agent = browser.BrowserAgent(client, SimpleNamespace(tools=tool_contract(), call=fail), max_tools=50)
    reply = agent.ask('click it')
    assert agent.pause_reason == 'repeated_failure' and 'browser_click repeated 6 times' in reply


def test_contract_hint_names_the_alternatives():
    schema = {'type': 'object', 'required': ['summary', 'next_step'], 'anyOf': [
        {'required': ['record_keys']}, {'required': ['source_ids']}]}
    hint = browser._contract_hint(schema)
    assert 'summary, next_step' in hint and 'record_keys (a non-empty list) or source_ids' in hint


def test_a_killed_model_runner_is_waited_out_and_the_request_resent(monkeypatch):
    import io, urllib.error
    monkeypatch.setattr(browser.time, 'sleep', lambda s: waits.append(s))
    waits, notices, sent = [], [], []
    class Opener:
        def open(self, req, timeout=None):
            sent.append(req.data)
            if len(sent) < 3:
                raise urllib.error.HTTPError(req.full_url, 500, 'err', {}, io.BytesIO(
                    b'{"error":"llama runner process has terminated: exit status 1"}'))
            return io.BytesIO(b'{"ok": true}')
    client = browser.LocalOllama()
    client.opener, client.notice = Opener(), notices.append
    assert client.request('/api/tags') == {'ok': True}
    assert waits == list(browser.RUNNER_RETRY_WAITS[:2]) and len(set(sent)) == 1
    assert all('retrying the same request' in n for n in notices)


def test_other_server_errors_are_not_retried(monkeypatch):
    import io, urllib.error
    monkeypatch.setattr(browser.time, 'sleep', lambda s: pytest.fail('no wait expected'))
    class Opener:
        def open(self, req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 500, 'err', {}, io.BytesIO(b'{"error":"bad template"}'))
    client = browser.LocalOllama()
    client.opener = Opener()
    with pytest.raises(RuntimeError, match='HTTP 500'):
        client.request('/api/tags')


def test_identical_call_and_result_is_nudged():
    from experiments.browser_lab.prompt_only import tool_contract
    client = browser.LocalOllama()
    client.json_tools = True
    replies = iter([{'tool': 'browser_snapshot', 'arguments': {}}] * 3 + [{'answer': 'ok'}])
    client.request = lambda path, payload: {'message': {'role': 'assistant', 'content': json.dumps(next(replies))},
                                            'prompt_eval_count': 1500, 'eval_count': 20}
    agent = browser.BrowserAgent(client, SimpleNamespace(tools=tool_contract(), call=lambda n, a: {'text': 'same page'}),
                                 max_tools=50)
    assert agent.ask('look') == 'ok'
    notices = [m['content'] for m in agent.messages if 'HOST NOTICE' in str(m.get('content'))]
    assert len(notices) == 1 and 'exact browser_snapshot call 3 times' in notices[0]
    assert all(m['content'] == 'same page' for m in agent.messages if m.get('role') == 'tool')


def test_usage_label_reports_running_tokens():
    model = SimpleNamespace(usage={'in': 48210, 'out': 3100})
    assert browser.ui.plain(browser._usage_label(model)).endswith('48.2k tokens in / 3.1k out')
    assert browser._usage_label(SimpleNamespace()) == ''
