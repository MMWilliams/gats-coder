"""One readable transcript line per step: what ran, with what, and what came back.

Pure formatting, so the look is testable without a terminal. tui.Progress.log
prints the lines above the working indicator, the way an interactive coding
agent shows each command and edit as it happens. Tool calls read as plain
English ("Open https://...", "Click Download"), not as raw JSON.
"""
import json
import re

from . import ui

WIDTH = 160


def _one_line(text, limit=WIDTH):
    flat = ' '.join(str(text).split())
    return flat if len(flat) <= limit else flat[:limit - 3] + '...'


def _bullet(ok):
    mark = '●' if ui.UNICODE else '*'
    return ui.ok(mark) if ok else ui.bad(mark)


def _result(text, ok=True):
    lead = '  ⎿ ' if ui.UNICODE else '  > '
    return lead + (_one_line(text) if ok else ui.bad(_one_line(text)))


def _summary_line(text):
    """The first line that says something: tool results open with markdown
    headings ("### Error", "### Result") that carry no information."""
    lines = [line.strip() for line in str(text).splitlines() if line.strip()]
    prefix = 'TOOL ERROR: ' if lines and lines[0].startswith('TOOL ERROR') else ''
    for line in lines:
        bare = line.removeprefix('TOOL ERROR:').strip()
        if bare and not bare.startswith(('#', '```')):
            return prefix + bare
    return lines[0] if lines else '(no output)'


def error_signature(text):
    """An error with its volatile parts (numbers, hex ids, quoted values)
    removed, so the same failure compares equal across retries."""
    return re.sub(r"0x[0-9a-fA-F]+|\d+|'[^']*'|\"[^\"]*\"", '#', _summary_line(text))[:200]


def _quoted(value, limit=60):
    return '"' + _one_line(value, limit) + '"'


def _what(args):
    """How a page element is named: its human label when the model gave one."""
    return _one_line(args.get('element') or args.get('target') or args.get('ref') or 'an element', 60)


def _fields(args):
    pairs = [f"{f.get('name', '?')} = {_quoted(f.get('value', ''), 50)}"
             for f in args.get('fields', []) if isinstance(f, dict)]
    return '; '.join(pairs) or 'the form'


def _notes(args):
    records = [r for r in args.get('records', []) if isinstance(r, dict)]
    shown = ', '.join(f"{r.get('key', '?')} ({str(r.get('status', '?')).replace('_', ' ')})"
                      for r in records[:4])
    return shown + (f' and {len(records) - 4} more' if len(records) > 4 else '')


def _wait(args):
    if args.get('text'):
        return f"Wait for {_quoted(args['text'])} to appear"
    if args.get('textGone'):
        return f"Wait for {_quoted(args['textGone'])} to disappear"
    return f"Wait {args.get('time', '?')} s"


# Plain-English actions by tool name. Anything else falls back to the tool's
# name in words plus its short arguments.
DESCRIBE = {
    'browser_navigate': lambda a: f"Open {a.get('url', '?')}",
    'browser_navigate_back': lambda a: 'Go back',
    'browser_snapshot': lambda a: 'Read the page',
    'browser_click': lambda a: f'Click {_what(a)}',
    'browser_hover': lambda a: f'Hover over {_what(a)}',
    'browser_type': lambda a: f"Type {_quoted(a.get('text', ''))} into {_what(a)}",
    'browser_fill_form': lambda a: f'Fill in {_fields(a)}',
    'browser_select_option': lambda a: f"Choose {', '.join(map(str, a.get('values', []))) or '?'} in {_what(a)}",
    'browser_press_key': lambda a: f"Press {a.get('key', '?')}",
    'browser_wait_for': _wait,
    'browser_evaluate': lambda a: 'Run a script in the page',
    'browser_tabs': lambda a: f"Tabs: {a.get('action', 'list')}",
    'browser_take_screenshot': lambda a: 'Take a screenshot',
    'browser_handle_dialog': lambda a: ('Accept' if a.get('accept') else 'Dismiss') + ' the page dialog',
    'user_file_read': lambda a: f"Read {a.get('path', '?')}",
    'work_store': lambda a: f'Save notes: {_notes(a)}',
    'work_checkpoint': lambda a: (f"Checkpoint: {_one_line(a.get('summary', ''), 70)} "
                                  f"Next: {_one_line(a.get('next_step', ''), 60)}"),
    'work_read': lambda a: 'Look up saved notes' + (f" for {a['key']}" if a.get('key') else ''),
    'work_checkpoints': lambda a: 'List checkpoints',
    'work_source': lambda a: 'Re-read a saved page',
    'data_extract': lambda a: f"Extract rows into dataset {a.get('dataset', '?')}",
    'image_save': lambda a: 'Save an image',
    'task_finish': lambda a: f"Finish: {a.get('status', '?')}",
}


