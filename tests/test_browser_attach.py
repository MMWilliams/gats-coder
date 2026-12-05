import argparse
import json
from pathlib import Path

import pytest

import ledger.browser as browser

TABS = ("- 0: [Inbox (3)](https://mail.google.com/mail/u/0/#inbox)\n"
        "- 1: (current) [a [b](c) textfree.com d](https://example.com/)\n"
        "- 2: [Messages](https://messages.TextFree.com/inbox) [crashed]")


def open_browser(monkeypatch, tmp_path, tabs=TABS, **options):
    seen = {'calls': [], 'closed': 0}
    class Server:
        tools = []
        def __init__(self, name, command, **kw):
            seen['command'] = command
            seen['config'] = json.loads(Path(command[command.index('--config') + 1]).read_text())
        def _rpc(self, method, params, **k):
            seen['calls'].append(params['name'])
        def call(self, name, arguments):
            seen['calls'].append((name, arguments))
            return tabs
        def close(self):
            seen['closed'] += 1
    monkeypatch.setattr(browser, 'MCPServer', Server)
    monkeypatch.setattr(browser, 'runtime_ready', lambda *a: True)
    return browser.Browser(tmp_path / 'out', **options), seen


def test_attach_drives_running_chrome_and_leaves_its_tabs_open(tmp_path, monkeypatch):
    attached, seen = open_browser(monkeypatch, tmp_path, attach=True)
    attached.close()
    config = seen['config']
    assert config == {'extension': True, 'outputDir': config['outputDir'],
                      'browser': {'browserName': 'chromium', 'launchOptions': {'channel': 'chrome'}}}
    assert '--isolated' not in seen['command']
    assert seen['calls'] == [] and seen['closed'] == 1
    default, seen = open_browser(monkeypatch, tmp_path)
    default.close()
    assert seen['calls'] == ['browser_close'] and seen['closed'] == 1


def test_select_tab_matches_address_only_and_only_lists_and_selects(tmp_path, monkeypatch):
    attached, seen = open_browser(monkeypatch, tmp_path, attach=True)
    assert attached.select_tab('textfree.com') == '2: [Messages](https://messages.TextFree.com/inbox) [crashed]'
    assert seen['calls'] == [('browser_tabs', {'action': 'list'}),
                             ('browser_tabs', {'action': 'select', 'index': 2})]
    with pytest.raises(ValueError, match='No open tab matches nope') as error:
        attached.select_tab('nope')
    attached.close()
    assert TABS in str(error.value)


def test_select_tab_with_no_tabs_names_the_listing(tmp_path, monkeypatch):
    empty = 'No open tabs. Navigate to a URL to create one.'
    attached, seen = open_browser(monkeypatch, tmp_path, tabs=empty, attach=True)
    with pytest.raises(ValueError, match=empty):
        attached.select_tab('mail')
    attached.close()
    assert seen['calls'] == [('browser_tabs', {'action': 'list'})]


def test_attach_flag_with_and_without_url():
    parser = argparse.ArgumentParser()
    browser.add_parser(parser.add_subparsers())
    assert parser.parse_args(['browser']).attach is None
    assert parser.parse_args(['browser', '--attach']).attach == ''
    assert parser.parse_args(['browser', '--attach', 'mail.google.com']).attach == 'mail.google.com'


@pytest.mark.parametrize('attach, selected', [(None, []), ('', []), ('mail', ['mail'])])
def test_run_selects_the_tab_before_the_first_request(monkeypatch, capsys, tmp_path, attach, selected):
    events = []
    class Model:
        def __init__(self, *a, **k): self.model = 'm'
        def preflight(self): pass
    class FakeBrowser:
        def __init__(self, output, **options):
            events.append(('open', options['attach']))
            self.attached = options['attach']
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def select_tab(self, url):
            events.append(('select', url))
            return '0: [Inbox](https://mail.google.com/)'
    class Agent:
        exhausted = False
        def __init__(self, *a): pass
        def ask(self, text, progress):
            events.append(('ask', text))
            return 'done'
    monkeypatch.setattr(browser, 'LocalOllama', Model)
    monkeypatch.setattr(browser, 'Browser', FakeBrowser)
    monkeypatch.setattr(browser, 'BrowserAgent', Agent)
    args = argparse.Namespace(install=False, max_tools=30, login=[], model='m', base_url='', no_thinking=False,
                              json_tools=False, output=str(tmp_path), headless=False, attach=attach, ask='reply')
    assert browser.run(args) == 0
    assert events == [('open', attach is not None), *[('select', url) for url in selected], ('ask', 'reply')]
    assert ('Took over tab 0: [Inbox]' in capsys.readouterr().out) == bool(selected)
