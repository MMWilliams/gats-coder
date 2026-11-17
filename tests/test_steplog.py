"""The step transcript: every tool call, command and file change gets a line."""
import io
import sys
from types import SimpleNamespace

from ledger import browser, steplog, tui, ui


def plain(lines):
    return [ui.plain(line) for line in lines]


def test_tool_call_shows_arguments_and_first_result_line():
    lines = plain(steplog.tool_call('browser_navigate', {'url': 'https://x.test/a'},
                                    '### Page\n- Page Title: X\nmore'))
    assert lines[0].endswith('Open https://x.test/a')
    assert lines[1].endswith('Page: X')


def test_tool_error_and_long_values_stay_one_line():
    lines = plain(steplog.tool_call('browser_evaluate', {'function': 'a\n' * 200},
                                    "TOOL ERROR: Not allowed to load local resource"))
    assert len(lines) == 2 and '\n' not in lines[0] and len(lines[0]) < 200
    assert lines[1].endswith('Failed: Not allowed to load local resource')


def test_episode_action_lists_commands_and_files():
    diff = ('--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n-old\n+new\n+more\n'
            '--- /dev/null\n+++ b/test_calc.py\n@@ -0,0 +1 @@\n+t\n')
    lines = plain(steplog.episode_action('ApplyPatch:a', True,
                                         [{'cmd': 'git apply a.patch', 'exit': 0}], diff))
    assert lines[1].endswith('$ git apply a.patch (exit 0)')
    assert lines[2].endswith('calc.py +2 -1') and lines[3].endswith('test_calc.py +1 -0')


def test_log_prints_only_while_the_spinner_owns_the_terminal(monkeypatch):
    out = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', out)
    handle = tui.Progress('x')
    handle.log('hidden')
    handle.live = True
    handle.log('shown')
    assert 'hidden' not in out.getvalue() and 'shown\n' in out.getvalue()


def test_browser_agent_logs_each_call():
    import json
    from copy import deepcopy
    client = browser.LocalOllama()
    client.json_tools = True
    replies = iter([{'tool': 'browser_navigate', 'arguments': {'url': 'https://x.test'}}, {'answer': 'ok'}])
    client.request = lambda path, payload: {'message': {'role': 'assistant', 'content': json.dumps(next(replies))}}
    from experiments.browser_lab.prompt_only import tool_contract
    stub = SimpleNamespace(tools=tool_contract(), call=lambda name, args: {'text': 'Loaded X'})
    logged, labels = [], []
    progress = SimpleNamespace(log=lambda *lines: logged.extend(lines))
    def report(text):
        labels.append(text)
    report.log = progress.log
    report.update = report
    assert browser.BrowserAgent(client, stub, max_tools=5).ask('go', report) == 'ok'
    assert ui.plain(logged[0]).endswith('Open https://x.test') and ui.plain(logged[1]).endswith('Loaded X')
    assert any(label.startswith('model thinking') for label in labels)


def test_plain_english_for_notes_forms_and_unknown_tools():
    form = {'fields': [{'name': 'Link', 'value': 'https://y.test'}]}
    assert steplog.describe('browser_fill_form', form) == 'Fill in Link = "https://y.test"'
    notes = {'records': [{'key': 'v1', 'status': 'in_progress'}]}
    assert steplog.describe('work_store', notes) == 'Save notes: v1 (in progress)'
    assert steplog.describe('browser_resize', {'width': 800}) == 'Resize (width 800)'
    assert steplog.outcome('TOOL ERROR: ValueError: {"message": "Quote not found"}') == 'Failed: Quote not found'
    assert steplog.outcome('x\n### Downloads saved by Ledger\n- C:/d/a.mp4\n') == 'Downloaded C:/d/a.mp4'
