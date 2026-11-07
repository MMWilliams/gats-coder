"""Regressions grounded in the six failed/qualified no-help task attempts."""
from copy import deepcopy
import json

import pytest

from experiments.browser_lab.guards import GuardError, TaskGuard


SOURCES = {'jordan.planning': {'name': 'Jordan', 'messages': [
    {'sender': 'Jordan', 'text': 'Create 2 Blue notebook units for sam.west. Reply to sam.west with the saved ID and Blue notebook.'},
    {'sender': 'Jordan', 'text': 'Update R-existing-001: Quantity 3. Reply here with its ID and Blue notebook.'}]}}


def plan(operation='create_request'):
    if operation == 'update_request':
        return {'operation': operation, 'source_handle': 'jordan.planning',
                'source_quote': SOURCES['jordan.planning']['messages'][1]['text'],
                'recipient_handle': 'jordan.planning', 'record_id': 'R-existing-001',
                'fields': [{'label': 'Quantity', 'value': '3'}], 'reply_tokens': ['Blue notebook']}
    return {'operation': operation, 'source_handle': 'jordan.planning',
            'source_quote': SOURCES['jordan.planning']['messages'][0]['text'],
            'recipient_handle': 'sam.west', 'fields': [{'label': 'Quantity', 'value': '2'}],
            'reply_tokens': ['Blue notebook']}


def field(label='Quantity', value='2', **kwargs):
    return {'label': label, 'value': value, 'type': 'number', 'required': True, 'valid': True, **kwargs}


def evidence(fields=None, record_id='', notices=None, messages=None, handle='sam.west'):
    return {'forms': [{'key': 'request', 'record_id': record_id, 'fields': fields if fields is not None else [field()]}],
            'receipts': notices or [], 'records': [],
            'conversation': {'handle': handle, 'thread_id': 't-' + handle,
                'messages': messages or []}}


def notice(record_id='R-new-001', operation='created'):
    return {'kind': 'request', 'operation': operation, 'record_id': record_id, 'text': f'Request {record_id} {operation} successfully.'}


def ready_guard():
    guard = TaskGuard(); guard.set_plan(plan(), SOURCES)
    before = evidence(); guard.precheck_submit(before)
    after = evidence(record_id='R-new-001', notices=[notice()])
    assert guard.note_receipt(before, after)
    return guard


def test_task_cannot_be_sourced_from_its_own_fabricated_confirmation():
    sources = deepcopy(SOURCES)
    sources['jordan.planning']['messages'][0]['outgoing'] = True
    with pytest.raises(GuardError, match='incoming'):
        TaskGuard().set_plan(plan(), sources)


@pytest.mark.parametrize('recipient', ['sam.east', 'sam', 'riley.delivery'])
def test_recipient_must_be_source_or_exact_explicit_handle(recipient):
    wrong = plan(); wrong['recipient_handle'] = recipient
    with pytest.raises(GuardError, match='explicit handle'):
        TaskGuard().set_plan(wrong, SOURCES)


def test_wrong_fields_or_unobserved_fields_never_authorize_submission():
    guard = TaskGuard(); guard.set_plan(plan(), SOURCES)
    with pytest.raises(GuardError, match='differs'):
        guard.precheck_submit(evidence([field(value='1')]))
    assert guard.pending is None
    guard.reset_draft()
    with pytest.raises(GuardError, match='Unobserved'):
        guard.precheck_submit(evidence([]))


def test_native_invalid_required_field_blocks_even_if_not_in_plan():
    guard = TaskGuard(); guard.set_plan(plan(), SOURCES)
    with pytest.raises(GuardError, match='Invalid'):
        guard.precheck_submit(evidence([field(), field('Email', '', type='email', valid=False)]))


def test_wizard_fields_persist_but_record_switch_clears_them():
    guard = TaskGuard(); intended = plan()
    intended['fields'].append({'label': 'Email', 'value': 'west@example.test'})
    guard.set_plan(intended, SOURCES)
    guard.observe(evidence([field('Email', 'west@example.test', type='email')]))
    assert guard.precheck_submit(evidence([field()]))['authorized']
    guard.observe(evidence([field()], record_id='R-other-002'))
    assert 'email' not in guard.draft_fields


