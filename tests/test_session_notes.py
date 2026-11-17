"""Each chat session keeps <id>.md: requests, steps, errors and replies, so a
cleared context (by /clear or automatically) still knows what we are doing."""
from contextlib import contextmanager
from types import SimpleNamespace

from ledger import chat
from ledger.journal import Journal
from ledger.llm import FakeBackend
from ledger.sessionnotes import SessionNotes


class Browser:
    """Routes everything to the browser; the first answer reports a full context."""
    def __init__(self, full_times=0):
        self.full_times, self.asked, self.fresh = full_times, [], []
        self.active = False
    def route(self, text): return 'browser', text
    def redact(self, text): return text
    def clear(self): pass
    def close(self): pass
    def ask(self, text, progress=None):
        self.asked.append(text)
        progress.log('● browser_navigate(url=https://x.test)', '  ⎿ Loaded')
        return 'Context limit reached.' if self.full_times else 'done'
    def continue_fresh(self, text, progress=None, user_text=None):
        self.fresh.append(text)
        self.full_times -= 1
        return 'Context limit reached.' if self.full_times else 'done'
    def context_full(self): return self.full_times > 0


@contextmanager
def busy(label):
    yield SimpleNamespace(log=lambda *lines: None, __call__=lambda text: None)


def session(tmp_path, lines, browser):
    journal = Journal(str(tmp_path / 'abc.jsonl'))
    conv = chat.Conversation(backend=FakeBackend(lambda prompt: 'chat reply'), journal=journal)
    out, feed = [], iter(lines)
    def read(prompt):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError
    chat.repl(conv, tmp_path, input_fn=read, output_fn=out.append, browser=browser,
              busy=busy, greet=False)
    return conv, out, (tmp_path / 'abc.md').read_text(encoding='utf-8')


def test_notes_record_requests_steps_and_replies(tmp_path):
    conv, out, notes = session(tmp_path, ['download the videos'], Browser())
    assert 'session abc' in out[0] and str(tmp_path / 'abc.md') in out[0]
    assert '**you** download the videos' in notes
    assert '**step** ● browser_navigate(url=https://x.test)' in notes
    assert '**ledger** done' in notes


def test_clear_keeps_notes_and_next_request_starts_from_them(tmp_path):
    browser = Browser()
    conv, out, notes = session(tmp_path, ['first task', '/clear', 'keep going'], browser)
    assert any('context cleared' in line and 'abc.md' in line for line in out)
    assert browser.asked == ['first task']
    assert browser.fresh[0].startswith('keep going') and 'first task' in browser.fresh[0]
    assert '**clear**' in notes and not conv.carry_pending


def test_full_context_auto_continues_from_notes_with_a_limit(tmp_path):
    browser = Browser(full_times=2)
    conv, out, notes = session(tmp_path, ['long task'], browser)
    assert len(browser.fresh) == 2 and all(f.startswith('Continue this unfinished task: long task')
                                           for f in browser.fresh)
    assert out[-2] == 'done'
    stuck = Browser(full_times=10)
    (tmp_path / 'x').mkdir()
    session(tmp_path / 'x', ['endless'], stuck)
    assert len(stuck.fresh) == chat.AUTO_CONTINUES


def test_errors_are_recorded_and_flagged(tmp_path):
    notes = SessionNotes(tmp_path / 's.jsonl')
    _, out = chat._noted(busy, (shown := []).append, notes)
    out('Browser error: boom')
    assert '**error** Browser error: boom' in notes.path.read_text(encoding='utf-8')
    assert 'Browser error: boom' in shown[0]
