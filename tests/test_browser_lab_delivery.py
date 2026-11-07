"""Exact result transport and uncertain-delivery regressions.

The contract comes from the observed post-save transcription loop and the
at-most-one-delivery requirement. The browser stub simulates actual delivery
before an observation failure; it never consults a task grader or a model.
Actual DOM observation remains covered by test_browser_lab_evidence.
"""
from copy import deepcopy

import pytest

from experiments.browser_lab import reliable
from experiments.browser_lab.actions import available_actions
from experiments.browser_lab.runner import Memory


BASE = 'http://127.0.0.1:8877'
HANDLE = 'sam.west'
RECORD_ID = 'R-confirmed-007'
ITEM = 'Café notebook — Édition ②'
NOTE = 'Keep “blue” seal intact.\nEntrée côté cour\t(two spaces  here)'
EXTRA = 'Dispatch window: 14:05–14:20'
PRIVATE_EMAIL = 'private-route@example.test'
PRIVATE_ADDRESS = '88 Confidential Lane'


def control(ref, label, tag='button', value='', **extra):
    return {'ref': ref, 'label': label, 'tag': tag,
            'type': 'button' if tag == 'button' else 'text',
            'value': value, 'disabled': False, **extra}


class DeliveryBrowser:
    def __init__(self):
        self.calls = []
        self.agent = None
        self.draft = ''
        self.outgoing = []
        self.send_clicks = 0
        self.states_before_send = []
        self.deliver = True
        self.fail_delivery_capture_once = False
        self.handle = HANDLE
        self.thread_id = 'thread-west'

    def call(self, name, args):
        self.calls.append((name, deepcopy(args)))
        if name == 'browser_type':
            self.draft = args['text']
        if name == 'browser_click' and args['target'] == '[data-ledger-ref="send"]':
            # The persistence assertion observes the actual dispatch boundary.
            self.states_before_send.append(self.agent.store.load_task(BASE, self.agent.task_id))
            self.send_clicks += 1
            if self.deliver:
                self.outgoing.append({'id': f'out-{self.send_clicks}', 'sender': 'You',
                                      'outgoing': True, 'text': self.draft})
        return {'text': 'Action executed'}

    def capture(self):
        if self.send_clicks and self.fail_delivery_capture_once:
            self.fail_delivery_capture_once = False
            raise RuntimeError('Simulated observation timeout after Send')
        composer = control('message', 'Message', tag='textarea', type='textarea', value=self.draft)
        send = control('send', 'Send message', type='submit')
        nav = control('messages', 'Messages', tag='a', href=BASE + '/arena')
        self.agent.obs = {'url': BASE + '/arena', 'text': 'Visible chat', 'controls': [composer, send, nav]}
        self.agent.ev = {'conversation': {'handle': self.handle, 'thread_id': self.thread_id,
                                         'messages': deepcopy(self.outgoing)},
                         'forms': [{'key': 'chat', 'fields': [composer], 'buttons': [send]}],
                         'records': [], 'receipts': [], 'notifications': [],
                         'threads': [{'handle': HANDLE, 'name': 'Sam Park', 'ref': 'messages'}]}
        return self.agent.obs, self.agent.ev


@pytest.fixture
def agent(tmp_path, monkeypatch):
    browser = DeliveryBrowser()
    instance = reliable.ReliableAgent(browser, BASE, None, Memory(tmp_path / 'memory.sqlite3'), tmp_path / 'out')
    browser.agent = instance
    monkeypatch.setattr(instance, 'capture', browser.capture)
    browser.capture()
    return instance


