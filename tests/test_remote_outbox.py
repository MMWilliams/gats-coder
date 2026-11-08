"""Locally prepared work: outbox drafts, approval-gated email, scheduled jobs, browser profile."""
from datetime import datetime
import imaplib
import json
from pathlib import Path
import smtplib
import sys

import pytest

from ledger import credentials, mailbox
from ledger.browser import HostPaused
from ledger.remote_agent import Worker
from ledger.remote_protocol import unseal
from tests.test_remote_agent import FakeRelay, worker

SENTINEL = 'SENTINEL-app-pass-7f3a'


def drop(w, name, item):
    folder = Path(w.home) / 'outbox'
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(json.dumps(item), encoding='utf-8')


def events(w):
    return [unseal(w.key, packet['event_id'], packet['payload']) for packet in w.store.pending()]


def email_item(tmp_path, **extra):
    return {'kind': 'email', 'title': 'Reply to Emma', 'from': 'me@example.com', 'to': 'emma@example.com',
            'subject': 'Re: 46 Allen', 'body': 'Sunday at 2 works.', 'in_reply_to': '<abc@mail>',
            'receipt_log': str(tmp_path / 'sent.jsonl'), **extra}


def test_outbox_items_become_tasks_once_even_after_restart(tmp_path):
    from PIL import Image
    Image.new('RGB', (40, 30), 'teal').save(tmp_path / 'sheet.png')
    w = worker(tmp_path)
    drop(w, 'notice.json', {'kind': 'notice', 'title': 'Sweep', 'body': '2 new units', 'image': str(tmp_path / 'sheet.png')})
    drop(w, 'email.json', email_item(tmp_path))
    drop(w, 'sms.json', {'kind': 'browser', 'title': 'Text Emma', 'task': 'Send this exact TextFree message once.'})
    drop(w, 'broken.json', {'kind': 'shell', 'title': 'rm'})
    w.ingest_outbox()
    states = {command['mode']: state for _, command, state in w.store.tasks()}
    assert states == {'notice': 'completed', 'email': 'paused', 'browser': 'paused'}
    sent = events(w)
    assert [e['type'] for e in sent].count('screenshot') == 1
    assert {e.get('reason') for e in sent if e['type'] == 'task' and e['state'] == 'paused'} == {'proposed'}
    assert (tmp_path / 'outbox' / 'rejected' / 'broken.json').exists()
    for name in ('notice.json', 'email.json', 'sms.json'):
        (tmp_path / 'outbox' / 'done' / name).replace(tmp_path / 'outbox' / name)
    w.ingest_outbox()
    w.store.close()
    again = Worker(w.config); again.relay = FakeRelay()
    drop(again, 'email.json', email_item(tmp_path))
    again.ingest_outbox()
    assert len(again.store.tasks()) == 3
    again.store.close()


def test_agent_tasks_register_before_their_events_and_long_drafts_are_refused(tmp_path):
    w = worker(tmp_path)
    drop(w, 'notice.json', {'kind': 'notice', 'title': 'Sweep', 'body': 'none'})
    drop(w, 'long.json', email_item(tmp_path, body='x' * 3501))
    w.relay.call = lambda path, data=None: w.relay.acks.append((path, data)) or ({} if path != '/api/agent/next' else None)
    w.tick()
    (identity, _, _), = w.store.tasks()
    paths = [path for path, data in w.relay.acks if data and data.get('id') == identity]
    assert paths[0] == '/api/agent/tasks' and paths.count('/api/agent/tasks') == 1 and '/api/events' in paths
    assert (tmp_path / 'outbox' / 'rejected' / 'long.json').exists()
    w.store.close()


