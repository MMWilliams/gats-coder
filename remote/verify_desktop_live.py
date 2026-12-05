"""Opt-in live desktop/model acceptance, confined to a newly owned harmless GUI.

Run only while no other remote task is active. No screenshots, pairing material,
model text, or input contents are printed or saved by this verifier.
"""
from pathlib import Path
import argparse
import base64
import ctypes
from ctypes import wintypes
import io
import json
import queue
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ledger.remote_agent import Relay
from ledger.remote_desktop import WindowsDesktop
from ledger.remote_protocol import decode, read_config, seal, unseal


class AcceptanceFailure(RuntimeError):
    """Only fixed, nonsensitive reason codes may be used here."""


class OwnedFixture:
    def __init__(self):
        self.process = subprocess.Popen(
            [sys.executable, '-B', str(ROOT / 'tools/remote_desktop_fixture.py')],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding='utf-8')
        self.replies = queue.Queue()
        def read():
            for line in self.process.stdout:
                self.replies.put(json.loads(line))
        self.reader = threading.Thread(target=read, daemon=True)
        self.reader.start()

    def receive(self):
        try:
            return self.replies.get(timeout=10)
        except queue.Empty:
            raise AcceptanceFailure('owned_fixture_unresponsive') from None

    def call(self, action):
        self.process.stdin.write(json.dumps({'action': action}) + '\n')
        self.process.stdin.flush()
        return self.receive()

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.write('{"action":"close"}\n')
            self.process.stdin.flush()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()  # This exact child belongs to this verifier.
                self.process.wait(timeout=10)
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            stream.close()
        self.reader.join(timeout=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=int, default=240)
    args = parser.parse_args()
    if not 30 <= args.timeout <= 600:
        parser.error('--timeout must be between 30 and 600 seconds')
    config = read_config(Path.home() / '.ledger/remote/config.dpapi')
    database = Path(config['data_dir']) / 'jobs.sqlite3'
    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as db:
        if db.execute("SELECT count(*) FROM jobs WHERE state IN ('running','awaiting_approval','cancelling')").fetchone()[0]:
            raise AcceptanceFailure('another_remote_task_is_active')
    relay = Relay(config['url'], config['control_token'])
    key = decode(config['key'])
    if not relay.call('/api/status')['agent_online']:
        raise AcceptanceFailure('worker_offline')
    def send(command):
        identity = str(uuid.uuid4())
        relay.call('/api/commands', {'id': identity, 'payload': seal(key, identity, command)})
        return identity

    desktop = WindowsDesktop()
    desktop.user.SetProcessDPIAware()
    fixture = OwnedFixture()
    task_id = None
    state = None
    cursor = 0
    screenshot = None
    requires_review = False
    approved = set()
    counters = {'desktop_click': 0, 'desktop_type': 0, 'desktop_key': 0}
    terminal = {'completed', 'paused', 'failed', 'cancelled'}
    marker = 'Ledger desktop check ' + secrets.token_hex(6)
    result = False
    try:
        initial = fixture.receive()
        for focus_attempt in range(3):
            initial = fixture.call('focus')  # This helper focuses only its own HWND.
            hwnd = initial['hwnd']
            pid = wintypes.DWORD()
            desktop.user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not desktop.unlocked() or desktop.user.GetForegroundWindow() != hwnd or pid.value != fixture.process.pid:
                continue
            original_binding = desktop.binding()
            focused = desktop.control(original_binding[1])
            ex, ey, ew, eh = initial['entry']
            if (focused[1] == (ex, ey, ex + ew, ey + eh) and focused[2] == 'Edit'
                    and focused[5] == fixture.process.pid):
                break
        else:
            raise AcceptanceFailure('owned_fixture_foreground_or_input_focus_unavailable_after_3_attempts')
        if initial['text'] or initial['other_text'] or initial['returns']:
            raise AcceptanceFailure('owned_fixture_not_empty')
        screen = (desktop.user.GetSystemMetrics(0), desktop.user.GetSystemMetrics(1))

        def may_approve(action, params):
            current = fixture.call('state')
            if (fixture.process.poll() is not None or not desktop.unlocked()
                    or desktop.user.GetForegroundWindow() != hwnd or current['hwnd'] != hwnd
                    or (desktop.user.GetSystemMetrics(0), desktop.user.GetSystemMetrics(1)) != screen
                    or desktop.binding()[3:] != original_binding[3:]
                    or current['entry'] != initial['entry'] or current['button'] != initial['button']
                    or current['other_text'] or not screenshot
                    or params.get('observation_id') != screenshot['observation_id']):
                return False
            focus = desktop.control(desktop.binding()[1])
            ex, ey, ew, eh = current['entry']
            entry_focused = (focus[1] == (ex, ey, ex + ew, ey + eh)
                             and focus[2] == 'Edit' and focus[5] == fixture.process.pid)
            if action == 'desktop_type':
                return (entry_focused and counters[action] == 0 and not current['text']
                        and current['returns'] == 0 and params.get('text') == marker)
            if action == 'desktop_key':
                return (entry_focused and counters[action] == 0 and current['text'] == marker
                        and current['returns'] == 0 and params.get('key') == 'ENTER')
            if action == 'desktop_click' and counters[action] < 2 and current['returns'] == 0:
                x, y = params.get('x'), params.get('y')
                if type(x) is not int or type(y) is not int:
                    return False
                width, height = screenshot['width'], screenshot['height']
                if not (0 <= x < width and 0 <= y < height):
                    return False
                native = (round(x * screen[0] / width), round(y * screen[1] / height))
                target = desktop.user.WindowFromPoint(wintypes.POINT(*native))
                if desktop.control(target)[5] != fixture.process.pid or desktop.user.GetAncestor(target, 2) != hwnd:
                    return False
                return any(left + 6 <= native[0] < left + width - 6 and top + 6 <= native[1] < top + height - 6
                           for left, top, width, height in (current['entry'], current['button']))
            return False

        task_id = send({'type': 'task', 'mode': 'desktop', 'text':
            'The harmless Ledger controlled input acceptance fixture is in front. '
            'Its upper text input is already focused. Type exactly ' + json.dumps(marker) +
            ' into that upper field, then press ENTER exactly once. Leave the lower field empty. '
            'Do not interact with any other window. After the input, observe the result and report it; do not repeat it.'})
        print(json.dumps({'task_id': task_id, 'kind': 'desktop-local-model'}), flush=True)
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            response = relay.call('/api/events?after=' + str(cursor))
            cursor = response['cursor']
            for event in response['events']:
                if event['id'] != task_id:
                    continue
                value = unseal(key, event['event_id'], event['payload'])
                if value.get('type') == 'screenshot':
                    from PIL import Image
                    with Image.open(io.BytesIO(base64.b64decode(value['data'].split(',', 1)[1]))) as image:
                        dimensions = image.size
                        image.verify()
                    if value.get('title') != 'Ledger controlled input acceptance fixture' or dimensions != (value['width'], value['height']):
                        raise AcceptanceFailure('unexpected_desktop_observation')
                    screenshot = {name: value[name] for name in ('observation_id', 'width', 'height')}
                elif value.get('type') == 'approval' and value['approval_id'] not in approved:
                    approved.add(value['approval_id'])
                    action, params = value.get('action'), value.get('arguments', {})
                    allowed = may_approve(action, params)
                    if allowed:
                        counters[action] += 1
                    send({'type': 'approval', 'approval_id': value['approval_id'], 'allow': allowed})
                    print(json.dumps({'approval': action if action in counters else 'unsupported', 'allowed': allowed}), flush=True)
                elif value.get('type') == 'task':
                    state = value['state']
                    requires_review = bool(value.get('requires_review'))
                    print(json.dumps({'task_state': state}), flush=True)
            if state in terminal:
                actual = fixture.call('state')
                result = (state in {'completed', 'paused'} and not requires_review and actual['text'] == marker
                          and actual['other_text'] == '' and actual['returns'] == 1
                          and counters['desktop_type'] == 1 and counters['desktop_key'] == 1)
                print(json.dumps({'verified': result, 'kind': 'desktop-local-model', 'task_state': state,
                                  'exact_fixture_text': actual['text'] == marker, 'enter_events': actual['returns'],
                                  'other_field_empty': actual['other_text'] == '', 'requires_review': requires_review,
                                  'approvals': counters}), flush=True)
                return 0 if result else 1
            time.sleep(1)
        raise AcceptanceFailure('desktop_model_timeout')
    finally:
        # Cancellation prevents future approval/input; keep the harmless target
        # alive until the worker acknowledges terminal state if a call is in flight.
        cancel_successful_pause = result and state == 'paused'
        cleanup_states = {'cancelled'} if cancel_successful_pause else terminal
        if task_id and (state not in terminal or cancel_successful_pause):
            send({'type': 'cancel', 'task_id': task_id})
            state = 'cancelling'
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline and state not in cleanup_states:
                response = relay.call('/api/events?after=' + str(cursor))
                cursor = response['cursor']
                for event in response['events']:
                    if event['id'] == task_id:
                        value = unseal(key, event['event_id'], event['payload'])
                        if value.get('type') == 'task':
                            state = value['state']
                if state not in cleanup_states:
                    time.sleep(1)
        if not task_id or state in cleanup_states:
            fixture.close()
            if cancel_successful_pause:
                print(json.dumps({'verified_fixture_task_cancelled': True, 'fixture_closed': True}), flush=True)
        else:
            print(json.dumps({'fixture_left_open': True, 'reason': 'worker_cancellation_not_yet_acknowledged'}), flush=True)
            raise AcceptanceFailure('worker_cancellation_not_yet_acknowledged')


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except AcceptanceFailure as error:
        print(json.dumps({'verified': False, 'reason': str(error)}), flush=True)
        raise SystemExit(1)
    except Exception as error:
        print(json.dumps({'verified': False, 'reason': type(error).__name__}), flush=True)
        raise SystemExit(1)
