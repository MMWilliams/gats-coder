"""A chat session's running notes: one markdown file per session id.

Every request, step, error and reply is appended as it happens, so clearing
the model's context (by /clear, or automatically when it fills) loses nothing:
the next turn starts from the tail of this file. It sits beside the session's
journal, which stays the audit record; this file is for reading.
"""
from datetime import datetime
from pathlib import Path

from . import ui

CARRY_CHARS = 6000


class SessionNotes:
    def __init__(self, journal_path):
        self.path = Path(journal_path).with_suffix('.md')
        self.session_id = self.path.stem
        if not self.path.exists():
            self.path.write_text(f'# Ledger session {self.session_id}\n\n'
                                 f'Started {datetime.now().isoformat(timespec="seconds")}.\n\n',
                                 encoding='utf-8')

    def add(self, kind, text):
        lines = [ui.plain(line).rstrip() for line in str(text).splitlines() if line.strip()] or ['(empty)']
        stamp = datetime.now().strftime('%H:%M:%S')
        entry = f'- {stamp} **{kind}** {lines[0]}\n' + ''.join(f'  {line}\n' for line in lines[1:])
        with self.path.open('a', encoding='utf-8') as fh:
            fh.write(entry)

    def tail(self, chars=CARRY_CHARS):
        text = self.path.read_text(encoding='utf-8')
        if len(text) <= chars:
            return text
        cut = text[-chars:]
        return '...(earlier notes in ' + str(self.path) + ')\n' + cut[cut.find('\n') + 1:]

    def carryover(self):
        """What a cleared context gets told so it knows what we are working on."""
        return (f'Context was cleared. Ledger session {self.session_id} notes so far '
                f'(newest last; full file {self.path}):\n{self.tail()}')