def test_email_sends_only_after_approval_with_exact_fields(tmp_path, monkeypatch):
    w = worker(tmp_path); sends = []
    monkeypatch.setattr(mailbox, 'send', lambda *a, **k: sends.append((a, k)) or '<sent@gmail.com>')
    drop(w, 'email.json', email_item(tmp_path)); w.ingest_outbox()
    (identity, command, _), = w.store.tasks()
    assert not sends
    w.approve = lambda *a: (_ for _ in ()).throw(HostPaused(reason='approval_denied'))
    w.commands[identity] = command; w.execute(identity, command, True)
    assert not sends and w.store.get(identity)[1] == 'paused'
    approvals = []
    w.approve = lambda identity, action, arguments: approvals.append((action, arguments))
    command = w.store.get(identity)[0]; w.execute(identity, command, True)
    assert approvals == [('send_email', {'to': 'emma@example.com', 'subject': 'Re: 46 Allen', 'body': 'Sunday at 2 works.'})]
    assert sends == [(('me@example.com', 'emma@example.com', 'Re: 46 Allen', 'Sunday at 2 works.'),
                      {'in_reply_to': '<abc@mail>', 'references': None})]
    assert w.store.get(identity)[1] == 'completed'
    receipt, = [json.loads(line) for line in (tmp_path / 'sent.jsonl').read_text().splitlines()]
    assert receipt['message_id'] == '<sent@gmail.com>' and receipt['to'] == 'emma@example.com'
    w.store.close()


def test_failed_send_is_uncertain_and_never_resent_by_restart(tmp_path, monkeypatch):
    w = worker(tmp_path); calls = []
    def broken(*a, **k):
        calls.append(1); raise mailbox.MailError('SMTP OSError: connection reset')
    monkeypatch.setattr(mailbox, 'send', broken)
    drop(w, 'email.json', email_item(tmp_path)); w.ingest_outbox()
    (identity, command, _), = w.store.tasks()
    w.approve = lambda *a: None; w.commands[identity] = command
    w.execute(identity, command, True)
    command, state = w.store.get(identity)
    assert state == 'paused' and command['_pending_input']['action'] == 'send_email' and calls == [1]
    w.store.close()
    again = Worker(w.config); again.relay = FakeRelay()
    drop(again, 'email.json', email_item(tmp_path)); again.ingest_outbox(); again.local_work()
    assert calls == [1]
    assert any(e.get('requires_review') for e in events(again) if e['type'] == 'task')
    again.store.close()


def test_app_password_never_leaks_from_mail_failures(tmp_path, monkeypatch):
    monkeypatch.setattr(credentials, 'get', lambda provider: credentials._remember(SENTINEL))
    class SMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def login(self, user, password): raise smtplib.SMTPAuthenticationError(535, f'rejected {password}'.encode())
    class IMAP(SMTP):
        def login(self, user, password): raise imaplib.IMAP4.error(f'LOGIN failed for {password}')
    monkeypatch.setattr(smtplib, 'SMTP_SSL', SMTP); monkeypatch.setattr(imaplib, 'IMAP4_SSL', IMAP)
    for call in (lambda: mailbox.send('me@example.com', 'x@example.com', 's', 'b'),
                 lambda: mailbox.search('me@example.com', 'from:streeteasy.com')):
        with pytest.raises(mailbox.MailError) as raised:
            call()
        assert SENTINEL not in str(raised.value) and raised.value.__cause__ is None
    w = worker(tmp_path)
    monkeypatch.setattr(mailbox, 'send', lambda *a, **k: (_ for _ in ()).throw(
        mailbox.MailError(credentials.scrub(f'SMTP error {SENTINEL}'))))
    drop(w, 'email.json', email_item(tmp_path)); w.ingest_outbox()
    (identity, command, _), = w.store.tasks()
    w.approve = lambda *a: None; w.commands[identity] = command; w.execute(identity, command, True)
    w.store.close()
    for path in tmp_path.rglob('*'):
        if path.is_file():
            assert SENTINEL.encode() not in path.read_bytes(), path


