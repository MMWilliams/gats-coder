"""Display controller pairing material only in the user's interactive terminal."""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import shutil
import sys

from .remote_protocol import encode, read_config


def pairing_code(config):
    return encode(json.dumps({'url': config['url'], 'token': config['control_token'],
                              'key': config['key']}, separators=(',', ':')).encode())


def pairing_link(config):
    # URL fragments stay in the browser and are immediately scrubbed by the UI.
    return config['url'].rstrip('/') + '/#pair=' + pairing_code(config)


def terminal_qr(link, columns):
    """Render two square QR modules per cell, including the four-module quiet zone."""
    try:
        import qrcode
    except ImportError:
        return None
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, border=4)
    qr.add_data(link)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    # Leave a column spare: the final cell must not trigger terminal auto-wrap.
    if len(matrix[0]) >= columns:
        return None
    white = [False] * len(matrix[0])
    blocks = {(False, False): ' ', (True, False): '\u2580',
              (False, True): '\u2584', (True, True): '\u2588'}
    color = '\x1b[38;2;0;0;0m\x1b[48;2;255;255;255m'
    lines = []
    for row in range(0, len(matrix), 2):
        upper = matrix[row]
        lower = matrix[row + 1] if row + 1 < len(matrix) else white
        lines.append(color + ''.join(blocks[bool(top), bool(bottom)] for top, bottom in zip(upper, lower)) + '\x1b[0m')
    return '\n'.join(lines)


def display_pairing(config, stream, *, columns, ansi):
    code = pairing_code(config)
    rendered = terminal_qr(pairing_link(config), columns) if ansi else None
    print('LEDGER REMOTE - PRIVATE DEVICE PAIRING\n', file=stream)
    print('Open ' + config['url'] + ' on your phone or browser.\n', file=stream)
    if rendered:
        print('Scan this QR with your phone camera to pair:\n', file=stream)
        print(rendered, file=stream)
    else:
        print('QR unavailable here. Use the connection code below.', file=stream)
    print('\nOr paste this connection code into Pair device:\n', file=stream)
    print(code, file=stream)
    print('\nThis QR and code grant control of this desktop. Keep them private.', file=stream)


@contextmanager
def console_ansi(stream):
    """Use explicit black/white colors only when the console supports them."""
    restore = None
    supported = False
    try:
        '\u2580\u2584\u2588'.encode(stream.encoding or 'utf-8')
        if os.name == 'nt':
            import ctypes
            from ctypes import wintypes
            import msvcrt
            kernel = ctypes.windll.kernel32
            kernel.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            kernel.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            handle = msvcrt.get_osfhandle(stream.fileno())
            mode = wintypes.DWORD()
            if kernel.GetConsoleMode(handle, ctypes.byref(mode)):
                supported = bool(kernel.SetConsoleMode(handle, mode.value | 0x0004))
                if supported:
                    restore = lambda: kernel.SetConsoleMode(handle, mode.value)
        else:
            supported = os.environ.get('TERM', '') not in {'', 'dumb'}
    except (AttributeError, OSError, ValueError, UnicodeError):
        supported = False
    try:
        yield supported
    finally:
        if restore:
            restore()


def main():
    if not sys.stdout.isatty():
        raise SystemExit('Open Ledger pairing in an interactive terminal; private codes are not written to redirected output.')
    config = read_config(Path.home() / '.ledger/remote/config.dpapi')
    with console_ansi(sys.stdout) as ansi:
        display_pairing(config, sys.stdout, columns=shutil.get_terminal_size((80, 24)).columns, ansi=ansi)
    try:
        input('After pairing, press Enter to close this window.')
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == '__main__':
    main()