def accept_plan(agent, operation='create_request'):
    quote = (f'Create {ITEM}. Notes: {NOTE}\n{EXTRA}. Email: {PRIVATE_EMAIL}. '
             f'Address: {PRIVATE_ADDRESS}. Reply here with the item, notes, and saved ID.')
    if operation == 'lookup':
        quote = f'Look up {ITEM}. Reply here with its full name and {EXTRA}.'
    agent.sources = {HANDLE: {'handle': HANDLE, 'messages': [
        {'sender': 'Sam Park', 'text': quote, 'outgoing': False}]}}
    intent = {'operation': operation, 'source_handle': HANDLE, 'source_quote': quote,
              'recipient_handle': HANDLE, 'record_id': ''}
    agent.execute({'action': 'intent', 'intent': intent})
    values = {'Item': ITEM, 'Notes': NOTE+'\n'+EXTRA, 'Email': PRIVATE_EMAIL, 'Delivery address': PRIVATE_ADDRESS}
    candidate = ({'fields': {}, 'reply_tokens': [ITEM, EXTRA]} if operation == 'lookup' else
                 {'fields': values, 'reply_fields': ['Item', 'Notes']})
    agent.execute({'action': 'plan', 'plan': candidate})


def confirm_save(agent,field_overrides=None):
    fields = [control(f'field-{index}', f['label'], tag='input', value=f['value'], valid=True)
              for index, f in enumerate(agent.guard.plan['fields'])]
    for field in fields:
        field.update(deepcopy((field_overrides or {}).get(field['label'],{})))
    before = {'forms': [{'key': 'request', 'record_id': '', 'fields': fields}], 'receipts': [], 'records': []}
    agent.guard.precheck_submit(before)
    after = deepcopy(before)
    after['forms'][0]['record_id'] = RECORD_ID
    after['receipts'] = [{'kind': 'request', 'operation': 'created', 'record_id': RECORD_ID,
                          'text': f'Request {RECORD_ID} saved successfully.'}]
    assert agent.guard.note_receipt(before, after)


def ready(agent):
    accept_plan(agent)
    confirm_save(agent)
    return agent


def test_send_result_copies_exact_selected_unicode_values_and_omits_private_fields(agent):
    ready(agent)
    result = agent.send_result(HANDLE)
    payload = agent.browser.outgoing[0]['text']
    for literal in (ITEM, NOTE, EXTRA, RECORD_ID):
        assert literal in payload
    assert PRIVATE_EMAIL not in payload and PRIVATE_ADDRESS not in payload
    assert result['text'] == payload and result['delivered_to'] == HANDLE
    assert agent.guard.complete and agent.browser.send_clicks == 1


def test_send_result_dispatch_uses_canonical_accepted_guard_plan(agent):
    ready(agent)
    # A stale controller copy is not authority to change the accepted reply.
    agent.plan['reply_tokens'] = ['Wrong abbreviated item']
    agent.plan['fields'][0]['value'] = 'Wrong abbreviated item'
    result = agent.execute({'action': 'send_result', 'target': HANDLE})
    assert ITEM in result['text'] and NOTE in result['text'] and EXTRA in result['text']
    assert 'Wrong abbreviated item' not in result['text']
    assert agent.guard.complete


def test_send_result_uses_submitted_dropdown_display_label_for_model_selected_id(agent):
    accept_plan(agent)
    values={field['label']:field['value'] for field in agent.guard.plan['fields']}
    values['Item']='sku-cafe-007'
    agent.execute({'action':'plan','plan':{'fields':values,'reply_fields':['Item']}})
    submitted_item={'tag':'select','type':'select-one','value':'sku-cafe-007','display_value':ITEM,
                    'options':[{'value':'sku-cafe-007','label':ITEM},
                               {'value':'other-sku','label':'Different notebook'}]}
    confirm_save(agent,{'Item':submitted_item})
    # The receipt owns an immutable submitted snapshot, not this later caller
    # mutation or any abbreviated controller copy of the original plan.
    submitted_item['display_value']='Unobserved replacement label'
    agent.plan['fields'][0]['value']='Wrong controller copy'
    result=agent.send_result(HANDLE)
    assert ITEM in result['text'] and RECORD_ID in result['text']
    for unrequested in ('sku-cafe-007','Unobserved replacement label','Wrong controller copy',
                        PRIVATE_EMAIL,PRIVATE_ADDRESS,NOTE,EXTRA):
        assert unrequested not in result['text']
    assert agent.guard.complete and agent.browser.send_clicks==1


