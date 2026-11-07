"""Independent voice controls and truthful task-end announcements.

Requirements: docs/voice-controls-verification.md. Tests never record or play
audio and never contact a speech service or model.
"""
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

from ledger import chat, voice
from ledger.llm import FakeBackend


class Mouth:
    id = 'local-test'
    def __init__(self):
        self.said = []
    def speak(self, text):
        self.said.append(text)


class EarSession:
    def __init__(self):
        self.listening = True
        self.calls = []
    def read(self, prompt='> '):
        self.calls.append(prompt)
        return 'spoken request'


def controls():
    made = []
    mouth, ear = Mouth(), EarSession()
    def input_factory():
        made.append('input')
        return ear
    def tts_factory():
        made.append('tts')
        return mouth
    control = voice.VoiceControls(input_factory=input_factory, tts_factory=tts_factory)
    return control, mouth, ear, made


def test_bare_controls_are_lazy_and_directions_are_independent():
    control, mouth, ear, made = controls()
    assert made == []
    assert not control.input_enabled and not control.responses_enabled
    assert 'off' in control.command('/voice-input status')
    assert made == []
    assert 'on' in control.command('/voice-response on')
    assert made == ['tts'] and not control.input_enabled
    control.command('/voice-input on')
    assert made == ['tts', 'input']
    control.command('/voice-response off')
    assert control.input_enabled and not control.responses_enabled
    control.command('/voice-input')
    assert not control.input_enabled and mouth.said == []


def test_enabled_input_never_handles_confirmation_prompts():
    control, _, ear, _ = controls()
    typed = []
    control.bind(lambda prompt: typed.append(prompt) or 'n', lambda text: None)
    control.command('/voice-input on')
    assert control.read('run the episode? [Y/n] ') == 'n'
    assert ear.calls == [] and len(typed) == 1
    assert control.read('> ') == 'spoken request'
    control.command('/voice-input off')
    assert control.read('> ') == 'n' and len(ear.calls) == 1


def test_bad_commands_do_not_change_state_or_create_dependencies():
    control, _, _, made = controls()
    assert 'usage' in control.command('/voice-response maybe')
    assert 'usage' in control.command('/voice-input on extra')
    assert control.command('/unrelated') is None
    assert made == [] and not control.responses_enabled and not control.input_enabled


def test_tts_only_does_not_require_recorder_or_stt_and_errors_keep_typing():
    def missing():
        raise RuntimeError('local speech dependency missing')
    mouth = Mouth()
    control = voice.VoiceControls(input_factory=missing, tts_factory=lambda: mouth)
    control.command('/voice-response on')
    assert 'unavailable' in control.command('/voice-input on')
    assert control.responses_enabled and not control.input_enabled
    control.bind(lambda prompt: 'typed', lambda text: None)
    assert control.read('> ') == 'typed'
    control.on_completion('browser', 'returned', 'The account summary is visible.')
    assert len(mouth.said) == 1 and 'report' in mouth.said[0].lower()


def test_only_enabled_final_updates_speak_and_private_values_are_redacted():
    control, mouth, _, _ = controls()
    control.bind(lambda prompt: '', lambda text: None,
                 redact=lambda text: text.replace('private-token', '[REDACTED]'))
    control.on_completion('chat', 'returned', 'First answer.')
    assert mouth.said == []
    control.command('/voice-response on')
    control.on_completion('browser', 'returned', 'private-token appears in the account summary.')
    assert len(mouth.said) == 1 and 'private-token' not in mouth.said[0]
    control.command('/voice-response off')
    control.on_completion('change', 'passed', 'All checks passed.')
    assert len(mouth.said) == 1


def test_a_failed_speaker_disables_only_responses():
    control, _, _, _ = controls()
    class Broken:
        id = 'local-broken'
        def speak(self, text):
            raise RuntimeError('speaker stopped')
    control._tts_factory = Broken
    control.command('/voice-response on')
    control.command('/voice-input on')
    control.on_completion('chat', 'returned', 'Hello.')
    assert not control.responses_enabled and control.input_enabled


def test_unsuccessful_speech_result_is_not_reported_as_enabled():
    control, _, _, _ = controls()
    output = []
    control.bind(lambda prompt: '', output.append)
    control._tts_factory = lambda: SimpleNamespace(id='local-failed', speak=lambda text: False)
    control.command('/voice-response on')
    control.on_completion('chat', 'returned', 'Hello.')
    assert not control.responses_enabled
    assert output == ['Voice response failed; continuing with text.']