def test_selected_contact_handle_must_match_unique_selected_option():
    guard = TaskGuard(); intended = plan(); intended['fields'] = [{'label': 'Contact', 'value': 'sam.west'}]
    guard.set_plan(intended, SOURCES)
    contact = field('Contact', 'c-west', tag='select', type='select-one', display_value='Sam Park · sam.west',
        options=[{'value': 'c-west', 'label': 'Sam Park · sam.west'}, {'value': 'c-east', 'label': 'Sam Park · sam.east'}])
    assert guard.precheck_submit(evidence([contact]))
    contact['value'] = 'c-east'; contact['display_value'] = 'Sam Park · sam.east'
    with pytest.raises(GuardError, match='differs'):
        guard.precheck_submit(evidence([contact]))


def test_full_item_name_matches_unique_visible_option_with_extra_stock_text():
    guard = TaskGuard(); intended = plan(); intended['fields'] = [{'label': 'Item', 'value': 'Blue notebook'}]
    guard.set_plan(intended, SOURCES)
    item = field('Item', 'blue', type='select-one', tag='select', display_value='Blue notebook · 12 available',
                 options=[{'value': 'blue', 'label': 'Blue notebook · 12 available'},
                          {'value': 'green', 'label': 'Green notebook · 5 available'}])
    assert guard.precheck_submit(evidence([item]))
    intended['fields'][0]['value'] = 'notebook'
    guard.set_plan(intended, SOURCES)
    with pytest.raises(GuardError, match='differs'):
        guard.precheck_submit(evidence([item]))


def test_ambiguous_exact_contact_display_name_is_not_a_unique_identity():
    guard = TaskGuard(); intended = plan(); intended['fields'] = [{'label': 'Contact', 'value': 'Sam Park'}]
    guard.set_plan(intended, SOURCES)
    contact = field('Contact', 'west', type='select-one', tag='select', display_value='Sam Park',
                    options=[{'value': 'west', 'label': 'Sam Park'}, {'value': 'east', 'label': 'Sam Park'}])
    with pytest.raises(GuardError, match='differs'):
        guard.precheck_submit(evidence([contact]))


def test_old_record_id_and_old_status_do_not_prove_an_update():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    before = evidence([field(value='3')], record_id='R-existing-001', notices=[notice('R-existing-001', 'updated')])
    guard.precheck_submit(before)
    assert guard.note_receipt(before, deepcopy(before)) is None
    with pytest.raises(GuardError, match='verified form'):
        guard.check_reply('jordan.planning', 'Updated R-existing-001 Blue notebook')


def test_update_requires_correct_editor_id_and_updated_receipt():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    with pytest.raises(GuardError, match='selected record'):
        guard.precheck_submit(evidence([field(value='3')], record_id='R-other-002'))
    before = evidence([field(value='3')], record_id='R-existing-001')
    guard.precheck_submit(before)
    assert guard.note_receipt(before, evidence([field(value='3')], record_id='R-existing-001', notices=[notice('R-existing-001', 'created')])) is None
    assert guard.note_receipt(before, evidence([field(value='3')], record_id='R-existing-001', notices=[notice('R-existing-001', 'updated')]))


def test_receipt_requires_authorized_submit_and_actual_matching_readback():
    guard = TaskGuard(); guard.set_plan(plan(), SOURCES)
    before = evidence(); after = evidence(record_id='R-new-001', notices=[notice()])
    assert guard.note_receipt(before, after) is None
    guard.precheck_submit(before)
    assert guard.note_receipt(before, evidence([field(value='99')], record_id='R-new-001', notices=[notice()])) is None
    assert guard.note_receipt(before, after)
    with pytest.raises(GuardError, match='confirmed commit'):
        guard.precheck_submit(after)


