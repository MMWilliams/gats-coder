"""The observed08 credential-list loop is not a valid memory-phase action."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from ledger.browser import Browser, function_tool
from ledger.browser_work import WORK_TOOLS, WORK_TOOL_NAMES


def prepared(tmp_path):
    browser = Browser.__new__(Browser)
    browser.logins = None
    browser._credential_mode = False
    browser.data = SimpleNamespace(output=tmp_path)
    browser._work = None
    browser._work_scope = 'memory-phase'
    browser._work_observations = 0
    browser._work_observation_chars = 0
    browser.tools = deepcopy(WORK_TOOLS)+[
        function_tool(name, 'Browser operation.', {}, []) for name in
        ('browser_close', 'browser_credentials', 'browser_snapshot', 'browser_navigate')]
    calls = []
    browser._call = lambda name, args: (calls.append((name,args)) or {'text': 'Current browser result.'})
    return browser, calls


@pytest.mark.parametrize('name', ['browser_close','browser_credentials','browser_snapshot','browser_navigate'])
def test_memory_phase_pauses_every_browser_tool_before_rpc(tmp_path, name):
    browser, calls = prepared(tmp_path)
    browser.set_context_usage(100000, 120000)
    assert {tool['function']['name'] for tool in browser.context_tools()} <= WORK_TOOL_NAMES
    for _ in range(3):
        with pytest.raises(ValueError, match='Checkpoint required'):
            browser.call(name, {})
    assert calls == []
    browser.context_checkpoint_committed()
    assert browser.call(name, {})['text'] == 'Current browser result.'
    assert len(calls) == 1


def test_pending_readback_cannot_be_bypassed_by_credential_listing(tmp_path):
    browser, calls = prepared(tmp_path)
    browser.set_context_usage(100000, 120000)
    try:
        source = browser.work.observe('Observed item-A', 'browser_snapshot', 'https://example.test')
        browser.call('work_store', {'records': [{'key':'one','note':'Model note.','status':'pending',
            'fields':[{'name':'reference','value':'item-A','source_id':source}], 'evidence':[]}]})
        receipt = json.loads(browser.call('work_checkpoint', {
            'summary':'One stored item.','next_step':'Read it.','record_keys':['one']})['text'])
        browser.context_checkpoint_committed(receipt)
        assert {tool['function']['name'] for tool in browser.context_tools()} <= {'work_read','work_source'}
        with pytest.raises(ValueError, match='Readback'):
            browser.call('browser_credentials', {})
        assert not calls
        browser.call('work_read', {'checkpoint_id':receipt['checkpoint_id']})
        assert browser.call('browser_credentials', {})['text'] == 'Current browser result.'
        assert len(calls) == 1
    finally:
        browser.work.close()
