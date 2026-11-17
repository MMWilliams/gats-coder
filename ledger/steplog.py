"""One readable transcript line per step: what ran, with what, and what came back.

Pure formatting, so the look is testable without a terminal. tui.Progress.log
prints the lines above the working indicator, the way an interactive coding
agent shows each command and edit as it happens.
"""
import json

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
    import re
    line = _summary_line(text)
    return re.sub(r"0x[0-9a-fA-F]+|\d+|'[^']*'|\"[^\"]*\"", '#', line)[:200]


def tool_call(name, arguments, result):
    """Lines for one agent tool call. `arguments` and `result` must already be
    redacted."""
    if isinstance(arguments, dict):
        shown = ', '.join(f'{key}={_one_line(json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value, 80)}'
                          for key, value in arguments.items())
    else:
        shown = _one_line(arguments, 80)
    ok = not str(result).startswith('TOOL ERROR')
    first = _summary_line(result)
    return [f'{_bullet(ok)} {ui.bold(name)}({_one_line(shown, 120)})', _result(first, ok)]


def diffstat(diff):
    """[(path, added, removed)] from a unified diff."""
    stats, path = [], None
    for line in diff.splitlines():
        if line.startswith('+++ '):
            path = line[6:].split('\t')[0] if line.startswith('+++ b/') else line[4:]
            stats.append([path, 0, 0])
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
