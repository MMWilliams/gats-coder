"""Actual input goes exclusively to a new, test-owned Tk window."""
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

import pytest

from ledger.remote_desktop import StaleDesktopObservation, WindowsDesktop

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='Windows native acceptance fixture')


@pytest.fixture
def owned_gui():
    process = subprocess.Popen([sys.executable, '-B', str(Path(__file__).parents[1] / 'tools/remote_desktop_fixture.py')],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, encoding='utf-8')
    replies = queue.Queue()
    def read():
        for line in process.stdout:
            replies.put(json.loads(line))
    thread = threading.Thread(target=read, daemon=True); thread.start()
    def receive():
        try: return replies.get(timeout=10)
        except queue.Empty: raise RuntimeError('Owned fixture did not respond; no input attempted')
    initial = receive()
    def call(action):
        process.stdin.write(json.dumps({'action': action})+'\n'); process.stdin.flush()
        return receive()
    desktop = WindowsDesktop()
    try:
        ready = call('focus')
        if not desktop.unlocked() or desktop.user.GetForegroundWindow() != ready['hwnd']:
            raise RuntimeError('Desktop unavailable or owned fixture cannot gain foreground; no input attempted')
        yield desktop, call, initial['hwnd']
    finally:
        if process.poll() is None:
            process.stdin.write('{"action":"close"}\n'); process.stdin.flush()
            process.wait(timeout=10)
        process.stdin.close(); process.stdout.close(); process.stderr.close(); thread.join(timeout=1)


def point(desktop, rect):
    x, y, width, height = rect
    native_x, native_y = x+width//2, y+height//2
    return dict(x=round(native_x*desktop.observation['size'][0]/desktop.observation['original'][0]),
                y=round(native_y*desktop.observation['size'][1]/desktop.observation['original'][1]))


def test_real_owned_click_ignores_unrelated_animation(owned_gui):
    desktop, fixture, hwnd = owned_gui
    initial = fixture('state')
    observation = desktop.observe()
    assert observation['data'].startswith('data:image/jpeg;base64,')
    assert desktop.observation['hwnd'] == hwnd
    time.sleep(.35)  # fixture animation changes; target does not
    args = dict(observation_id=observation['observation_id'], **point(desktop, initial['button']))
    receipt = desktop.act('desktop_click', args)
    assert receipt['input_sent'] and receipt['verified_outcome'] is False
    assert fixture('state')['clicks'] == initial['clicks']+1


def test_real_owned_type_key_and_caret_blink(owned_gui):
    desktop, fixture, hwnd = owned_gui
    fixture('focus')
    observation = desktop.observe()
    time.sleep(.65)  # caret and unrelated animation may blink
    desktop.act('desktop_type', {'observation_id': observation['observation_id'], 'text': 'Ledger fixture 42'})
    assert fixture('state')['text'] == 'Ledger fixture 42'
    observation = desktop.observe()
    desktop.act('desktop_key', {'observation_id': observation['observation_id'], 'key': 'ENTER'})
    assert fixture('state')['returns'] == 1


def test_real_changed_target_rejected_before_click(owned_gui):
    desktop, fixture, _ = owned_gui
    initial = fixture('state'); observation = desktop.observe()
    args = dict(observation_id=observation['observation_id'], **point(desktop, initial['button']))
    fixture('change_button')
    with pytest.raises(StaleDesktopObservation): desktop.act('desktop_click', args)
    assert fixture('state')['clicks'] == initial['clicks']


def test_real_changed_focus_rejected_before_typing(owned_gui):
    desktop, fixture, _ = owned_gui
    observation = desktop.observe(); fixture('other_focus')
    with pytest.raises(RuntimeError) as rejected:
        desktop.act('desktop_type', {'observation_id': observation['observation_id'], 'text': 'MUST NOT TYPE'})
    assert not isinstance(rejected.value, StaleDesktopObservation)
    state = fixture('state')
    assert state['text'] == state['other_text'] == ''


def test_real_geometry_and_expiry_rejected(owned_gui):
    desktop, fixture, _ = owned_gui
    observation = desktop.observe(); fixture('move')
    with pytest.raises(RuntimeError) as rejected:
        desktop.act('desktop_key', {'observation_id': observation['observation_id'], 'key': 'ENTER'})
    assert not isinstance(rejected.value, StaleDesktopObservation)
    observation = desktop.observe(); desktop.observation['time'] -= 121
    with pytest.raises(RuntimeError, match='expired'):
        desktop.act('desktop_key', {'observation_id': observation['observation_id'], 'key': 'ENTER'})
    assert fixture('state')['returns'] == 0


def test_real_typing_stops_after_focus_switch_without_touching_second_entry(owned_gui,monkeypatch):
    desktop,fixture,_=owned_gui
    observation=desktop.observe()
    original=desktop._send_unicode_unit
    def interrupt(code):
        original(code)
        fixture('other_focus')
    monkeypatch.setattr(desktop,'_send_unicode_unit',interrupt)
    with pytest.raises(RuntimeError,match='remaining text'):
        desktop.act('desktop_type',{'observation_id':observation['observation_id'],'text':'ABC'})
    state=fixture('state')
    assert state['text']=='A' and state['other_text']==''
    assert desktop.observation is None


def test_same_window_control_geometry_change_rejected(owned_gui):
    desktop,fixture,_=owned_gui
    initial=fixture('state');observation=desktop.observe()
    fixture('move_button')
    args=dict(observation_id=observation['observation_id'],**point(desktop,initial['button']))
    with pytest.raises(RuntimeError):desktop.act('desktop_click',args)
    assert fixture('state')['clicks']==initial['clicks']


def test_display_size_change_is_not_retryable_pixel_staleness(monkeypatch):
    from types import SimpleNamespace
    from PIL import Image, ImageGrab
    desktop = WindowsDesktop.__new__(WindowsDesktop)
    desktop.observation = {'id': 'known', 'time': time.monotonic(), 'hwnd': 1,
                           'binding': (1,), 'original': (10, 10), 'frame': Image.new('RGB', (10, 10))}
    desktop.user = SimpleNamespace(GetForegroundWindow=lambda: 1)
    desktop.unlocked = lambda: True
    desktop.binding = lambda: (1,)
    desktop.target = lambda *args: ((0, 0, 10, 10), None, (5, 5))
    monkeypatch.setattr(ImageGrab, 'grab', lambda **kwargs: Image.new('RGB', (11, 10)))
    with pytest.raises(RuntimeError, match='display dimensions changed') as rejected:
        desktop.validate('known', 'desktop_click', {'x': 5, 'y': 5})
    assert not isinstance(rejected.value, StaleDesktopObservation)