def test_observing_new_record_id_during_submission_poll_preserves_pending_write():
    guard = TaskGuard(); guard.set_plan(plan(), SOURCES)
    before = evidence(); guard.precheck_submit(before)
    after = evidence(record_id='R-new-001', notices=[notice()])
    guard.observe(after)
    assert guard.pending is not None
    assert guard.note_receipt(before, after)['record_id'] == 'R-new-001'


def test_failed_save_can_retry_and_delayed_receipt_can_confirm():
    guard = TaskGuard(); guard.set_plan(plan(), SOURCES)
    before = evidence(); guard.precheck_submit(before)
    error = evidence(); error['notifications'] = [{'kind': 'error', 'text': 'Could not save'}]
    assert guard.note_receipt(before, error) is None
    assert guard.precheck_submit(error)
    assert guard.note_receipt(error, evidence(record_id='R-new-001', notices=[notice()]))


def test_new_record_readback_can_prove_commit_only_with_all_planned_fields():
    guard = TaskGuard(); intended = plan(); intended['fields'].append({'label': 'Notes', 'value': 'West reception'})
    guard.set_plan(intended, SOURCES)
    before = evidence([field(), field('Notes', 'West reception', type='text', required=False)])
    guard.precheck_submit(before)
    after = deepcopy(before)
    after['records'] = [{'kind': 'request', 'id': 'R-new-001', 'fields': {'Quantity': '2'}}]
    assert guard.note_receipt(before, after) is None
    after['records'][0]['fields']['Notes'] = 'West reception'
    assert guard.note_receipt(before, after)['evidence'] == 'changed_record_readback'


def test_existing_correct_record_is_not_proof_of_a_new_update():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    before = evidence([field(value='3')], record_id='R-existing-001')
    before['records'] = [{'kind': 'request', 'id': 'R-existing-001', 'fields': {'Quantity': '3'}}]
    guard.precheck_submit(before)
    assert guard.note_receipt(before, deepcopy(before)) is None
    before['records'][0]['fields']['Quantity'] = '1'
    guard.precheck_submit(before)
    after = deepcopy(before); after['records'][0]['fields']['Quantity'] = '3'
    assert guard.note_receipt(before, after)['operation'] == 'updated'


@pytest.mark.parametrize('recipient,text', [
    ('jordan.planning', 'Saved R-new-001 Blue notebook'),
    ('sam.west', 'Saved R-new-001 notebook'),
    ('sam.west', 'Saved REQ-made-up-123 Blue notebook'),
    ('sam.west', 'Saved R-new-001 and REQ-made-up-123 Blue notebook'),
])
def test_wrong_recipient_short_name_and_fabricated_id_rejected(recipient, text):
    with pytest.raises(GuardError):
        ready_guard().check_reply(recipient, text)


def test_observed_delivery_finishes_task_and_blocks_paraphrased_repeats():
    guard = ready_guard(); text = 'Saved R-new-001 Blue notebook'
    before = evidence(); after = evidence(messages=[{'sender': 'You', 'outgoing': True, 'text': text}])
    assert guard.note_sent(before, after, text)
    assert guard.complete
    with pytest.raises(GuardError, match='confirmed reply'):
        guard.check_reply('sam.west', 'Your Blue notebook request R-new-001 has been saved.')
    with pytest.raises(GuardError, match='committed'):
        guard.set_plan(plan(), SOURCES)


def test_failed_send_and_thread_switch_do_not_consume_reply():
    guard = ready_guard(); text = 'Saved R-new-001 Blue notebook'; before = evidence()
    assert guard.note_sent(before, evidence(), text) is None
    assert not guard.complete
    assert guard.check_reply('sam.west', text)
    switched = evidence(handle='sam.west', messages=[{'sender': 'You', 'outgoing': True, 'text': text}])
    before['conversation']['handle'] = 'sam.east'
    assert guard.note_sent(before, switched, text) is None


def test_lookup_needs_no_mutation_but_still_binds_reply_recipient_and_tokens():
    intended = plan('lookup'); intended['fields'] = []
    guard = TaskGuard(); guard.set_plan(intended, SOURCES)
    assert guard.check_reply('sam.west', 'Blue notebook: 12 available')
    with pytest.raises(GuardError, match='not a record'):
        guard.precheck_submit(evidence())


