"""Pairing checks use synthetic credentials only, never the local DPAPI config."""
import base64
import builtins
from contextlib import nullcontext
import io
import json
import os
import re
import sys
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

from ledger import remote_pair


PAIR = {'url': 'https://ledger.example.test', 'control_token': 'synthetic-only-' + 'x' * 50,
        'key': base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('=')}


def test_pairing_contract_keeps_credentials_in_fragment():
    code = remote_pair.pairing_code(PAIR)
    decoded = json.loads(base64.urlsafe_b64decode(code + '=' * (-len(code) % 4)))
    assert decoded == {'url': PAIR['url'], 'token': PAIR['control_token'], 'key': PAIR['key']}
    output = io.StringIO()
    remote_pair.display_pairing(PAIR, output, columns=200, ansi=True)
    assert PAIR['url'] in output.getvalue() and code in output.getvalue()


def test_actual_terminal_halfblocks_decode_to_fragment_pairing_url():
    cv2 = pytest.importorskip('cv2')
    np = pytest.importorskip('numpy')
    link = PAIR['url'] + '/#pair=' + remote_pair.pairing_code(PAIR)
    rendered = remote_pair.terminal_qr(link, columns=200)
    assert rendered
    assert '\x1b[38;2;0;0;0m' in rendered and '\x1b[48;2;255;255;255m' in rendered
    lines = re.sub(r'\x1b\[[0-9;]*m', '', rendered).splitlines()
    decoded_rows = []
    blocks = {' ': (False, False), '\u2580': (True, False), '\u2584': (False, True), '\u2588': (True, True)}
    for line in lines:
        decoded_rows.extend([[blocks[char][half] for char in line] for half in (0, 1)])
    modules = np.array(decoded_rows, dtype=np.uint8)
    assert not modules[:4].any() and not modules[-4:].any()
    assert not modules[:, :4].any() and not modules[:, -4:].any()
    bitmap = np.repeat(np.repeat((1 - modules) * 255, 8, axis=0), 8, axis=1)
    decoded, points, _ = cv2.QRCodeDetector().detectAndDecode(bitmap)
    assert points is not None and decoded == link
    parsed = urlsplit(decoded)
    assert not parsed.query and parse_qs(parsed.fragment)['pair'] == [remote_pair.pairing_code(PAIR)]


def test_narrow_terminal_falls_back_without_wrapping_qr():
    output = io.StringIO()
    remote_pair.display_pairing(PAIR, output, columns=30, ansi=True)
    text = output.getvalue()
    assert remote_pair.pairing_code(PAIR) in text
    assert 'QR unavailable' in text and '\x1b[' not in text


def test_missing_optional_qrcode_falls_back(monkeypatch):
    original = builtins.__import__
    def unavailable(name, *args, **kwargs):
        if name == 'qrcode':
            raise ModuleNotFoundError('synthetic missing optional module')
        return original(name, *args, **kwargs)
    monkeypatch.setattr(builtins, '__import__', unavailable)
    output = io.StringIO()
    remote_pair.display_pairing(PAIR, output, columns=200, ansi=True)
    assert remote_pair.pairing_code(PAIR) in output.getvalue()
    assert 'QR unavailable' in output.getvalue()


def test_non_ansi_terminal_uses_copy_code():
    output = io.StringIO()
    remote_pair.display_pairing(PAIR, output, columns=200, ansi=False)
    assert remote_pair.pairing_code(PAIR) in output.getvalue()
    assert '\x1b[' not in output.getvalue()


def test_main_refuses_redirected_output_before_loading_private_config(monkeypatch):
    monkeypatch.setattr(sys, 'stdout', io.StringIO())
    def forbidden(*args):
        pytest.fail('Private config must not be read when output is redirected')
    monkeypatch.setattr(remote_pair, 'read_config', forbidden)
    with pytest.raises(SystemExit, match='interactive terminal'):
        remote_pair.main()


def test_main_interactive_flow_uses_synthetic_config_only(monkeypatch):
    class Terminal(io.StringIO):
        def isatty(self):
            return True
    output = Terminal()
    monkeypatch.setattr(sys, 'stdout', output)
    monkeypatch.setattr(remote_pair, 'read_config', lambda path: PAIR)
    monkeypatch.setattr(remote_pair, 'console_ansi', lambda stream: nullcontext(True))
    monkeypatch.setattr(remote_pair.shutil, 'get_terminal_size', lambda fallback: os.terminal_size((80, 50)))
    monkeypatch.setattr(builtins, 'input', lambda prompt: '')
    remote_pair.main()
    assert 'Scan this QR' in output.getvalue()
    assert remote_pair.pairing_code(PAIR) in output.getvalue()


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows console mode restoration')
def test_windows_console_mode_is_restored_after_output_failure(monkeypatch):
    import ctypes
    import msvcrt
    calls = []
    class Api:
        def __init__(self, function):
            self.function = function
        def __call__(self, *args):
            return self.function(*args)
    def get_mode(handle, mode):
        mode._obj.value = 1
        return 1
    kernel = SimpleNamespace(GetConsoleMode=Api(get_mode),
                             SetConsoleMode=Api(lambda handle, mode: calls.append((handle, mode)) or 1))
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(kernel32=kernel))
    monkeypatch.setattr(msvcrt, 'get_osfhandle', lambda fileno: 123)
    stream = SimpleNamespace(encoding='utf-8', fileno=lambda: 7)
    with pytest.raises(RuntimeError, match='synthetic output failure'):
        with remote_pair.console_ansi(stream) as supported:
            assert supported
            raise RuntimeError('synthetic output failure')
    assert calls == [(123, 5), (123, 1)]


def test_pairing_link_is_what_the_qr_encodes(monkeypatch):
    seen = []
    monkeypatch.setattr(remote_pair, 'terminal_qr', lambda link, columns: seen.append(link))
    remote_pair.display_pairing(PAIR, io.StringIO(), columns=200, ansi=True)
    assert seen == [PAIR['url'].rstrip('/') + '/#pair=' + remote_pair.pairing_code(PAIR)]
    assert seen == [remote_pair.pairing_link(PAIR)]