def test_send_result_rejects_wrong_recipient_before_browser_write(agent):
    ready(agent)
    with pytest.raises(ValueError, match='recipient'):
        agent.send_result('sam.east')
    assert not agent.browser.calls and not agent.guard.complete


def test_send_result_does_not_invent_a_receipt_or_record_id(agent):
    accept_plan(agent)
    with pytest.raises(ValueError, match='receipt|saved|submission|commit'):
        agent.send_result(HANDLE)
    assert not agent.browser.calls and agent.guard.receipt is None


def test_send_result_rejects_a_stale_plan_while_revision_is_unresolved(agent):
    ready(agent)
    agent.unresolved['plan'] = {'action': 'plan', 'error': 'Rejected field revision'}
    with pytest.raises(ValueError, match='Correct the rejected plan'):
        agent.send_result(HANDLE)
    assert not agent.browser.calls


def test_send_result_keeps_restart_outcome_block_without_fresh_receipt_authority(agent, monkeypatch):
    ready(agent)
    agent.checkpoint()
    browser = DeliveryBrowser()
    restarted = reliable.ReliableAgent(browser, BASE, None, Memory(agent.memory.path), agent.output)
    browser.agent = restarted
    monkeypatch.setattr(restarted, 'capture', browser.capture)
    browser.capture()
    assert restarted.resume_notice['receipt']['record_id'] == RECORD_ID
    assert restarted.guard.receipt is None
    with pytest.raises(ValueError, match='Stored task'):
        restarted.send_result(HANDLE)
    assert not browser.calls


@pytest.mark.parametrize('action', ['type', 'select', 'fill_plan'])
def test_post_commit_execution_cannot_edit_record_fields(agent, action, monkeypatch):
    ready(agent)
    item = control('item', 'Item', tag='input', value='Uncommitted replacement')
    if action == 'select':
        item.update(tag='select', type='select-one', value='old', options=[
            {'value': 'old', 'label': ITEM}, {'value': 'other', 'label': 'Other item'}])
    agent.obs['controls'] = [item]
    agent.ev['forms'] = [{'key': 'request', 'record_id': RECORD_ID, 'fields': [item], 'buttons': []}]
    monkeypatch.setattr(agent, 'capture', lambda: (agent.obs, agent.ev))
    with pytest.raises(ValueError, match='committed|saved|receipt|confirmed'):
        agent.execute({'action': action, 'target': 'item', 'value': 'other'})
    assert not agent.browser.calls


def test_post_commit_schema_exposes_result_send_and_navigation_without_edit_tools(agent):
    ready(agent)
    actions = set(available_actions(agent.decision_schema()))
    assert {'send_result', 'observe', 'open_chat', 'click'} <= actions
    assert not {'type', 'select', 'fill_plan', 'submit'} & actions
    agent.execute({'action': 'click', 'target': 'messages'})
    assert agent.browser.calls == [('browser_click', {'target': '[data-ledger-ref="messages"]'})]


def test_send_result_reuses_existing_lookup_catalog_gate_without_inventing_mutation(agent):
    accept_plan(agent, 'lookup')
    with pytest.raises(ValueError, match='catalog'):
        agent.send_result(HANDLE)
    assert not agent.browser.calls
    agent.catalog = {'observed': {'name': ITEM, 'text': EXTRA}}
    result = agent.send_result(HANDLE)
    assert ITEM in result['text'] and EXTRA in result['text']
    assert RECORD_ID not in result['text'] and agent.guard.receipt is None
    assert agent.guard.complete and agent.browser.send_clicks == 1


