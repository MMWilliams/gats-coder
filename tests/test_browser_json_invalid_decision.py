"""A JSON call with bad arguments returns to the model as a tool error.

It is never dispatched and never ends the task; three in a row pause it.
Fake provider replies drive the real LocalOllama decoder and BrowserAgent loop.
"""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from ledger import browser
from ledger.browser_work import WORK_TOOLS
from experiments.browser_lab.prompt_only import tool_contract


TOOLS = tool_contract()
BAD = {'tool': 'browser_type', 'arguments': {'target': 'p7'}}
# The reply that ended trial small22 at actor call 7 (required summary and next_step omitted).
SMALL22 = {'tool': 'work_checkpoint', 'arguments': {'record_keys': [
    'directory/page1', 'directory/page2', 'directory/page3', 'unique_emails', 'greeted',
    'greet_failed', 'chat_state', 'credentials', 'plan']}}


def scripted(*values):
    client = browser.LocalOllama()
    client.json_tools = True
    requests, replies = [], iter(values)
    def request(path, payload):
        requests.append(deepcopy(payload))
        return {'message': {'role': 'assistant', 'content': json.dumps(next(replies))}}
    client.request = request
    return client, requests


def backend(tools=TOOLS):
    dispatches = []
    return SimpleNamespace(tools=tools, call=lambda name, args: (
        dispatches.append((name, args)) or {'text': 'visible'})), dispatches


def test_small22_checkpoint_reply_is_a_tool_error_and_the_task_continues():
    client, requests = scripted(SMALL22, {'answer': 'ok'})
    stub, dispatches = backend(deepcopy(WORK_TOOLS))
    assert browser.BrowserAgent(client, stub, max_tools=10).ask('One task.') == 'ok'
    assert dispatches == [] and len(requests) == 2
    error = requests[1]['messages'][-1]['content']
    assert error.startswith('TOOL ERROR') and 'summary' in error and 'next_step' in error


def test_invalid_task_finish_is_not_terminal():
    good = {'status': 'incomplete', 'summary': 'Stopped early.'}
    client, requests = scripted({'tool': 'task_finish', 'arguments': {'status': 'completed'}},
                                {'tool': 'task_finish', 'arguments': good})
    stub, dispatches = backend()
    agent = browser.BrowserAgent(client, stub, max_tools=10,
                                 completion_protocol=browser.TASK_FINISH_PROTOCOL)
    assert json.loads(agent.ask('One task.')) == good
    assert dispatches == [] and len(requests) == 2
    assert [event['accepted'] for event in agent.terminal_events] == [False, True]
    assert agent.terminal_decision == good


def test_three_in_a_row_pause_resumably():
    client, requests = scripted(BAD, BAD, BAD)
    stub, dispatches = backend()
    agent = browser.BrowserAgent(client, stub, max_tools=10)
    agent.ask('One task.')
    assert (agent.paused, agent.exhausted, agent.pause_reason) == (True, True, 'invalid_decision')
    assert agent.context_status['can_resume'] is True
    assert dispatches == [] and len(requests) == 3


def test_a_valid_decision_resets_the_streak():
    client, requests = scripted(BAD, BAD, {'tool': 'browser_snapshot', 'arguments': {}},
                                BAD, BAD, {'answer': 'done'})
    stub, dispatches = backend()
    agent = browser.BrowserAgent(client, stub, max_tools=10)
    assert agent.ask('One task.') == 'done'
    assert not agent.paused and dispatches == [('browser_snapshot', {})]


def test_marker_reaches_neither_provider_nor_history():
    client, requests = scripted(BAD, {'answer': 'ok'})
    stub, _ = backend()
    agent = browser.BrowserAgent(client, stub, max_tools=10)
    agent.ask('One task.')
    assert '_ledger_invalid_decision' not in json.dumps([requests, agent.messages])
    assert requests[1]['messages'][-2] == {'role': 'assistant', 'content': json.dumps(BAD)}


@pytest.mark.parametrize('decision', [
    {'tool': 'browser_type', 'arguments': []},
    {'tool': 'browser_type', 'arguments': {'target': 'p7'}, 'extra': 1},
    {'tool': 'unknown_tool', 'arguments': {'target': 'p7'}},
])
def test_malformed_envelopes_stay_fatal(decision):
    client, requests = scripted(decision)
    stub, dispatches = backend()
    with pytest.raises((RuntimeError, ValueError)):
        browser.BrowserAgent(client, stub, max_tools=10).ask('One task.')
    assert dispatches == [] and len(requests) == 1