def test_jobs_run_once_per_latest_due_slot_with_catch_up(tmp_path):
    w = worker(tmp_path); runs = []
    (tmp_path / 'jobs.json').write_text(json.dumps([{'name': 'sweep', 'cwd': str(tmp_path), 'argv': ['x'], 'at': ['18:00', '08:00']}]))
    def record(job, key):
        runs.append(key); w.jobs_running.discard(job['name'])
    w.run_job = record
    for stamp in ('2026-11-08 07:59', '2026-11-08 08:00', '2026-11-08 08:30'):
        w.run_due_jobs(datetime.fromisoformat(stamp))
    w.store.close()
    w = Worker(w.config); w.relay = FakeRelay(); w.run_job = record
    for stamp in ('2026-11-08 09:00', '2026-11-08 18:05', '2026-11-08 23:00', '2026-11-09 19:00', '2026-11-09 19:30'):
        w.run_due_jobs(datetime.fromisoformat(stamp))
    assert runs == ['2026-11-08 08:00', '2026-11-08 18:00', '2026-11-09 18:00']
    w.store.close()


def test_failed_job_becomes_one_notice(tmp_path):
    w = worker(tmp_path)
    job = {'name': 'sweep', 'cwd': str(tmp_path), 'argv': [sys.executable, '-c', 'import sys; print("boom"); sys.exit(3)']}
    w.jobs_running.add('sweep'); w.run_job(job, '2026-11-08 08:00')
    assert 'sweep' not in w.jobs_running
    w.ingest_outbox()
    (_, command, state), = w.store.tasks()
    assert state == 'completed' and 'exit 3' in command['body'] and 'boom' in command['body']
    w.store.close()


def capture_browser(monkeypatch, tmp_path, **options):
    import ledger.browser as browser
    seen = {}
    class Server:
        tools = []
        def __init__(self, name, command, **kw):
            seen['command'] = command
            seen['config'] = json.loads(Path(command[command.index('--config') + 1]).read_text())
        def _rpc(self, *a, **k): pass
        def close(self): pass
    monkeypatch.setattr(browser, 'MCPServer', Server)
    monkeypatch.setattr(browser, 'runtime_ready', lambda *a: True)
    browser.Browser(tmp_path / 'out', **options).close()
    return seen


def test_browser_default_stays_isolated_and_profile_is_opt_in(tmp_path, monkeypatch):
    default = capture_browser(monkeypatch, tmp_path)
    assert default['command'][2:] == ['--config', default['command'][3], '--isolated', '--no-webmcp',
                                      '--sandbox', '--caps', 'vision,pdf', '--ignore-roots']
    assert default['config']['browser']['isolated'] is True and 'userDataDir' not in default['config']['browser']
    kept = capture_browser(monkeypatch, tmp_path, profile=tmp_path / 'profile')
    assert '--isolated' not in kept['command']
    assert kept['config']['browser']['isolated'] is False
    assert kept['config']['browser']['userDataDir'] == str((tmp_path / 'profile').resolve())


def test_browser_task_is_labelled_by_its_title_and_runs_its_full_text(tmp_path):
    w = worker(tmp_path)
    drop(w, 'sms.json', {'kind': 'browser', 'title': 'Text Emma', 'task': 'Send this exact TextFree message once.'})
    w.ingest_outbox()
    identity, command, _ = w.store.tasks()[0]
    assert command['text'] == 'Send this exact TextFree message once.'
    w.state(identity, 'running', command['text'])
    assert {e['text'] for e in events(w) if e['type'] == 'task'} == {'Text Emma'}
    w.store.close()


def test_new_browser_task_releases_the_paused_tasks_profile(tmp_path, monkeypatch):
    closed = []
    class Chat:
        context_status, _agent = {}, None
        def __init__(self, *args, **kwargs): pass
        def ask(self, text): return 'done'
        def close(self): closed.append(self)
    monkeypatch.setattr('ledger.browser_chat.BrowserChat', Chat)
    w = worker(tmp_path)
    w.run_browser('A', {'text': 'first'}, False)
    first = w.sessions['A']
    w.run_browser('A', {'text': 'first again'}, False)
    assert closed == [] and w.sessions['A'] is first
    w.run_browser('B', {'text': 'second'}, False)
    assert closed == [first] and list(w.sessions) == ['B']
    w.store.close()
