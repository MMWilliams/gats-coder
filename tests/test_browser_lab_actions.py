"""Action contracts derived from repeated invalid raw-click benchmark failures.

Verification matrix: current enabled refs -> only matching action/target pairs;
form writes -> guarded submit, never click; chat input -> guarded send, never
type; select -> own unique observed options; missing views -> no impossible
tool branch; exact handles -> no name guessing; model plan schema -> unchanged.
The suite uses no model or grader. The actual local Ollama union grammar is
also exercised separately with a harmless synthetic fixture before launch.
"""
from copy import deepcopy

import pytest

from experiments.browser_lab.actions import (action_branch, action_choices, available_actions,
                                             branches_for, build_action_schema)


BASE = 'http://127.0.0.1:8877/arena'


def control(ref, label, tag='button', **extra):
    return {'ref': ref, 'label': label, 'tag': tag,
            'type': 'button' if tag == 'button' else 'text', 'disabled': False, **extra}


def base(actions):
    return {'type': 'object', 'properties': {
        'action': {'type': 'string', 'enum': actions},
        **{name: {'type': 'string'} for name in ('target', 'value', 'key', 'source', 'reason')},
        'source_id': {'type': 'integer', 'minimum': 1},
        'supersedes': {'type': 'integer', 'minimum': 1},
        'history': {'type': 'boolean'},
        'plan': {'type': 'object', 'properties': {'fields': {'type': 'object'}},
                 'required': ['fields'], 'additionalProperties': False},
        'intent': {'type': 'object', 'properties': {'operation': {'enum': ['create_request']}},
                   'required': ['operation'], 'additionalProperties': False}},
        'required': ['action'], 'additionalProperties': False}


def matches(schema, candidate):
    """Small independent evaluator for this contract's JSON-schema subset."""
    if 'oneOf' in schema:
        return sum(matches(branch, candidate) for branch in schema['oneOf']) == 1
    if 'enum' in schema and candidate not in schema['enum']:
        return False
    kind = schema.get('type')
    if kind == 'object':
        if not isinstance(candidate, dict):
            return False
        properties = schema.get('properties', {})
        if any(name not in candidate for name in schema.get('required', [])):
            return False
        if schema.get('additionalProperties') is False and set(candidate) - set(properties):
            return False
        return all(name not in properties or matches(properties[name], value) for name, value in candidate.items())
    if kind == 'string':
        return isinstance(candidate, str)
    if kind == 'integer':
        return type(candidate) is int and candidate >= schema.get('minimum', candidate)
    if kind == 'boolean':
        return isinstance(candidate, bool)
    return True


def test_write_refs_are_only_legal_for_guarded_submit_not_raw_click_or_type():
    nav = control('nav', 'Requests')
    save = control('save', 'Save changes', type='submit')
    next_page = control('next', 'Next', type='submit')
    back = control('back', 'Back', type='button')
    address = control('address', 'Delivery address', tag='input')
    disabled = control('old', 'Old save', type='submit', disabled=True)
    obs = {'url': BASE, 'controls': [nav, save, next_page, back, address, disabled]}
    ev = {'forms': [{'key': 'request', 'fields': [address], 'buttons': [save, next_page, back, disabled]}]}
    schema = build_action_schema(base(['click', 'type', 'submit', 'observe']), obs, ev)
    assert action_branch(schema, 'click')['properties']['target']['enum'] == ['nav', 'next', 'back']
    assert matches(schema, {'action': 'submit', 'target': 'save'})
    assert matches(schema, {'action': 'type', 'target': 'address', 'value': 'Exact address'})
    for decision in ({'action': 'click', 'target': 'save'}, {'action': 'click', 'target': 'address'},
                     {'action': 'type', 'target': 'save', 'value': 'x'}, {'action': 'submit', 'target': 'next'},
                     {'action': 'submit', 'target': 'old'}, {'action': 'submit'}):
        assert not matches(schema, decision)


def test_login_submit_remains_a_raw_click_and_password_can_only_be_typed():
    password = control('password', 'Password', 'input', type='password')
    sign_in = control('sign-in', 'Sign in', type='submit')
    schema = build_action_schema(base(['click', 'type', 'observe']),
        {'url': BASE, 'controls': [password, sign_in]},
        {'forms': [{'key': 'login', 'fields': [password], 'buttons': [sign_in]}]})
    assert matches(schema, {'action': 'click', 'target': 'sign-in'})
    assert matches(schema, {'action': 'type', 'target': 'password', 'value': 'practice'})
    assert not matches(schema, {'action': 'click', 'target': 'password'})


