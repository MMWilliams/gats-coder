"""Workflow phase boundaries grounded in the interrupted six-case attempt.

The completed intake log had eight work edits and 67 wizard navigation clicks
before any accepted plan. These checks require both action-schema and runtime
gates, while retaining login, reference reads and actually observed draft data.
No model calls, browser server calls or grading expectations are used here.
"""
from copy import deepcopy

import pytest

from experiments.browser_lab import reliable
from experiments.browser_lab.runner import Memory


BASE = 'http://127.0.0.1:8877'
HANDLE = 'sam.west'
VALUES = {'Contact': 'c-west', 'Customer name': 'Sam Park', 'Email': 'west@example.test',
          'Delivery address': '14 Cedar Lane', 'Item': 'Blue notebook', 'Quantity': '2',
          'Priority': 'Normal', 'Due date': '2027-01-15', 'Notes': 'Keep seal intact', 'Status': 'Open'}
QUOTE = ('Create 2 Blue notebook units for Sam Park, sam.west. Email: west@example.test. '
         'Deliver to 14 Cedar Lane by 2027-01-15. Priority Normal; status Open. '
         'Notes: Keep seal intact. Reply here with the saved ID and item name.')


class BrowserCalls:
    def __init__(self):
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, deepcopy(args)))
        return {'text': 'Action executed'}


def control(ref, label, tag='button', value='', **extra):
    return {'ref': ref, 'label': label, 'tag': tag,
            'type': 'button' if tag == 'button' else 'text', 'value': value, 'disabled': False, **extra}


@pytest.fixture
def agent(tmp_path):
    result = reliable.ReliableAgent(BrowserCalls(), BASE, None, Memory(tmp_path / 'memory.sqlite3'), tmp_path / 'out')
    result.obs = {'url': BASE + '/arena', 'text': '', 'controls': []}
    result.ev = {'forms': [], 'records': [], 'receipts': [], 'notifications': [], 'threads': [], 'conversation': None}
    return result


def source(agent):
    agent.sources = {HANDLE: {'handle': HANDLE, 'messages': [{'sender': 'Sam Park', 'text': QUOTE, 'outgoing': False}]}}


def intent(agent):
    source(agent)
    return agent.execute({'action': 'intent', 'intent': {'operation': 'create_request',
        'source_handle': HANDLE, 'source_quote': QUOTE, 'recipient_handle': HANDLE, 'record_id': ''}})


def accepted_plan(agent):
    intent(agent)
    return agent.execute({'action': 'plan', 'plan': {'fields': deepcopy(VALUES), 'reply_fields': ['Item']}})


def work_page(agent, kind='request'):
    text = control('notes', 'Notes', tag='textarea', type='textarea')
    select = control('contact', 'Contact', tag='select', type='select-one', options=[
        {'value': 'c-west', 'label': 'Sam Park · sam.west'}, {'value': 'c-east', 'label': 'Sam Park · sam.east'}])
    buttons = [control('next', 'Next', type='submit'), control('back', 'Back'),
               control('save', 'Save changes', type='submit')]
    nav = control('catalog-nav', 'Catalog', tag='a', href=BASE + '/arena')
    agent.obs['controls'] = [text, select, *buttons, nav]
    agent.ev['forms'] = [{'key': kind, 'record_id': '', 'fields': [text, select], 'buttons': buttons}]


def branches(agent, action):
    return [b for b in agent.decision_schema().get('oneOf', [])
            if action in b.get('properties', {}).get('action', {}).get('enum', [])]


def allowed_targets(agent, action):
    return {target for b in branches(agent, action)
            for target in b.get('properties', {}).get('target', {}).get('enum', [])}


def available(agent):
    return {action for b in agent.decision_schema().get('oneOf', [])
            for action in b.get('properties', {}).get('action', {}).get('enum', [])}


WORK_ACTIONS = [
    {'action': 'type', 'target': 'notes', 'value': 'Unplanned text'},
    {'action': 'select', 'target': 'contact', 'value': 'c-west'},
    {'action': 'click', 'target': 'next'},
    {'action': 'click', 'target': 'back'},
    {'action': 'submit', 'target': 'save'},
    {'action': 'fill_plan'},
]