@pytest.mark.parametrize('result', [SimpleNamespace(returncode=1), OSError('no speaker')])
def test_windows_speech_engine_reports_local_process_failure(monkeypatch, result):
    engine = voice.SapiTTS.__new__(voice.SapiTTS)
    engine.powershell = 'powershell'
    def run(*args, **kwargs):
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(voice.subprocess, 'run', run)
    assert engine.speak('A response.') is False


@contextmanager
def busy(_label):
    yield lambda _text: None


def test_repl_handles_commands_before_routing_and_speaks_only_final_reply(tmp_path):
    control, mouth, _, made = controls()
    calls = []
    conv = chat.Conversation(FakeBackend(lambda prompt: calls.append(prompt) or 'A useful answer.'))
    lines = iter(['/voice-response on', 'First question', '/voice-response status',
                  '/voice-response off', 'Second question', '/voice-input status', '/exit'])
    output = []
    assert chat.repl(conv, tmp_path, input_fn=lambda prompt: next(lines),
                     output_fn=output.append, voice=control, busy=busy, greet=False) == 0
    assert len(calls) == 2 and len(mouth.said) == 1 and made == ['tts']
    assert all('/voice-' not in turn.text for turn in conv.turns)
    assert any('responses: on' in text.lower() for text in output)


def test_bare_cli_can_enable_responses_without_initializing_speech_input(tmp_path, monkeypatch, capsys):
    from ledger import cli
    mouth = Mouth()
    lines = iter(['/voice-response on', 'Explain this function', '/voice-response off', '/exit'])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, '_config', lambda root: {'backend': {'id': 'fake'}})
    monkeypatch.setattr(cli, '_backend', lambda *args: FakeBackend('A useful answer.'))
    monkeypatch.setattr(cli, '_browser_session', lambda *args: None)
    monkeypatch.setattr('ledger.tui.interactive', lambda: False)
    monkeypatch.setattr('ledger.sessions.new_path', lambda root: tmp_path / 'session.jsonl')
    monkeypatch.setattr('builtins.input', lambda prompt: next(lines))
    monkeypatch.setattr(voice, 'resolve_tts', lambda *args: mouth)
    def unexpected_input_dependency(*args, **kwargs):
        raise AssertionError('output-only mode must not build STT or a recorder')
    monkeypatch.setattr(voice, 'WhisperCppSTT', unexpected_input_dependency)
    monkeypatch.setattr(voice, 'Recorder', unexpected_input_dependency)
    monkeypatch.setattr(cli, '_voice_session', unexpected_input_dependency)
    assert cli.main([]) == 0
    assert mouth.said == ['A useful answer.']
    assert 'A useful answer.' in capsys.readouterr().out


@pytest.mark.parametrize('failure', [None, RuntimeError('private-token failed'), KeyboardInterrupt()])
def test_browser_notifications_are_redacted_local_and_truthful(tmp_path, failure):
    from ledger.journal import Journal
    control, mouth, _, _ = controls()
    control.command('/voice-response on')
    class Browser:
        active = False
        def route(self, text):
            return 'browser', ''
        def ask(self, text, progress=None):
            if progress:
                progress('private-token internal tool status')
            if failure is not None:
                raise failure
            return 'private-token is visible. The task is complete.'
        def redact(self, text):
            return text.replace('private-token', '[REDACTED]')
        def clear(self):
            self.active = False
        def close(self):
            self.clear()
    backend_calls, output = [], []
    journal_path = tmp_path / 'private.jsonl'
    journal = Journal(str(journal_path))
    conv = chat.Conversation(FakeBackend(lambda prompt: backend_calls.append(prompt) or 'wrong'), journal=journal)
    lines = iter(['Browse the private page', '/exit'])
    chat.repl(conv, tmp_path, input_fn=lambda prompt: next(lines), output_fn=output.append,
              browser=Browser(), voice=control, busy=busy, greet=False)
    journal.close()
    assert backend_calls == [] and conv.turns == []
    assert len(mouth.said) == 1
    assert 'private-token' not in mouth.said[0] and 'tool status' not in mouth.said[0]
    assert 'private-token' not in journal_path.read_text(encoding='utf-8')
    if failure is None:
        assert mouth.said[0].startswith('Browser run returned. Ledger reports:')
        assert 'passed its checks' not in mouth.said[0]
    else:
        expected = 'cancelled' if isinstance(failure, KeyboardInterrupt) else 'failed'
        assert expected in mouth.said[0].lower()
        assert 'complete' not in mouth.said[0].lower()