def describe(name, arguments):
    args = arguments if isinstance(arguments, dict) else {}
    if name in DESCRIBE:
        try:
            return _one_line(DESCRIBE[name](args), 140)
        except (TypeError, AttributeError, ValueError):
            pass
    words = str(name).replace('browser_', '').replace('_', ' ').capitalize()
    brief = ', '.join(f'{k} {_one_line(v, 40)}' for k, v in args.items() if isinstance(v, (str, int, float)))
    return _one_line(words + (f' ({brief})' if brief else ''), 140)


def outcome(text):
    """What came back, in words: why a call failed, the page reached, files
    downloaded, or the first informative line."""
    text = str(text)
    if text.startswith('TOOL ERROR'):
        reason = _summary_line(text).removeprefix('TOOL ERROR:').strip()
        kind, _, rest = reason.partition(': ')
        if rest and kind.endswith(('Error', 'Exception')):
            reason = rest
        try:
            reason = json.loads(reason).get('message', reason)
        except (ValueError, AttributeError):
            pass
        return 'Failed: ' + reason
    _, marker, tail = text.partition('### Downloads saved by Ledger')
    saved = [line[2:] for line in tail.splitlines() if line.startswith('- ')] if marker else []
    if saved:
        return 'Downloaded ' + ', '.join(saved)
    title = next((line.split(':', 1)[1].strip() for line in text.splitlines()
                  if line.strip().startswith('- Page Title:')), '')
    if title:
        return 'Page: ' + title
    if text.lstrip().startswith('{'):
        try:
            value = json.loads(text.split('\n### ', 1)[0])
            if value.get('kind') == 'ledger_work_checkpoint':
                return 'Checkpoint saved'
            if 'records' in value:
                return f"{len(value['records'])} note(s)"
        except (ValueError, AttributeError):
            pass
    line = _summary_line(text)
    return 'Done' if line in ('Tool completed.', '(no output)') else line


def tool_call(name, arguments, result):
    """Lines for one agent tool call. `arguments` and `result` must already be
    redacted."""
    ok = not str(result).startswith('TOOL ERROR')
    return [f'{_bullet(ok)} {describe(name, arguments)}', _result(outcome(result), ok)]


def diffstat(diff):
    """[(path, added, removed)] from a unified diff."""
    stats = []
    for line in diff.splitlines():
        if line.startswith('+++ '):
            stats.append([line[6:].split('\t')[0] if line.startswith('+++ b/') else line[4:], 0, 0])
        elif stats and line.startswith('+') and not line.startswith('+++'):
            stats[-1][1] += 1
        elif stats and line.startswith('-') and not line.startswith('---'):
            stats[-1][2] += 1
    return [tuple(s) for s in stats]


def episode_action(action, ok, commands, diff=''):
    """Lines for one executed episode action: its commands with exit codes and
    the files a patch changed."""
    lines = [f'{_bullet(ok)} {ui.bold(action)}']
    for command in commands:
        exit_code = command.get('exit')
        lines.append(_result(f"$ {command.get('cmd', '')}  (exit {exit_code})", exit_code == 0))
    for path, added, removed in diffstat(diff):
        lines.append(_result(f'{path}  {ui.ok("+" + str(added))} {ui.bad("-" + str(removed))}'))
    if len(lines) == 1:
        lines.append(_result('done' if ok else 'failed', ok))
    return lines
