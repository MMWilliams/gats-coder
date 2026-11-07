"""Readiness regressions from the frozen correction and appointment traces.

Expected field values come from synthetic source instructions and original UI
fixtures. No grader/private state or model calls are used.
"""
from copy import deepcopy

import pytest

from experiments.browser_lab import reliable
from experiments.browser_lab.actions import available_actions
from experiments.browser_lab.guards import GuardError, TaskGuard
from experiments.browser_lab.runner import Memory


BASE = 'http://127.0.0.1:8877'
HANDLE = 'sam.west'
RECORD = 'R-existing-001'
QUOTE = ('Update R-existing-001: quantity 3, priority Urgent, due date 2027-02-18, '
         'notes Use the side entrance. Keep item Blue notebook and status Open. '
         'Reply here with the updated ID and item name.')
ORIGINAL = {'Item': 'Blue notebook', 'Quantity': '1', 'Priority': 'Normal',
            'Due date': '2027-02-10', 'Notes': 'Leave at reception', 'Status': 'Open'}
CHANGED = {**ORIGINAL, 'Quantity': '3', 'Priority': 'Urgent',
           'Due date': '2027-02-18', 'Notes': 'Use the side entrance'}
PARTIAL = {label: CHANGED[label] for label in ('Item', 'Quantity', 'Status')}


def sources(quote=QUOTE):
    return {HANDLE: {'handle': HANDLE, 'messages': [
        {'sender': 'Sam Park', 'text': quote, 'outgoing': False}]}}


def planned(fields=None, operation='update_request', quote=QUOTE):
    return {'operation': operation, 'source_handle': HANDLE, 'source_quote': quote,
            'recipient_handle': HANDLE, 'record_id': RECORD if operation == 'update_request' else '',
            'fields': [{'label': key, 'value': value} for key, value in (PARTIAL if fields is None else fields).items()],
            'reply_tokens': ['Blue notebook']}


def control(ref, label, tag='input', value='', **extra):
    return {'ref': ref, 'label': label, 'tag': tag, 'type': 'text',
            'value': value, 'disabled': False, **extra}


def evidence(values, record_id=RECORD, kind='request', final=True):
    fields = [control(f'field-{index}', label, value=value, required=True, valid=True,
                      type='number' if label == 'Quantity' else 'text')
              for index, (label, value) in enumerate(values.items())]
    button = control('save' if final else 'next', 'Save changes' if final else 'Next',
                     tag='button', type='submit')
    return {'forms': [{'key': kind, 'record_id': record_id, 'fields': fields, 'buttons': [button]}],
            'records': [], 'receipts': [], 'notifications': [], 'threads': [], 'conversation': None}


def update_guard():
    guard = TaskGuard()
    guard.observe(evidence(ORIGINAL))
    guard.set_plan(planned(), sources())
    return guard


class BrowserCalls:
    def __init__(self):
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, deepcopy(args)))
        return {'text': 'Action executed'}


@pytest.fixture
def agent(tmp_path):
    result = reliable.ReliableAgent(BrowserCalls(), BASE, None,
        Memory(tmp_path / 'memory.sqlite3'), tmp_path / 'out')
    result.obs = {'url': BASE + '/arena', 'text': '', 'controls': []}
    result.ev = evidence(ORIGINAL)
    result.sources = sources()
    result.sources_scanned = True
    result.guard.observe(result.ev)
    result.execute({'action': 'intent', 'intent': {key: value for key, value in planned().items()
                    if key not in ('fields', 'reply_tokens')}})
    result.execute({'action': 'plan', 'plan': {'fields': PARTIAL, 'reply_fields': ['Item']}})
    show(result, CHANGED)
    return result


def show(agent, values, **kwargs):
    agent.ev = evidence(values, **kwargs)
    form = agent.ev['forms'][0]
    agent.obs['controls'] = [*form['fields'], *form['buttons'],
        control('requests', 'Requests', tag='a', href=BASE + '/arena')]
    agent.guard.observe(agent.ev)


def context(agent):
    return agent.model_context(agent.decision_schema())


def test_unplanned_drift_is_not_offered_and_direct_submit_never_dispatches(agent):
    # This schema assertion reproduces the missing gate in correction step 16.
    assert 'submit' not in available_actions(agent.decision_schema())
    with pytest.raises(ValueError, match='Unplanned field changed'):
        agent.execute({'action': 'submit', 'target': 'save'})
    assert agent.browser.calls == [] and agent.guard.pending is None
    state = context(agent)
    assert 'revise' in state['required_workflow_stage']
    drift = {issue['label']: issue for issue in state['submit_readiness']['issues']
             if issue['code'] == 'unplanned_change'}
    assert set(drift) == {'Priority', 'Due date', 'Notes'}
    assert drift['Notes']['original_value'] == 'Leave at reception'
    assert drift['Notes']['current_value'] == 'Use the side entrance'
    assert {field['label'] for field in agent.plan['fields']} == set(PARTIAL)
    assert {'plan', 'read_source', 'recall', 'type'} <= set(state['available_actions'])


@pytest.mark.parametrize('values', [CHANGED, {**ORIGINAL, 'Quantity': '3'}])
def test_readiness_is_side_effect_free_with_ready_and_blocked_evidence(values):
    guard = update_guard()
    guard.pending = {'sentinel': 'existing authorization must not be overwritten by inspection'}
    before = deepcopy(vars(guard))
    for _ in range(2):
        result = guard.submit_readiness(evidence(values))
        assert result['ready'] == (values['Notes'] == ORIGINAL['Notes'])
        assert vars(guard) == before


