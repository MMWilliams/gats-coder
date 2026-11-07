"""Disjoint browser action contracts derived only from the current UI.

This is a grammar boundary, not task planning: the caller selects the allowed
phase/tools and supplies its model-authored plan schema. Each branch then binds
an action to legal observed targets and its own required arguments. Runtime
recipient, source, save and delivery checks remain authoritative.
"""
from __future__ import annotations

from copy import deepcopy
import re


def _norm(value):
    return ' '.join(str(value).split()).casefold().rstrip('*').strip()


def _distinct(values):
    return list(dict.fromkeys(value for value in values if isinstance(value, str) and value))


def branches_for(schema, action):
    """Return all disjoint branches for an action (select can have one/control)."""
    return [branch for branch in schema.get('oneOf', [])
            if action in branch.get('properties', {}).get('action', {}).get('enum', [])]


def action_branch(schema, action):
    """Inspect a single-branch action such as plan, intent, type or submit."""
    branches = branches_for(schema, action)
    if len(branches) != 1:
        raise ValueError(f'Expected one schema branch for {action}; found {len(branches)}')
    return branches[0]


def available_actions(schema):
    return _distinct(action for branch in schema.get('oneOf', [])
                     for action in branch.get('properties', {}).get('action', {}).get('enum', []))


def action_choices(schema):
    """Compact target contract for model context before it chooses an action.

    Grammar constraints are applied while generating an answer, so the model
    should also see which targets belong to each action before it commits to
    the action token. Select choices retain their target/value association.
    """
    choices = []
    for branch in schema.get('oneOf', []):
        properties = branch.get('properties', {})
        for action in properties.get('action', {}).get('enum', []):
            choice = {'action': action, 'required_arguments': [
                name for name in branch.get('required', []) if name != 'action']}
            if 'target' in properties:
                choice['allowed_targets'] = list(properties['target']['enum'])
            if 'enum' in properties.get('value', {}):
                choice['allowed_values'] = list(properties['value']['enum'])
            optional = [name for name in properties if name not in
                        ('action', 'reason', *branch.get('required', []))]
            if optional:
                choice['optional_arguments'] = optional
            if action == 'plan':
                plan = properties.get('plan', {})
                plan_properties = plan.get('properties', {})
                fields = plan_properties.get('fields', {})
                contract = {'required_arguments': list(plan.get('required', [])), 'fields': []}
                for label, field in fields.get('properties', {}).items():
                    entry = {'label': label, 'required': label in fields.get('required', [])}
                    for key in ('description', 'pattern'):
                        if field.get(key):
                            entry[key] = field[key]
                    contract['fields'].append(entry)
                for name in ('reply_fields', 'reply_tokens'):
                    argument = plan_properties.get(name)
                    if argument:
                        details = {}
                        if argument.get('description'):
                            details['description'] = argument['description']
                        if 'minItems' in argument:
                            details['minimum_items'] = argument['minItems']
                        if 'enum' in argument.get('items', {}):
                            details['allowed_values'] = list(argument['items']['enum'])
                        contract[name] = details
                choice['plan_contract'] = contract
            if action == 'intent':
                intent = properties.get('intent', {})
                choice['intent_contract'] = {
                    'required_arguments': list(intent.get('required', [])),
                    'operations': list(intent.get('properties', {}).get('operation', {}).get('enum', []))}
            choices.append(choice)
    return choices


def _option_values(control):
    # The runtime accepts native values or unique displayed labels. Do not offer
    # a shared label (e.g. two contacts called Sam Park) as an executable value.
    options = [option for option in control.get('options', []) if not option.get('disabled')]
    values = _distinct(str(option.get(key, '')) for option in options for key in ('value', 'label'))
    return [value for value in values if sum(_norm(value) in
            (_norm(option.get('value', '')), _norm(option.get('label', '')))
            for option in options) == 1]