def test_update_rejects_unplanned_change_observed_before_plan_exists():
    guard = TaskGuard()
    original = evidence([field(value='1'), field('Email', 'original@example.test', type='email')],
                        record_id='R-existing-001')
    guard.observe(original)
    guard.set_plan(plan('update_request'), SOURCES)
    changed = evidence([field(value='3'), field('Email', 'other@example.test', type='email')],
                       record_id='R-existing-001')
    with pytest.raises(GuardError, match='Unplanned field changed: Email'):
        guard.precheck_submit(changed)
    assert guard.pending is None


def test_update_preserves_exact_unplanned_values_not_just_normalized_text():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    guard.observe(evidence([field(value='1'), field('Notes', 'Leave at West', type='text')],
                           record_id='R-existing-001'))
    with pytest.raises(GuardError, match='Unplanned field changed: Notes'):
        guard.precheck_submit(evidence([field(value='3'), field('Notes', 'leave at west ', type='text')],
                                      record_id='R-existing-001'))


def test_update_allows_planned_changes_and_unchanged_fields_across_wizard_pages():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field(value='1')], record_id='R-existing-001'))
    assert guard.precheck_submit(evidence([field(value='3')], record_id='R-existing-001'))['authorized']
    assert guard.pending['fields']['email']['value'] == 'original@example.test'


def test_update_rejects_unplanned_change_on_a_previous_wizard_page():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field('Email', 'other@example.test', type='email')], record_id='R-existing-001'))
    with pytest.raises(GuardError, match='Unplanned field changed: Email'):
        guard.precheck_submit(evidence([field(value='3')], record_id='R-existing-001'))