@pytest.mark.parametrize('kind', ['request', 'appointment'])
@pytest.mark.parametrize('has_intent', [False, True])
def test_unplanned_work_controls_and_wizard_navigation_are_absent_from_schema(agent, kind, has_intent):
    source(agent)
    if has_intent:
        intent(agent)
    work_page(agent, kind)
    for decision in WORK_ACTIONS:
        action = decision['action']
        if 'target' in decision:
            assert decision['target'] not in allowed_targets(agent, action)
        else:
            assert action not in available(agent)


@pytest.mark.parametrize('kind', ['request', 'appointment'])
@pytest.mark.parametrize('decision', WORK_ACTIONS)
def test_direct_execution_cannot_edit_or_advance_work_before_plan(agent, kind, decision):
    intent(agent)
    work_page(agent, kind)
    with pytest.raises(ValueError, match='plan'):
        agent.execute(decision)
    assert agent.browser.calls == [] and agent.primitives == []
    assert agent.plan is None and agent.guard.pending is None


def test_login_fields_and_signin_remain_available_before_sources_or_plan(agent):
    username = control('user', 'Username', tag='input')
    password = control('password', 'Password', tag='input', type='password')
    button = control('signin', 'Sign in', type='submit')
    agent.obs['controls'] = [username, password, button]
    agent.ev['forms'] = [{'key': 'login', 'fields': [username, password], 'buttons': [button]}]
    assert available(agent) == {'type', 'click', 'observe'}
    assert allowed_targets(agent, 'type') == {'user', 'password'}
    agent.execute({'action': 'type', 'target': 'user', 'value': 'trainee@ledger.local'})
    agent.execute({'action': 'type', 'target': 'password', 'value': 'practice-local'})
    agent.execute({'action': 'click', 'target': 'signin'})
    assert [name for name, _ in agent.browser.calls] == ['browser_type', 'browser_type', 'browser_click']


def test_messages_require_source_scan_before_offering_intent_or_navigation(agent):
    source(agent)  # Merely seeing one incoming conversation is not a full scan.
    first = control('west', 'Sam Park', tag='button')
    second = control('east', 'Sam Park', tag='button')
    nav = control('requests', 'Requests', tag='a', href=BASE + '/arena')
    agent.obs['controls'] = [first, second, nav]
    agent.ev['threads'] = [{'handle': HANDLE, 'ref': 'west'}, {'handle': 'sam.east', 'ref': 'east'}]
    assert available(agent) == {'scan_chats', 'observe'}
    assert 'source' in agent.model_context(agent.decision_schema())['required_workflow_stage']
    agent.sources_scanned = True
    assert 'intent' in available(agent)
    assert not {'click', 'type', 'select', 'fill_plan', 'submit'} & available(agent)


def test_reference_filters_record_selector_and_navigation_remain_readable_after_intent(agent):
    intent(agent)
    work_page(agent)
    selector = control('record-id', 'Request ID', tag='select', type='select-one', options=[
        {'value': '', 'label': 'Create a new request'}, {'value': 'R-existing-001', 'label': 'R-existing-001 · Sam Park'}])
    search = control('catalog-search', 'Search catalog', tag='input', type='search')
    agent.obs['controls'] += [selector, search]
    agent.ev['forms'].append({'key': 'catalog', 'fields': [search], 'buttons': []})
    assert 'record-id' in allowed_targets(agent, 'select')
    assert 'catalog-search' in allowed_targets(agent, 'type')
    assert 'catalog-nav' in allowed_targets(agent, 'click')
    agent.execute({'action': 'select', 'target': 'record-id', 'value': 'R-existing-001'})
    agent.execute({'action': 'type', 'target': 'catalog-search', 'value': 'Blue notebook'})
    agent.execute({'action': 'click', 'target': 'catalog-nav'})
    assert [name for name, _ in agent.browser.calls] == ['browser_select_option', 'browser_type', 'browser_click']