def build_action_schema(base_schema, observation, evidence, *, observed_handles=(),
                        recipient_handle=None, allow_field_clicks=True):
    """Build an Ollama-compatible root oneOf from the caller's phase schema.

    ``observed_handles`` includes previously read exact handles so recall can
    work after navigating away. ``recipient_handle`` may be the accepted plan's
    destination: it suppresses Send until that conversation is actually open,
    without choosing a destination. All fields come from observed controls;
    no private state, task kind, answer or guessed selector is used.
    """
    common = base_schema.get('properties', {})
    permitted = common.get('action', {}).get('enum', [])
    controls = [control for control in observation.get('controls', [])
                if control.get('ref') and not control.get('disabled')]
    enabled_refs = {control['ref'] for control in controls}
    forms = evidence.get('forms', [])
    work_forms = [form for form in forms if form.get('key') in ('request', 'appointment')]
    chat_forms = [form for form in forms if form.get('key') == 'chat']
    chat_fields = {field.get('ref') for form in chat_forms for field in form.get('fields', [])}
    guarded_submits = {button.get('ref') for form in forms
                       if form.get('key') in ('request', 'appointment', 'chat')
                       for button in form.get('buttons', []) if button.get('type') == 'submit'
                       and _norm(button.get('label', '')) not in ('next', 'back')}
    work_submits = [] if len(work_forms) != 1 else _distinct(
        button.get('ref') for button in work_forms[0].get('buttons', [])
        if button.get('type') == 'submit' and button.get('ref') in enabled_refs
        and _norm(button.get('label', '')) not in ('next', 'back'))
    page_url = re.split(r'[?#]', observation.get('url', ''))[0]
    click_targets = []
    for control in controls:
        label = _norm(control.get('label', ''))
        if control['ref'] in guarded_submits or label.startswith(('send message', 'submit request', 'book appointment')):
            continue
        if control.get('tag') not in ('button', 'a') and control.get('type') not in ('checkbox', 'radio', 'submit', 'button'):
            continue
        if not allow_field_clicks and control.get('type') in ('checkbox', 'radio'):
            continue
        if control.get('href') and re.split(r'[?#]', control['href'])[0] != page_url:
            continue
        click_targets.append(control['ref'])
    text_types = {'', 'text', 'password', 'email', 'search', 'tel', 'url', 'number',
                  'date', 'time', 'datetime-local', 'month', 'week'}
    type_targets = [control['ref'] for control in controls
                    if (control.get('tag') == 'textarea' or
                        control.get('tag') == 'input' and control.get('type', '') in text_types)
                    and control['ref'] not in chat_fields and _norm(control.get('label', '')) != 'message']
    threads = [thread for thread in evidence.get('threads', []) if thread.get('ref') in enabled_refs]
    visible_handles = _distinct(thread.get('handle') for thread in threads)
    handles = _distinct([*observed_handles, *visible_handles])
    conversation = evidence.get('conversation') or {}
    active = conversation.get('handle')
    if active and active not in handles:
        handles.append(active)
    can_send = bool(active and len(chat_forms) == 1 and chat_fields & enabled_refs and
                    any(button.get('ref') in enabled_refs and button.get('type') == 'submit'
                        for button in chat_forms[0].get('buttons', [])) and
                    (recipient_handle is None or recipient_handle == active))
    incoming = [message for message in conversation.get('messages', [])
                if not message.get('outgoing') and _norm(message.get('sender', '')) not in ('you', 'ledger', 'assistant')]
    branches = []

    def branch(action, names=(), required=(), targets=None, overrides=None):
        properties = {'action': {'type': 'string', 'enum': [action]}}
        for name in names:
            if name not in common:
                raise ValueError(f'Missing argument schema for {action}.{name}')
            properties[name] = deepcopy(common[name])
        if targets is not None:
            targets = _distinct(targets)
            if not targets:
                return
            properties['target'] = {'type': 'string', 'enum': targets}
        if 'reason' in common:
            properties['reason'] = deepcopy(common['reason'])
        for name, value in (overrides or {}).items():
            properties[name] = deepcopy(value)
        branches.append({'type': 'object', 'properties': properties,
                         'required': ['action', *required], 'additionalProperties': False})

    for action in _distinct(permitted):
        if action == 'click':
            branch(action, required=('target',), targets=click_targets)
        elif action == 'type':
            branch(action, ('value',), ('target', 'value'), type_targets)
        elif action == 'select':
            for control in controls:
                if control.get('tag') == 'select' and control['ref'] not in chat_fields:
                    values = _option_values(control)
                    if values:
                        branch(action, required=('target', 'value'), targets=[control['ref']],
                               overrides={'value': {'type': 'string', 'enum': values}})
        elif action == 'submit':
            branch(action, required=('target',), targets=work_submits)
        elif action == 'open_chat':
            branch(action, required=('target',), targets=visible_handles)
        elif action in ('send', 'send_result'):
            if can_send:
                branch(action, ('value',) if action == 'send' else (),
                       ('target', 'value') if action == 'send' else ('target',), [active])
        elif action == 'remember':
            if active and incoming:
                branch(action, ('key', 'value', 'source', 'source_id', 'supersedes'),
                       ('target', 'key', 'value', 'source', 'source_id'), [active])
        elif action == 'recall':
            branch(action, ('value', 'history'), ('target',), handles)
        elif action == 'read_source':
            branch(action, ('source_id',), ('target', 'source_id'), handles)
        elif action in ('plan', 'intent'):
            branch(action, (action,), (action,))
        elif action == 'scan_chats':
            if threads:
                branch(action)
        elif action == 'read_catalog':
            if evidence.get('catalog'):
                branch(action)
        elif action == 'fill_plan':
            if len(work_forms) == 1:
                branch(action)
        elif action in ('observe', 'done'):
            branch(action)
        else:
            raise ValueError('Unsupported browser action schema: ' + str(action))
    if not branches:
        raise ValueError('No legal action is available for the observed UI')
    # Keep root purely a union. A broad root properties/target enum can cause
    # schema-to-grammar implementations to compile only the broad object.
    return {'oneOf': branches}