def test_only_precheck_establishes_pending_authority():
    guard = update_guard()
    ui = evidence({**ORIGINAL, 'Quantity': '3'})
    assert guard.submit_readiness(ui)['ready']
    assert guard.pending is None
    guard.precheck_submit(ui)
    assert guard.pending['fields']['quantity']['value'] == '3'


def test_navigation_and_same_plan_do_not_erase_update_drift(agent):
    originals = agent.guard.export_baselines()
    agent.execute({'action': 'click', 'target': 'requests'})
    agent.ev = {**agent.ev, 'forms': []}
    agent.obs['controls'] = []
    assert not context(agent)['submit_readiness']['ready']
    show(agent, CHANGED)
    agent.execute({'action': 'plan', 'plan': {'fields': PARTIAL, 'reply_fields': ['Item']}})
    assert 'submit' not in available_actions(agent.decision_schema())
    assert agent.guard.export_baselines() == originals
    assert {field['label'] for field in agent.plan['fields']} == set(PARTIAL)


def test_explicit_expanded_plan_requires_current_fields_to_match(agent):
    originals = agent.guard.export_baselines()
    with pytest.raises(ValueError, match='Unplanned field changed'):
        agent.execute({'action': 'submit', 'target': 'save'})
    agent.execute({'action': 'plan', 'plan': {'fields': CHANGED, 'reply_fields': ['Item']}})
    show(agent, {**CHANGED, 'Notes': 'incorrect actual field'})
    assert 'submit' not in available_actions(agent.decision_schema())
    with pytest.raises(ValueError, match='Field differs from plan: Notes'):
        agent.execute({'action': 'submit', 'target': 'save'})
    show(agent, CHANGED)
    assert 'submit' in available_actions(agent.decision_schema())
    assert context(agent)['submit_readiness']['ready']
    assert 'ready to submit' in context(agent)['required_workflow_stage']
    assert agent.guard.export_baselines() == originals
    assert agent.guard.pending is None and not agent.browser.calls


def test_restoring_unplanned_values_recovers_without_authorizing_them(agent):
    show(agent, {**ORIGINAL, 'Quantity': '3'})
    assert context(agent)['submit_readiness']['ready']
    assert 'submit' in available_actions(agent.decision_schema())
    assert {field['label'] for field in agent.plan['fields']} == set(PARTIAL)


@pytest.mark.parametrize('earlier', [None, 'wrong@example.test', 'west@example.test'])
def test_readiness_uses_only_actual_prior_wizard_observations(earlier):
    guard = TaskGuard()
    guard.set_plan(planned({'Quantity': '2', 'Email': 'west@example.test'}, 'create_request'), sources())
    if earlier:
        guard.observe(evidence({'Email': earlier}, record_id=''))
    before = deepcopy(vars(guard))
    ui = evidence({'Quantity': '2'}, record_id='')
    ready = guard.submit_readiness(ui)
    assert ready['ready'] == (earlier == 'west@example.test')
    assert vars(guard) == before
    if not ready['ready']:
        with pytest.raises(GuardError, match='Email'):
            guard.precheck_submit(ui)


@pytest.mark.parametrize('problem', ['native_invalid', 'wrong_record', 'ambiguous_form'])
def test_native_and_record_boundaries_remain_blocked(problem):
    guard = update_guard()
    ui = evidence({**ORIGINAL, 'Quantity': '3'})
    if problem == 'native_invalid':
        ui['forms'][0]['fields'][0]['valid'] = False
    elif problem == 'wrong_record':
        ui['forms'][0]['record_id'] = 'R-other-999'
    else:
        ui['forms'].append(deepcopy(ui['forms'][0]))
    before = deepcopy(vars(guard))
    ready = guard.submit_readiness(ui)
    assert not ready['ready'] and ready['issues']
    assert vars(guard) == before
    with pytest.raises(GuardError):
        guard.precheck_submit(ui)
    assert guard.pending is None


def test_complete_appointment_has_explicit_ready_stage_without_authority(agent):
    values = {'Contact': HANDLE, 'Appointment title': 'Planning review',
              'Date': '2027-03-18', 'Time': '09:30', 'Notes': 'Bring agenda'}
    quote = 'Book Planning review for sam.west on 2027-03-18 at 09:30. Notes: Bring agenda. Reply here with the ID.'
    agent.sources = sources(quote)
    agent.execute({'action': 'intent', 'intent': {'operation': 'appointment',
        'source_handle': HANDLE, 'recipient_handle': HANDLE, 'source_quote': quote, 'record_id': ''}})
    agent.execute({'action': 'plan', 'plan': {'fields': values, 'reply_fields': ['Appointment title']}})
    show(agent, values, record_id='', kind='appointment')
    before = deepcopy(vars(agent.guard))
    state = context(agent)
    assert state['submit_readiness']['ready']
    assert 'submit' in state['available_actions']
    assert 'ready to submit' in state['required_workflow_stage']
    assert agent.guard.pending is None and not agent.browser.calls
    assert vars(agent.guard) == before


def test_valid_wizard_page_without_final_button_does_not_claim_ready_to_submit(agent):
    show(agent, {**ORIGINAL, 'Quantity': '3'}, final=False)
    state = context(agent)
    assert 'submit' not in state['available_actions']
    assert 'ready to submit' not in state['required_workflow_stage']
    assert agent.guard.pending is None


@pytest.mark.parametrize('state', ['committed', 'lookup', 'no_plan'])
def test_non_mutation_or_completed_states_never_report_ready(state):
    guard = update_guard()
    if state == 'committed':
        guard.receipt = {'record_id': RECORD}
    elif state == 'lookup':
        guard.set_plan(planned({}, 'lookup'), sources())
    else:
        guard.clear_plan()
    before = deepcopy(vars(guard))
    assert not guard.submit_readiness(evidence(CHANGED))['ready']
    assert vars(guard) == before