def test_declined_change_speaks_cancelled_without_running_it(tmp_path):
    control, mouth, _, _ = controls()
    control.command('/voice-response on')
    ran = []
    lines = iter(['Please fix this', 'n', '/exit'])
    class Router:
        active = False
        def route(self, text): return 'change', 'Fix this'
        def redact(self, text): return text
        def close(self): pass
    chat.repl(chat.Conversation(FakeBackend('unused')), tmp_path,
              input_fn=lambda prompt: next(lines), output_fn=lambda text: None,
              runner=lambda *args, **kwargs: ran.append(args), browser=Router(),
              voice=control, busy=busy, greet=False)
    assert ran == [] and mouth.said == ['Change task was cancelled. ']


@pytest.mark.parametrize('success,expected', [(True, 'passed'), (False, 'failed')])
def test_change_notifications_use_actual_runner_outcome(tmp_path, success, expected):
    control, mouth, _, _ = controls()
    control.command('/voice-response on')
    lines = iter(['/do fix the test', '/exit'])
    def runner(task, progress=None):
        return {'success': success, 'summary_plain': 'Checks ' + expected + '.'}
    chat.repl(chat.Conversation(FakeBackend('unused')), tmp_path,
              input_fn=lambda prompt: next(lines), output_fn=lambda text: None,
              runner=runner, voice=control, busy=busy, greet=False)
    assert len(mouth.said) == 1 and expected in mouth.said[0].lower()
    if not success:
        assert 'task complete' not in mouth.said[0].lower()


def test_model_discovery_prefers_tiny_but_honours_explicit_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, 'HOME_DIR', tmp_path)
    monkeypatch.delenv('LEDGER_WHISPER_MODEL', raising=False)
    folder = tmp_path / 'whisper' / 'models'
    folder.mkdir(parents=True)
    (folder / 'ggml-base.en.bin').write_bytes(b'base')
    (folder / 'ggml-tiny.en.bin').write_bytes(b'tiny')
    assert Path(voice.find_whisper()[1]).name == 'ggml-tiny.en.bin'
    monkeypatch.setenv('LEDGER_WHISPER_MODEL', str(folder / 'ggml-base.en.bin'))
    assert Path(voice.find_whisper()[1]).name == 'ggml-base.en.bin'


def test_setup_defaults_to_tiny_and_recognizes_real_little_endian_ggml(tmp_path, monkeypatch):
    from ledger import whisper_setup
    assert whisper_setup.MODEL_NAME == 'ggml-tiny.en.bin'
    monkeypatch.setattr(whisper_setup, 'MODELS_DIR', tmp_path)
    def download(url, path, echo=print):
        path.write_bytes(b'lmgg' + b'\0' * 1000001)
        return True
    monkeypatch.setattr(whisper_setup, '_download', download)
    assert whisper_setup.fetch_model(echo=lambda text: None)


@pytest.mark.parametrize('url', ['https://example.com', 'http://192.168.1.2:8124',
                                  'http://user:password@127.0.0.1:8124', 'http://127.0.0.1.evil.test'])
def test_voiceforge_rejects_nonlocal_speech_destinations_before_any_io(url, monkeypatch):
    monkeypatch.setattr(voice, 'find_player', lambda: ['player'])
    requests = []
    monkeypatch.setattr(voice.VoiceForgeTTS, '_get', lambda *args, **kwargs: requests.append(args) or {'ok': True})
    with pytest.raises(ValueError):
        voice.VoiceForgeTTS(url=url)
    assert requests == []


def test_local_speech_service_cannot_redirect_private_text_and_ignores_proxies(monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            requests.append(self.path)
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_POST(self):
            self.rfile.read(int(self.headers.get('Content-Length', '0')))
            requests.append(self.path)
            self.send_response(302)
            self.send_header('Location', '/redirected-private-text')
            self.send_header('Content-Length', '0')
            self.end_headers()
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:1')
    monkeypatch.setenv('http_proxy', 'http://127.0.0.1:1')
    monkeypatch.setenv('NO_PROXY', '')
    monkeypatch.setenv('no_proxy', '')
    monkeypatch.setattr(voice, 'find_player', lambda: ['never-play'])
    try:
        engine = voice.VoiceForgeTTS(url=f'http://127.0.0.1:{server.server_port}')
        assert engine.speak('private-token must remain on the loopback origin') is False
        assert requests == ['/health', '/speak']
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
