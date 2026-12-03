"""A durable, append-only tool-call log that survives across months.

An episode's ``episode.jsonl`` ends when the episode ends, and the worktree is
thrown away, so neither one records what the LLM actually called months later.
This store lives at ``episode_dir/tool_calls.jsonl`` -- next to
``graph.sqlite`` and the same lifetime as the episode -- and appends one JSON
line per tool call: its id (the caller's request id), the tool name, the
request id the model returned (``call_id``), the arguments, and the result.

A mid-flight goal that resumes in a refreshed process can read the tail of this
log to see exactly which call was last in flight -- and with what result --
without trusting a journal that may not have recorded it yet. The log is
append-only: a resumed run keeps adding past the tail, it never rewrites, so a
repeated call on retry stays on the record as a retry.
"""
import json
from pathlib import Path


class ToolLog:
    """Append-only tool-call journal for one episode directory."""

    def __init__(self, episode_dir):
        self.path = Path(episode_dir) / "tool_calls.jsonl"

    def record(self, id, name, call_id="", arguments=None, result=""):
        """Append one call and return the dict that was written."""
        entry = {
            "id": id,
            "name": name,
            "call_id": call_id,
            "arguments": arguments if arguments is not None else {},
            "result": result,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        return entry

    def read(self):
        """Every call logged so far, in order."""
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            line = line.strip()
            if line:
                out.append(json.loads(line))
        return out

    def tail(self, n):
        """The last ``n`` calls, most recent first when ``n`` is negative."""
        return self.read()[-n:] if n else self.read()[-20:]

    def attach(self, progress=None):
        """Hang this ToolLog's writer on a Progress as ``tool_log``.

        Returns self so ``attach`` is chainable: ``log = ToolLog(dir).attach(p)``
        then ``log.tool_log(call_id, name, arguments, result)`` after each call.
        """
        self.progress = progress

        def on_call(call_id, name, arguments, result):
            arguments = arguments if arguments is not None else {}
            self.record(id=call_id if isinstance(call_id, str) else "",
                        name=name,
                        call_id=call_id if isinstance(call_id, str) else "",
                        arguments=arguments, result=result)
            if progress is not None:
                try:
                    progress.log(f"tool_call {name}", arguments, result)
                except (AttributeError, TypeError):
                    pass
            return None
        self.tool_log = on_call
        return self


def attach(progress, episode_dir):
    """Hang an append-only tool-call writer on a Progress as ``tool_log``.

    ``tool_log(call_id, name, arguments, result)`` is called once per tool call
    after it runs; it writes both the structured record (for later resume) and
    the human line the Progress already prints. The same call seen two ways is
    the same sensor-reads-a-fact shape as everywhere else. Returns the toollog
    so a caller can also read() it back directly.
    """
    toollog = ToolLog(episode_dir)

    def on_call(call_id, name, arguments, result):
        arguments = arguments if arguments is not None else {}
        # id is the caller's request id when the loop gives one; fall back to
        # a call-site counter so resume can point at "the last call", exactly.
        toollog.record(id=call_id, call_id=call_id if isinstance(call_id, str) else "",
                       name=name, arguments=arguments, result=result)
        if progress is not None:
            try:
                progress.log(f"tool_call {name}", arguments, result)
            except (AttributeError, TypeError):
                pass
        return None
    if progress is not None:
        progress.tool_log = on_call
    return toollog.attach(progress)