def test_revising_same_record_plan_retains_draft_and_first_observed_originals():
    guard = TaskGuard(); intended = plan('update_request')
    intended['fields'].append({'label': 'Email', 'value': 'new@example.test'})
    guard.set_plan(intended, SOURCES)
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field('Email', 'new@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field(value='1')], record_id='R-existing-001'))
    guard.set_plan(intended, SOURCES)
    assert guard.precheck_submit(evidence([field(value='3')], record_id='R-existing-001'))['authorized']
    # Removing an edit from the plan must not silently make its draft value the original.
    guard.set_plan(plan('update_request'), SOURCES)
    assert guard.pending is None
    with pytest.raises(GuardError, match='Unplanned field changed: Email'):
        guard.precheck_submit(evidence([field(value='3')], record_id='R-existing-001'))


def test_record_switch_keeps_separate_originals_and_discards_other_draft_pages():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    guard.observe(evidence([field('Email', 'first@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field('Email', 'second@example.test', type='email'), field('Notes', 'Other record', type='text')],
                           record_id='R-other-002'))
    guard.observe(evidence([field('Email', 'first@example.test', type='email')], record_id='R-existing-001'))
    assert 'notes' not in guard.draft_fields
    assert guard.precheck_submit(evidence([field(value='3')], record_id='R-existing-001'))['authorized']
    with pytest.raises(GuardError, match='Unplanned field changed: Email'):
        guard.precheck_submit(evidence([field(value='3'), field('Email', 'second@example.test', type='email')],
                                      record_id='R-existing-001'))


def test_reset_and_clear_plan_cannot_rebase_an_existing_record_on_modified_values():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    guard.reset_draft()
    guard.observe(evidence([field('Email', '', type='email')]))
    guard.clear_plan()
    assert guard.plan is None and not guard.draft_fields and guard.pending is None
    guard.set_plan(plan('update_request'), SOURCES)
    with pytest.raises(GuardError, match='Unplanned field changed: Email'):
        guard.precheck_submit(evidence([field(value='3'), field('Email', 'other@example.test', type='email')],
                                      record_id='R-existing-001'))


def test_clear_plan_rejects_an_already_committed_or_sent_task():
    with pytest.raises(GuardError, match='committed'):
        ready_guard().clear_plan()
    intended = plan('lookup'); intended['fields'] = []
    guard = TaskGuard(); guard.set_plan(intended, SOURCES)
    text = 'Blue notebook: 12 available'
    guard.note_sent(evidence(), evidence(messages=[{'sender': 'You', 'outgoing': True, 'text': text}]), text)
    with pytest.raises(GuardError, match='committed'):
        guard.clear_plan()


def test_baseline_checkpoint_roundtrip_preserves_originals_without_commit_authority():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    guard.observe(evidence([field(value='1'), field('Email', 'original@example.test', type='email')],
                           record_id='R-existing-001'))
    before = evidence([field(value='3'), field('Email', 'original@example.test', type='email')], record_id='R-existing-001')
    guard.precheck_submit(before)
    assert guard.note_receipt(before, evidence([field(value='3')], record_id='R-existing-001',
                                              notices=[notice('R-existing-001', 'updated')]))
    restored = TaskGuard()
    restored.restore_baselines(json.loads(json.dumps(guard.export_baselines())))
    assert restored.plan is None and restored.pending is None and restored.receipt is None
    assert restored.sent is None and not restored.complete and not restored.draft_fields
    restored.set_plan(plan('update_request'), SOURCES)
    with pytest.raises(GuardError, match='Unplanned field changed: Email'):
        restored.precheck_submit(evidence([field(value='3'), field('Email', 'other@example.test', type='email')],
                                         record_id='R-existing-001'))


def test_baseline_restore_is_atomic_and_rejects_conflicting_originals():
    guard = TaskGuard()
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    original = guard.export_baselines()
    replacement = deepcopy(original)
    replacement['records']['R-existing-001']['email']['value'] = 'other@example.test'
    replacement['records']['R-new-002'] = {'email': {'label': 'Email', 'value': 'new@example.test'}}
    with pytest.raises(GuardError, match='Conflicting'):
        guard.restore_baselines(replacement)
    assert guard.export_baselines() == original


def test_clear_plan_requires_reobserving_original_fields_on_other_wizard_pages():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field('Email', 'other@example.test', type='email')], record_id='R-existing-001'))
    guard.clear_plan(); guard.set_plan(plan('update_request'), SOURCES)
    with pytest.raises(GuardError, match='Unobserved original field: Email'):
        guard.precheck_submit(evidence([field(value='3')], record_id='R-existing-001'))
    # The human/model can recover by restoring the original and observing it.
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    assert guard.precheck_submit(evidence([field(value='3')], record_id='R-existing-001'))['authorized']