def test_send_attempt_is_persisted_before_dispatch_and_cleared_after_observed_delivery(agent):
    ready(agent)
    agent.send(HANDLE, f'Saved {RECORD_ID}\n{ITEM}\n{NOTE}\n{EXTRA}')
    persisted = agent.browser.states_before_send[0]
    pending = persisted['pending_delivery']
    assert pending['handle'] == HANDLE
    assert pending['text'] == agent.browser.outgoing[0]['text']
    assert pending['before']['conversation']['messages'] == []
    assert agent.pending_delivery is None
    assert not agent.store.load_task(BASE, agent.task_id).get('pending_delivery')


def test_send_result_reconciles_delivery_after_capture_timeout_without_another_send_click(agent):
    ready(agent)
    agent.browser.fail_delivery_capture_once = True
    with pytest.raises(RuntimeError, match='observation timeout'):
        agent.send_result(HANDLE)
    assert agent.browser.send_clicks == 1 and len(agent.browser.outgoing) == 1
    assert not agent.guard.complete
    # The retry must use the attempt's original before-transcript, because its
    # newly captured transcript already contains the successful first delivery.
    result = agent.send_result(HANDLE)
    assert result['text'] == agent.browser.outgoing[0]['text']
    assert agent.guard.complete and agent.pending_delivery is None
    assert agent.browser.send_clicks == 1


def test_send_reconciles_actual_delivery_after_capture_timeout_without_duplicate_message(agent):
    ready(agent)
    text = f'Saved {RECORD_ID}\n{ITEM}\n{NOTE}\n{EXTRA}'
    agent.browser.fail_delivery_capture_once = True
    with pytest.raises(RuntimeError, match='observation timeout'):
        agent.send(HANDLE, text)
    assert agent.browser.send_clicks == 1 and len(agent.browser.outgoing) == 1
    result = agent.send(HANDLE, text)
    assert result['text'] == text and agent.guard.complete
    assert agent.browser.send_clicks == 1 and len(agent.browser.outgoing) == 1


def test_unknown_delivery_cannot_blindly_send_again_or_change_payload(agent):
    ready(agent)
    text = f'Saved {RECORD_ID}\n{ITEM}\n{NOTE}\n{EXTRA}'
    agent.browser.deliver = False
    agent.browser.fail_delivery_capture_once = True
    with pytest.raises(RuntimeError, match='observation timeout'):
        agent.send(HANDLE, text)
    assert agent.browser.send_clicks == 1 and not agent.browser.outgoing
    for attempted in (text, 'A different phrasing: ' + text):
        with pytest.raises((ValueError, RuntimeError), match='delivery|pending|unresolved|confirm|observed|attempt'):
            agent.send(HANDLE, attempted)
    assert agent.browser.send_clicks == 1 and not agent.guard.complete
    assert agent.pending_delivery['text'] == text


def test_uncertain_attempt_is_retained_in_checkpoint_and_restored_without_automatic_write(agent):
    ready(agent)
    text = f'Saved {RECORD_ID}\n{ITEM}\n{NOTE}\n{EXTRA}'
    agent.browser.fail_delivery_capture_once = True
    with pytest.raises(RuntimeError, match='observation timeout'):
        agent.send(HANDLE, text)
    persisted = agent.store.load_task(BASE, agent.task_id)['pending_delivery']
    assert persisted['text'] == text and persisted['handle'] == HANDLE
    browser = DeliveryBrowser()
    restarted = reliable.ReliableAgent(browser, BASE, None, Memory(agent.memory.path), agent.output)
    browser.agent = restarted
    assert restarted.pending_delivery == persisted
    assert not restarted.guard.complete and not browser.calls


def test_result_delivery_blocks_any_later_send_result_without_more_browser_writes(agent):
    ready(agent)
    agent.send_result(HANDLE)
    calls = deepcopy(agent.browser.calls)
    with pytest.raises(ValueError, match='confirmed reply|complete|delivered'):
        agent.send_result(HANDLE)
    assert agent.browser.calls == calls and agent.browser.send_clicks == 1