def chat_fixture(handle='sam.west'):
    composer = control('body', 'Reply body', 'textarea', type='textarea')
    send = control('post', 'Post reply', type='submit')
    west = control('west', 'Sam Park')
    east = control('east', 'Sam Park')
    observation = {'url': BASE, 'controls': [composer, send, west, east]}
    evidence = {'conversation': {'handle': handle, 'messages': [
        {'sender': 'Sam Park', 'text': 'An exact incoming fact.', 'outgoing': False}]},
        'forms': [{'key': 'chat', 'fields': [composer], 'buttons': [send]}],
        'threads': [{'handle': 'sam.west', 'name': 'Sam Park', 'ref': 'west'},
                    {'handle': 'sam.east', 'name': 'Sam Park', 'ref': 'east'}]}
    return observation, evidence


def test_chat_has_no_raw_input_or_submit_path_and_send_binds_open_exact_handle():
    obs, ev = chat_fixture()
    schema = build_action_schema(base(['click', 'type', 'submit', 'send', 'send_result', 'open_chat']), obs, ev,
                                 recipient_handle='sam.west')
    assert 'type' not in available_actions(schema) and 'submit' not in available_actions(schema)
    assert matches(schema, {'action': 'send', 'target': 'sam.west', 'value': 'Exact reply'})
    assert matches(schema, {'action': 'send_result', 'target': 'sam.west'})
    assert matches(schema, {'action': 'open_chat', 'target': 'sam.east'})
    for decision in ({'action': 'click', 'target': 'post'}, {'action': 'type', 'target': 'body', 'value': 'claim'},
                     {'action': 'send', 'target': 'sam.east', 'value': 'wrong'},
                     {'action': 'send_result', 'target': 'Sam Park'},
                     {'action': 'send_result', 'target': 'sam.west', 'value': 'unrelated value'}):
        assert not matches(schema, decision)


def test_send_is_not_available_in_wrong_chat_or_without_a_composer():
    obs, ev = chat_fixture('sam.east')
    schema = build_action_schema(base(['observe', 'send_result', 'open_chat']), obs, ev,
                                 recipient_handle='sam.west')
    assert 'send_result' not in available_actions(schema) and 'open_chat' in available_actions(schema)
    schema = build_action_schema(base(['observe', 'send']), {'controls': []},
                                 {'conversation': {'handle': 'sam.west'}, 'forms': []})
    assert available_actions(schema) == ['observe']


def test_select_binds_its_own_options_and_excludes_ambiguous_or_disabled_labels():
    contact = control('contact', 'Contact', 'select', type='select-one', options=[
        {'value': 'west', 'label': 'Sam Park'}, {'value': 'east', 'label': 'Sam Park'},
        {'value': 'disabled', 'label': 'Gone', 'disabled': True}])
    item = control('item', 'Item', 'select', type='select-one', options=[{'value': 'book', 'label': 'Blue notebook'}])
    schema = build_action_schema(base(['select', 'observe']), {'controls': [contact, item]}, {'forms': []})
    assert len(branches_for(schema, 'select')) == 2
    for target, value in [('contact', 'west'), ('contact', 'east'), ('item', 'book'), ('item', 'Blue notebook')]:
        assert matches(schema, {'action': 'select', 'target': target, 'value': value})
    for target, value in [('contact', 'book'), ('item', 'west'), ('contact', 'Sam Park'), ('contact', 'Gone')]:
        assert not matches(schema, {'action': 'select', 'target': target, 'value': value})
    choices = action_choices(schema)
    assert choices[0] == {'action': 'select', 'required_arguments': ['target', 'value'],
                          'allowed_targets': ['contact'], 'allowed_values': ['west', 'east']}
    assert choices[1]['allowed_targets'] == ['item']
    assert choices[1]['allowed_values'] == ['book', 'Blue notebook']
    assert choices[-1] == {'action': 'observe', 'required_arguments': []}


def test_absent_views_remove_impossible_tools_without_an_empty_enum():
    schema = build_action_schema(base(['observe', 'click', 'type', 'select', 'submit', 'open_chat',
        'scan_chats', 'read_catalog', 'fill_plan', 'remember']), {'controls': []}, {'forms': []})
    assert schema == {'oneOf': [{'type': 'object', 'properties': {
        'action': {'type': 'string', 'enum': ['observe']}, 'reason': {'type': 'string'}},
        'required': ['action'], 'additionalProperties': False}]}
    with pytest.raises(ValueError, match='No legal action'):
        build_action_schema(base(['submit']), {'controls': []}, {'forms': []})