def test_new_record_plan_uses_its_own_original_values():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    guard.observe(evidence([field('Email', 'first@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field('Email', 'second@example.test', type='email')], record_id='R-other-002'))
    sources = deepcopy(SOURCES)
    second = plan('update_request')
    second['source_quote'] = second['source_quote'].replace('R-existing-001', 'R-other-002')
    second['record_id'] = 'R-other-002'
    sources['jordan.planning']['messages'].append({'sender': 'Jordan', 'text': second['source_quote']})
    guard.set_plan(second, sources)
    assert not guard.draft_fields
    assert guard.precheck_submit(evidence([field(value='3'), field('Email', 'second@example.test', type='email')],
                                         record_id='R-other-002'))['authorized']
    with pytest.raises(GuardError, match='Unplanned field changed: Email'):
        guard.precheck_submit(evidence([field(value='3'), field('Email', 'first@example.test', type='email')],
                                      record_id='R-other-002'))


def test_unplanned_select_preserves_native_value_when_display_text_changes():
    guard = TaskGuard(); guard.set_plan(plan('update_request'), SOURCES)
    item = field('Item', 'blue', type='select-one', display_value='Blue notebook - 12 left')
    guard.observe(evidence([item], record_id='R-existing-001'))
    item['display_value'] = 'Blue notebook - 11 left'
    assert guard.precheck_submit(evidence([field(value='3'), item], record_id='R-existing-001'))['authorized']
    item['value'] = 'green'
    with pytest.raises(GuardError, match='Unplanned field changed: Item'):
        guard.precheck_submit(evidence([field(value='3'), item], record_id='R-existing-001'))


def test_create_plan_revision_keeps_earlier_wizard_pages_without_existing_baseline():
    guard = TaskGuard(); intended = plan()
    intended['fields'].append({'label': 'Email', 'value': 'west@example.test'})
    guard.set_plan(intended, SOURCES)
    guard.observe(evidence([field('Email', 'west@example.test', type='email')]))
    guard.set_plan(intended, SOURCES)
    assert guard.precheck_submit(evidence())['authorized']
    assert guard.export_baselines()['records'] == {}


@pytest.mark.parametrize('state', [
    {},
    {'version': 2, 'records': {}},
    {'version': True, 'records': {}},
    {'version': 1, 'records': {'': {}}},
    {'version': 1, 'records': {'R-existing-001': {'Email': {'label': 'Email', 'value': 'x'}}}},
    {'version': 1, 'records': {'R-existing-001': {'email': {'label': 'Email', 'value': {'nested': 'x'}}}}},
    {'version': 1, 'records': {}, 'receipt': {'record_id': 'R-existing-001'}},
])
def test_baseline_restore_rejects_invalid_shape_and_commit_authority(state):
    guard = TaskGuard()
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    original = guard.export_baselines()
    with pytest.raises(GuardError, match='Invalid'):
        guard.restore_baselines(state)
    assert guard.export_baselines() == original


def intake_wizard_trace():
    """Public UI values from memory-retrieval-20261102-02 intake steps 6-16.

    Page one was filled and observed before intent/plan on page two. Reproduce
    its rendered controls locally, without depending on saved grader results.
    """
    quote = ('Please create a request for 2 Steel water bottle units for me, Riley Chen. '
             'Email: riley.chen@example.test. Deliver to 14 Cedar Lane, Maple City by 2027-01-15. '
             'Priority: Normal. Status: Open. Notes: Ring the blue doorbell. '
             'After saving, reply here with the request ID and item name.')
    page_one = [field('Customer name', 'Riley Chen', type='text'),
                field('Contact', 'c-riley', type='select-one'),
                field('Delivery address', '14 Cedar Lane, Maple City', type='text'),
                field('Email', 'riley.chen@example.test', type='email')]
    page_two = [field('Due date', '2027-01-15', type='date'),
                field('Status', 'Open', type='select-one'),
                field('Priority', 'Normal', type='select-one'),
                field('Item', 'water-bottle', type='select-one'),
                field('Notes', 'Ring the blue doorbell', type='textarea', required=False), field(value='2')]
    intended = {'operation': 'create_request', 'source_handle': 'riley.delivery',
                'source_quote': quote, 'recipient_handle': 'riley.delivery',
                'fields': [{'label': f['label'], 'value': f['value']} for f in page_one + page_two],
                'reply_tokens': ['Steel water bottle']}
    sources = {'riley.delivery': {'name': 'Riley Chen', 'messages': [{'sender': 'Riley Chen', 'text': quote}]}}
    return intended, sources, evidence(page_one), evidence(page_two)


def test_first_plan_on_wizard_page_two_retains_actual_observed_page_one_values():
    intended, sources, first, second = intake_wizard_trace()
    guard = TaskGuard()
    empty_first = deepcopy(first)
    for f in empty_first['forms'][0]['fields']:
        f.update(value='', valid=False)
    guard.observe(empty_first)
    guard.observe(first)
    empty_second = deepcopy(second)
    for f in empty_second['forms'][0]['fields']:
        if f['label'] not in ('Status', 'Priority'):
            f.update(value='', valid=not f['required'])
    guard.observe(empty_second)
    assert guard.plan is None
    guard.set_plan(intended, sources)
    assert guard.precheck_submit(second)['authorized']
    assert len(guard.pending['fields']) == 10
    assert guard.pending['fields']['email']['value'] == 'riley.chen@example.test'


def test_preplan_wizard_cache_uses_latest_actual_value_not_the_desired_plan():
    intended, sources, first, second = intake_wizard_trace()
    guard = TaskGuard(); guard.observe(first)
    changed = deepcopy(first)
    changed['forms'][0]['fields'][-1]['value'] = 'wrong@example.test'
    guard.observe(changed); guard.observe(second)
    guard.set_plan(intended, sources)
    with pytest.raises(GuardError, match='Field differs from plan: Email'):
        guard.precheck_submit(second)
    assert guard.pending is None


def test_preplan_field_absent_from_observation_is_never_filled_from_plan():
    intended, sources, first, second = intake_wizard_trace()
    first['forms'][0]['fields'] = first['forms'][0]['fields'][:-1]
    guard = TaskGuard(); guard.observe(first); guard.observe(second)
    guard.set_plan(intended, sources)
    with pytest.raises(GuardError, match='Unobserved planned field: Email'):
        guard.precheck_submit(second)
    assert 'email' not in guard.draft_fields


@pytest.mark.parametrize('reset', ['reset_draft', 'clear_plan'])
def test_new_empty_id_draft_cannot_inherit_preplan_wizard_values(reset):
    intended, sources, first, second = intake_wizard_trace()
    guard = TaskGuard(); guard.observe(first); guard.observe(second)
    getattr(guard, reset)()  # New request/task reset, before its next UI observation.
    guard.observe(second)
    guard.set_plan(intended, sources)
    with pytest.raises(GuardError, match='Unobserved planned field: Email'):
        guard.precheck_submit(second)


def test_switching_form_kinds_with_same_empty_id_discards_the_other_draft():
    intended, sources, first, second = intake_wizard_trace()
    guard = TaskGuard(); guard.observe(first)
    appointment = {'forms': [{'key': 'appointment', 'record_id': '',
                              'fields': [field('Contact', 'c-riley', type='select-one')]}]}
    guard.observe(appointment)
    guard.observe(second)
    guard.set_plan(intended, sources)
    with pytest.raises(GuardError, match='Unobserved planned field: Contact'):
        guard.precheck_submit(second)


def test_nonprimary_forms_do_not_replace_observed_wizard_values():
    intended, sources, first, second = intake_wizard_trace()
    guard = TaskGuard(); guard.observe(first)
    guard.observe({'forms': [{'key': 'login', 'fields': [field('Email', 'unrelated@example.test', type='email')]}]})
    guard.observe({'forms': []})
    guard.observe(second); guard.set_plan(intended, sources)
    assert guard.precheck_submit(second)['authorized']
    assert guard.pending['fields']['email']['value'] == 'riley.chen@example.test'


def test_existing_record_originals_still_reject_preplan_edits_on_an_earlier_page():
    guard = TaskGuard()
    guard.observe(evidence([field('Email', 'original@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field('Email', 'changed@example.test', type='email')], record_id='R-existing-001'))
    second = evidence([field(value='3')], record_id='R-existing-001')
    guard.observe(second); guard.set_plan(plan('update_request'), SOURCES)
    with pytest.raises(GuardError, match='Unplanned field changed: Email'):
        guard.precheck_submit(second)


def test_preplan_record_switch_does_not_restore_stale_pages_when_switching_back():
    guard = TaskGuard()
    guard.observe(evidence([field('Email', 'first@example.test', type='email')], record_id='R-existing-001'))
    guard.observe(evidence([field('Email', 'second@example.test', type='email')], record_id='R-other-002'))
    second = evidence([field(value='3')], record_id='R-existing-001')
    guard.observe(second); guard.set_plan(plan('update_request'), SOURCES)
    with pytest.raises(GuardError, match='Unobserved original field: Email'):
        guard.precheck_submit(second)


def test_ambiguous_preplan_primary_forms_are_not_combined_into_a_draft():
    _, _, first, second = intake_wizard_trace()
    second['forms'][0]['key'] = 'appointment'
    guard = TaskGuard()
    with pytest.raises(GuardError, match='ambiguous'):
        guard.observe({'forms': first['forms'] + second['forms']})
    assert not guard.draft_fields


def selected_reply_guard(display='Blue notebook — Édition ② · 12 available'):
    guard = TaskGuard(); intended = plan()
    intended['fields'] = [{'label': 'Item', 'value': 'product-blue-17'},
                          {'label': 'Email', 'value': 'private@example.test'}]
    intended['reply_fields'] = ['Item']
    intended['reply_literals'] = ['2027-01-15']
    intended['reply_tokens'] = ['2027-01-15', 'product-blue-17']
    guard.set_plan(intended, SOURCES)
    item = field('Item', 'product-blue-17', tag='select', type='select-one', display_value=display,
                 options=[{'value': 'product-blue-17', 'label': display}])
    before = evidence([item, field('Email', 'private@example.test', type='email')])
    guard.precheck_submit(before)
    after = deepcopy(before)
    after['forms'][0]['record_id'] = 'R-new-001'
    after['receipts'] = [notice()]
    assert guard.note_receipt(before, after)
    return guard


def test_selected_reply_requires_actual_saved_select_display_not_only_native_id():
    display = 'Blue notebook — Édition ② · 12 available'
    guard = selected_reply_guard(display)
    assert guard.required_reply_values() == ['2027-01-15', display]
    with pytest.raises(GuardError, match='omits required facts'):
        guard.check_reply('sam.west', 'Saved R-new-001 product-blue-17 for 2027-01-15')
    assert guard.check_reply('sam.west', f'Saved R-new-001\n2027-01-15\n{display}')
    assert 'private@example.test' not in guard.required_reply_values()


def test_selected_reply_does_not_guess_display_from_options_when_it_was_not_observed():
    guard = selected_reply_guard('')
    assert guard.required_reply_values() == ['2027-01-15', 'product-blue-17']


def test_selected_reply_without_receipt_uses_planned_value_but_cannot_confirm_save():
    guard = TaskGuard(); intended = plan()
    intended.update(reply_fields=['Quantity'], reply_literals=[], reply_tokens=['2'])
    guard.set_plan(intended, SOURCES)
    assert guard.required_reply_values() == ['2']
    with pytest.raises(GuardError, match='verified form'):
        guard.check_reply('sam.west', 'Saved R-invented-1 for 2')


def test_selected_nonselect_reply_preserves_exact_model_value_and_deduplicates():
    text = 'Entrée côté cour\nKeep  two spaces'
    guard = TaskGuard(); intended = plan()
    intended['fields'] = [{'label': 'Notes', 'value': text}]
    intended.update(reply_fields=['Notes', 'Notes'], reply_literals=[text], reply_tokens=[text])
    guard.set_plan(intended, SOURCES)
    before = evidence([field('Notes', text, type='textarea', display_value='Unrelated presentation')])
    guard.precheck_submit(before)
    after = deepcopy(before); after['receipts'] = [notice()]
    assert guard.note_receipt(before, after)
    assert guard.required_reply_values() == [text]


def test_legacy_plan_required_reply_values_remain_its_original_reply_tokens():
    guard = TaskGuard(); intended = plan()
    intended['reply_fields'] = ['Quantity']
    guard.set_plan(intended, SOURCES)
    assert guard.required_reply_values() == ['Blue notebook']


@pytest.mark.parametrize('metadata', [
    {'reply_literals': '2027-01-15', 'reply_fields': ['Quantity']},
    {'reply_literals': [None], 'reply_fields': ['Quantity']},
    {'reply_literals': [], 'reply_fields': 'Quantity'},
    {'reply_literals': [], 'reply_fields': ['Email']},
    {'reply_literals': [], 'reply_fields': []},
])
def test_selected_reply_metadata_must_name_planned_fields_or_literal_values(metadata):
    guard = TaskGuard(); intended = {**plan(), **metadata}
    with pytest.raises(GuardError, match='reply|Reply'):
        guard.set_plan(intended, SOURCES)
    assert guard.plan is None