def test_accepted_plan_unlocks_observed_work_controls_and_wizard_pages(agent):
    accepted_plan(agent)
    work_page(agent)
    assert 'notes' in allowed_targets(agent, 'type') and 'contact' in allowed_targets(agent, 'select')
    assert {'next', 'back'} <= allowed_targets(agent, 'click')
    assert 'save' not in allowed_targets(agent, 'submit') and 'fill_plan' in available(agent)
    for decision in WORK_ACTIONS[:4]:
        agent.execute(decision)
    assert [name for name, _ in agent.browser.calls] == ['browser_type', 'browser_select_option', 'browser_click', 'browser_click']
    fields = [control(f'filled-{i}', label, tag='input', value=value, valid=True, required=True)
              for i, (label, value) in enumerate(VALUES.items())]
    save = control('save', 'Save changes', type='submit')
    agent.ev['forms'] = [{'key': 'request', 'record_id': '', 'fields': fields, 'buttons': [save]}]
    agent.obs['controls'] = [*fields, save]
    assert 'save' in allowed_targets(agent, 'submit')
    assert agent.guard.pending is None


def test_first_intent_and_plan_preserve_preobserved_matching_wizard_pages(agent):
    source(agent)
    first_labels = {'Contact', 'Customer name', 'Email', 'Delivery address'}
    pages = [[control(f'field-{i}', label, tag='input', value=value, required=True, valid=True)
              for i, (label, value) in enumerate(VALUES.items()) if (label in first_labels) == first]
             for first in (True, False)]
    for fields in pages:
        agent.ev['forms'] = [{'key': 'request', 'record_id': '', 'fields': fields, 'buttons': []}]
        agent.obs['controls'] = fields
        agent.guard.observe(agent.ev)
    assert agent.intent is None and agent.plan is None
    accepted_plan(agent)
    assert agent.guard.precheck_submit(agent.ev)['authorized']
    assert len(agent.guard.pending['fields']) == len(VALUES)
    assert agent.guard.pending['fields']['email']['value'] == VALUES['Email']


def test_failed_scan_does_not_unlock_later_workflow_stage(agent, monkeypatch):
    agent.ev['threads'] = [{'handle': HANDLE, 'ref': 'west'}, {'handle': 'sam.east', 'ref': 'east'}]
    visited = []
    monkeypatch.setattr(agent, 'capture', lambda: (agent.obs, agent.ev))
    def open_chat(handle):
        visited.append(handle)
        if handle == 'sam.east':
            raise RuntimeError('Conversation did not become visible')
        source(agent)
    monkeypatch.setattr(agent, 'open_chat', open_chat)
    with pytest.raises(RuntimeError, match='not become visible'):
        agent.execute({'action': 'scan_chats'})
    assert visited == [HANDLE, 'sam.east']
    assert agent.sources_scanned is False


def test_completed_scan_checkpoint_survives_restart_but_not_new_task(agent, monkeypatch):
    agent.ev['threads'] = [{'handle': HANDLE, 'ref': 'west'}, {'handle': 'sam.east', 'ref': 'east'}]
    visited = []
    monkeypatch.setattr(agent, 'capture', lambda: (agent.obs, agent.ev))
    def open_chat(handle):
        visited.append(handle)
        agent.sources[handle] = {'handle': handle, 'messages': [{'sender': 'Sam Park', 'text': QUOTE}]}
    monkeypatch.setattr(agent, 'open_chat', open_chat)
    agent.execute({'action': 'scan_chats'})
    assert visited == [HANDLE, 'sam.east'] and agent.sources_scanned
    restarted = reliable.ReliableAgent(BrowserCalls(), BASE, None, Memory(agent.memory.path), agent.output)
    assert restarted.sources_scanned
    restarted.bind_task('independent-new-round')
    assert not restarted.sources_scanned and not restarted.sources


@pytest.mark.parametrize('boundary', ['schema', 'execution'])
def test_rejected_plan_revision_keeps_work_controls_locked_until_corrected(agent, boundary):
    accepted_plan(agent)
    with pytest.raises(ValueError, match='actual field'):
        agent.execute({'action': 'plan', 'plan': {'fields': VALUES, 'reply_fields': ['Not a field']}})
    assert agent.plan and 'plan' in agent.unresolved
    work_page(agent)
    for decision in WORK_ACTIONS[:4]:
        if boundary == 'schema':
            assert decision['target'] not in allowed_targets(agent, decision['action'])
        else:
            with pytest.raises(ValueError, match='plan'):
                agent.execute(decision)
    assert not agent.browser.calls
    agent.execute({'action': 'plan', 'plan': {'fields': deepcopy(VALUES), 'reply_fields': ['Item']}})
    assert 'plan' not in agent.unresolved
    assert 'notes' in allowed_targets(agent, 'type') and 'next' in allowed_targets(agent, 'click')