def test_recall_keeps_previous_exact_handles_but_remember_is_active_incoming_only():
    obs, ev = chat_fixture()
    schema = build_action_schema(base(['remember', 'recall', 'read_source']), obs, ev,
                                 observed_handles=['prior.handle'])
    assert matches(schema, {'action': 'recall', 'target': 'prior.handle', 'value': 'address', 'history': True})
    assert matches(schema, {'action': 'read_source', 'target': 'sam.west', 'source_id': 8})
    remembered = {'action': 'remember', 'target': 'sam.west', 'key': 'address',
                  'value': 'Exact value', 'source': 'Exact value from source', 'source_id': 8}
    assert matches(schema, remembered)
    assert not matches(schema, {**remembered, 'target': 'sam.east'})
    assert not matches(schema, {key: value for key, value in remembered.items() if key != 'source_id'})
    ev['conversation']['messages'] = [{'sender': 'You', 'text': 'Saved invented ID', 'outgoing': True}]
    schema = build_action_schema(base(['remember', 'observe']), obs, ev)
    assert 'remember' not in available_actions(schema)


def test_caller_phase_and_model_authored_plan_schema_are_preserved_without_mutation():
    original = base(['intent', 'plan', 'observe'])
    copied = deepcopy(original)
    schema = build_action_schema(original, {'controls': []}, {'forms': []})
    assert original == copied
    assert available_actions(schema) == ['intent', 'plan', 'observe']
    assert action_branch(schema, 'plan')['properties']['plan'] == original['properties']['plan']
    assert matches(schema, {'action': 'plan', 'plan': {'fields': {'Item': 'Model value'}}})
    assert not matches(schema, {'action': 'plan', 'intent': {'operation': 'create_request'}})
    assert not matches(schema, {'action': 'submit', 'target': 'made-up'})


def test_model_context_summary_exposes_field_meaning_without_inventing_values():
    source = base(['plan', 'intent'])
    source['properties']['plan'] = {'type': 'object', 'properties': {
        'fields': {'type': 'object', 'properties': {
            'Notes': {'type': 'string', 'description': 'Only the delivery preference; omit surrounding contact details.'},
            'Email': {'type': 'string', 'description': 'Only the exact email address.'}}, 'required': ['Notes', 'Email']},
        'reply_fields': {'type': 'array', 'minItems': 1, 'items': {'type': 'string', 'enum': ['Notes', 'Email']}}},
        'required': ['fields', 'reply_fields']}
    schema = build_action_schema(source, {'controls': []}, {'forms': []})
    summary = action_choices(schema)
    contract = summary[0]['plan_contract']
    assert contract['required_arguments'] == ['fields', 'reply_fields']
    assert contract['fields'][0] == {'label': 'Notes', 'required': True,
        'description': 'Only the delivery preference; omit surrounding contact details.'}
    assert contract['reply_fields'] == {'minimum_items': 1, 'allowed_values': ['Notes', 'Email']}
    assert summary[1]['intent_contract']['operations'] == ['create_request']
    # Summary copies its lists; changing UI context cannot mutate the grammar.
    contract['reply_fields']['allowed_values'].append('Invented')
    assert action_branch(schema, 'plan')['properties']['plan']['properties']['reply_fields']['items']['enum'] == ['Notes', 'Email']


def test_click_excludes_text_controls_offsite_links_and_post_save_field_clicks():
    controls = [control('input', 'Address', 'input'), control('check', 'Confirmed', 'input', type='checkbox'),
                control('local', 'Home', 'a', href=BASE+'?seed=1'),
                control('external', 'Outside', 'a', href='https://example.test/arena'),
                control('disabled', 'Disabled', disabled=True)]
    obs = {'url': BASE+'?seed=2', 'controls': controls}
    before = build_action_schema(base(['click', 'observe']), obs, {'forms': []})
    assert action_branch(before, 'click')['properties']['target']['enum'] == ['check', 'local']
    after = build_action_schema(base(['click', 'observe']), obs, {'forms': []}, allow_field_clicks=False)
    assert action_branch(after, 'click')['properties']['target']['enum'] == ['local']


def test_scan_catalog_and_fill_are_present_only_in_the_observed_matching_view():
    obs, ev = chat_fixture()
    schema = build_action_schema(base(['observe', 'scan_chats', 'read_catalog', 'fill_plan']), obs, ev)
    assert available_actions(schema) == ['observe', 'scan_chats']
    schema = build_action_schema(base(['observe', 'scan_chats', 'read_catalog', 'fill_plan']), {'controls': []},
                                 {'catalog': [{'name': 'Visible book'}], 'forms': [{'key': 'request'}]})
    assert available_actions(schema) == ['observe', 'read_catalog', 'fill_plan']
