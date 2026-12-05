"""Source-bound task intent and UI-only commit/reply guards.

These guards reject inconsistent actions. They do not select values, navigate,
write browser state, call a task API, or consult the independent grader.
"""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation
import re

from .evidence import new_outgoing, new_receipts


class GuardError(ValueError):
    """The proposed action lacks the evidence required for this task."""


def _norm(value):
    return ' '.join(str(value if value is not None else '').split()).casefold()


def _label(value):
    return _norm(value).rstrip(' *')


def _kind(operation):
    return 'appointment' if operation == 'appointment' else 'request'


def _scalar(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise GuardError('Plan values must be text or numbers')
    return str(value)


def _field_matches(expected, field):
    expected = _norm(expected)
    actual = _norm(field.get('value', ''))
    display = _norm(field.get('display_value', ''))
    if expected == actual:
        return True
    if field.get('tag') == 'select' or field.get('type', '').startswith('select'):
        # Display labels can add stock counts or handles to the source name.
        # Accept a partial label only when it identifies exactly one observed
        # option, never merely because it occurs in the selected display text.
        candidates = [o for o in field.get('options', []) if not o.get('disabled') and (
            _norm(o.get('value')) == expected or
            re.search(r'(?<![\w.-])' + re.escape(expected) + r'(?![\w.-])', _norm(o.get('label', ''))))]
        return len(candidates) == 1 and _norm(candidates[0].get('value')) == actual
    if expected == display:
        return True
    if field.get('type') == 'number':
        try:
            return Decimal(expected).is_finite() and Decimal(actual).is_finite() and Decimal(expected) == Decimal(actual)
        except InvalidOperation:
            return False
    return False


def _record_fields(record):
    """Only fields explicitly rendered in a record card/table are eligible."""
    result = {}
    fields = record.get('fields', {})
    if isinstance(fields, dict):
        for label, value in fields.items():
            result[_label(label)] = {'label': label, 'value': value, 'display_value': value}
    elif isinstance(fields, list):
        for field in fields:
            if isinstance(field, dict) and field.get('label'):
                result[_label(field['label'])] = field
    for field in record.get('details', []):
        label = field.get('label', '')
        if label:
            result.setdefault(_label(label), {'label': label, 'value': field.get('value', '')})
    return result


class TaskGuard:
    def __init__(self):
        self.plan = None
        self.draft_fields = {}
        self.draft_record_id = None
        self._draft_kind = None
        self._draft_seen = False
        self.pending = None
        self.receipt = None
        self.sent = None
        self.complete = False
        # Original native control values, scoped to this task and record ID.
        # Capture before there is a plan: reading an existing editor must not
        # let a later plan or reset redefine an already observed original.
        self._record_baselines = {}

    def set_plan(self, plan, sources):
        if self.receipt or self.sent:
            raise GuardError('A committed task cannot be replaced or amended')
        if not isinstance(plan, dict):
            raise GuardError('Plan must be an object')
        operation = plan.get('operation')
        if operation not in ('create_request', 'update_request', 'appointment', 'lookup'):
            raise GuardError('Unsupported task operation')
        handle = plan.get('source_handle', '')
        quote = plan.get('source_quote', '')
        recipient = plan.get('recipient_handle', '')
        if not all(isinstance(v, str) and v.strip() for v in (handle, quote, recipient)):
            raise GuardError('Plan requires source handle, incoming quote and recipient handle')
        source = sources.get(handle, {}) if isinstance(sources, dict) else {}
        incoming = [m.get('text', '') for m in source.get('messages', [])
                    if not m.get('outgoing') and _norm(m.get('sender')) not in ('you', 'ledger', 'assistant')]
        if not any(quote in text for text in incoming):
            raise GuardError('Task quote must come from an observed incoming message in its source conversation')
        if recipient != handle and not re.search(r'(?<![\w.-])' + re.escape(recipient) + r'(?![\w.-])', quote):
            raise GuardError('A different recipient needs an explicit handle in the source instruction')
        fields = plan.get('fields', [])
        if not isinstance(fields, list) or (operation != 'lookup' and not fields):
            raise GuardError('Mutation plan requires named intended field values')
        seen = set()
        normalized_fields = []
        for field in fields:
            if not isinstance(field, dict) or not isinstance(field.get('label'), str) or not _label(field['label']):
                raise GuardError('Each planned field requires a label')
            key = _label(field['label'])
            if key in seen:
                raise GuardError('Planned field labels must be unique')
            seen.add(key)
            normalized_fields.append({'label': field['label'], 'value': _scalar(field.get('value'))})
        tokens = plan.get('reply_tokens', [])
        if not isinstance(tokens, list) or not tokens or not all(isinstance(t, str) and t.strip() for t in tokens):
            raise GuardError('Plan requires the facts that must appear in its reply')
        if 'reply_literals' in plan:
            literals = plan['reply_literals']
            selected = plan.get('reply_fields', [])
            if not isinstance(literals, list) or not all(isinstance(t, str) and t.strip() for t in literals):
                raise GuardError('Reply literals must be exact nonempty text values')
            if (not isinstance(selected, list)
                    or any(not isinstance(label, str) or _label(label) not in seen for label in selected)):
                raise GuardError('Each reply field must name a field in the accepted plan')
            if not literals and not selected:
                raise GuardError('Plan requires selected reply fields or literal reply values')
        record_id = plan.get('record_id') or ''
        if operation == 'update_request' and (not isinstance(record_id, str) or not record_id or record_id not in quote):
            raise GuardError('An update requires the existing record ID from its source instruction')
        same_editor = self.plan and (self.plan['operation'], self.plan['record_id']) == (operation, record_id)
        observed_editor = (self._draft_kind, self.draft_record_id)
        keep_observed = (self._draft_seen and operation != 'lookup'
                         and observed_editor == (_kind(operation), record_id)
                         and (self.plan is None or same_editor))
        self.plan = {**deepcopy(plan), 'fields': normalized_fields,
                     'record_id': record_id, 'reply_tokens': list(tokens)}
        if keep_observed:
            # First acceptance and same-editor revisions change authorization,
            # not the browser's actual values. Earlier wizard pages may have
            # been observed before any plan existed; never replace them with
            # model-proposed values or discard them solely for accepting a plan.
            self.pending = None
        else:
            self.reset_draft()
        return deepcopy(self.plan)

    def clear_plan(self):
        if self.receipt or self.sent:
            raise GuardError('A committed task cannot be replaced or amended')
        self.plan = None
        self.reset_draft()

    def reset_draft(self):
        self.draft_fields = {}
        self.draft_record_id = None
        self._draft_kind = None
        self._draft_seen = False
        self.pending = None

    def export_baselines(self):
        """JSON checkpoint of observed originals, never commit authority.

        The caller must bind checkpoints to the same site, task and round.
        Pending submissions, receipts, delivery state and draft fields are
        intentionally absent; these require fresh UI evidence after a restart.
        """
        return {'version': 1, 'records': deepcopy(self._record_baselines)}

    def restore_baselines(self, state):
        """Atomically merge a checkpoint without overwriting known originals."""
        if (not isinstance(state, dict) or set(state) != {'version', 'records'}
                or type(state['version']) is not int or state['version'] != 1
                or not isinstance(state['records'], dict)):
            raise GuardError('Invalid record baseline checkpoint')
        merged = deepcopy(self._record_baselines)
        for record_id, fields in state['records'].items():
            if not isinstance(record_id, str) or not record_id.strip() or not isinstance(fields, dict):
                raise GuardError('Invalid record baseline checkpoint')
            baseline = merged.setdefault(record_id, {})
            for key, field in fields.items():
                if (not isinstance(key, str) or not key or not isinstance(field, dict)
                        or set(field) != {'label', 'value'}
                        or not isinstance(field['label'], str) or _label(field['label']) != key
                        or not isinstance(field['value'], str)):
                    raise GuardError('Invalid record baseline field')
                if key in baseline and baseline[key]['value'] != field['value']:
                    raise GuardError(f'Conflicting original field for {record_id}: {field["label"]}')
                baseline.setdefault(key, deepcopy(field))
        self._record_baselines = merged

    def _observe_originals(self, evidence):
        forms = [form for form in evidence.get('forms', []) if form.get('key') == 'request']
        if len(forms) > 1:
            raise GuardError('Primary form is ambiguous')
        for form in forms:
            record_id = str(form.get('record_id') or '')
            if not record_id:
                continue
            baseline = self._record_baselines.setdefault(record_id, {})
            for field in form.get('fields', []):
                key = _label(field.get('label'))
                if key:
                    baseline.setdefault(key, {'label': field['label'], 'value': str(field.get('value', ''))})

    def _form(self, evidence):
        if not self.plan or self.plan['operation'] == 'lookup':
            return None
        forms = [form for form in evidence.get('forms', []) if form.get('key') == _kind(self.plan['operation'])]
        if len(forms) > 1:
            raise GuardError('Primary form is ambiguous')
        return forms[0] if forms else None

    def observe(self, evidence):
        # Capture the actual visible editor independently of model intent. A
        # form page can be filled/read before the first accepted plan. Only one
        # primary editor is eligible; chat/login/catalog fields cannot supply
        # values for it, even when their labels happen to match.
        forms = [form for form in evidence.get('forms', []) if form.get('key') in ('request', 'appointment')]
        if len(forms) > 1:
            raise GuardError('Primary form is ambiguous')
        if not forms:
            return
        self._observe_originals(evidence)
        form = forms[0]
        kind = form['key']
        record_id = str(form.get('record_id') or '')
        if self._draft_seen and (kind, record_id) != (self._draft_kind, self.draft_record_id):
            # A successful create changes the editor's ID before receipt
            # inspection. Discard stale wizard fields without erasing the
            # authorized submission whose result is currently being observed.
            # Switching form kinds also invalidates same-empty-ID drafts.
            self.draft_fields = {}
        self._draft_seen = True
        self._draft_kind = kind
        self.draft_record_id = record_id
        for field in form.get('fields', []):
            label = _label(field.get('label'))
            if label:
                self.draft_fields[label] = deepcopy(field)

    def submit_readiness(self, evidence):
        """Inspect the same checks as submit without changing any guard state.

        Current evidence is merged into an isolated copy so earlier actually
        observed wizard pages remain usable. Neither that merge nor inspecting a
        ready draft establishes pending submission authority or a new baseline
        in the live guard. Only precheck_submit can authorize a subsequent save.
        """
        return deepcopy(self)._submission_readiness(evidence)

    def _submission_readiness(self, evidence):
        """Shared validation; caller owns whether observations may be retained."""
        result = {'ready': False, 'operation': self.plan.get('operation') if self.plan else None,
                  'record_id': self.plan.get('record_id', '') if self.plan else '', 'issues': []}

        def issue(code, message, **details):
            result['issues'].append({'code': code, 'message': message, **details})

        if not self.plan:
            issue('no_plan', 'No source-backed task plan')
            return result
        if self.plan['operation'] == 'lookup':
            issue('lookup', 'This task requests information, not a record mutation')
            return result
        if self.receipt or self.complete:
            issue('committed', 'This task already has a confirmed commit')
            return result
        try:
            form = self._form(evidence)
            if form is None:
                issue('form_missing', 'The task form is not currently visible')
                return result
            self.observe(evidence)
        except GuardError as exc:
            issue('ambiguous_form', str(exc))
            return result
        operation = self.plan['operation']
        if operation == 'update_request' and self.draft_record_id != self.plan['record_id']:
            issue('wrong_record', 'The selected record does not match the planned update ID',
                  current_record_id=self.draft_record_id)
            return result
        if operation == 'create_request' and self.draft_record_id:
            issue('existing_record', 'Creation cannot submit an existing record editor',
                  current_record_id=self.draft_record_id)
            return result
        for field in self.plan['fields']:
            key = _label(field['label'])
            current = self.draft_fields.get(key)
            if current is None:
                issue('planned_unobserved', f"Unobserved planned field: {field['label']}",
                      label=field['label'], planned_value=field['value'])
            elif not _field_matches(field['value'], current):
                issue('planned_mismatch', f"Field differs from plan: {field['label']}",
                      label=field['label'], planned_value=field['value'], current_value=current.get('value', ''),
                      current_display_value=current.get('display_value', ''))
        if operation == 'update_request':
            planned = {_label(field['label']) for field in self.plan['fields']}
            for key, original in self._record_baselines.get(self.draft_record_id, {}).items():
                if key in planned:
                    continue
                current = self.draft_fields.get(key)
                if current is None:
                    issue('original_unobserved', f"Unobserved original field: {original['label']}",
                          label=original['label'], original_value=original['value'])
                elif str(current.get('value', '')) != original['value']:
                    # An unchanged field means exact stored value preservation,
                    # not case-insensitive or whitespace-normalized similarity.
                    issue('unplanned_change', f"Unplanned field changed: {original['label']}",
                          label=original['label'], original_value=original['value'],
                          current_value=current.get('value', ''))
        for key, field in self.draft_fields.items():
            if field.get('valid') is False or (field.get('required') and not _norm(field.get('value'))):
                issue('native_invalid', f"Invalid or missing required field: {field.get('label', key)}",
                      label=field.get('label', key), current_value=field.get('value', ''))
        result['ready'] = not result['issues']
        return result

    def precheck_submit(self, evidence):
        readiness = self._submission_readiness(evidence)
        if not readiness['ready']:
            self.pending = None
            raise GuardError('; '.join(issue['message'] for issue in readiness['issues']))
        operation = self.plan['operation']
        self.pending = {'operation': operation, 'record_id': self.draft_record_id,
                        'fields': deepcopy(self.draft_fields), 'before': deepcopy(evidence)}
        return {'authorized': True, 'operation': operation, 'fields': deepcopy(self.draft_fields)}

    def note_receipt(self, before, after):
        if not self.pending or not self.plan or self.receipt:
            return None
        operation = self.pending['operation']
        expected_operation = 'updated' if operation == 'update_request' else 'created'
        baseline = self.pending['before']
        candidates = [receipt for receipt in new_receipts(baseline, after)
                      if receipt.get('kind') == _kind(operation)
                      and receipt.get('operation') == expected_operation
                      and receipt.get('record_id')]
        if operation == 'update_request':
            candidates = [r for r in candidates if r['record_id'] == self.plan['record_id']]
        else:
            old_ids = {r.get('id') for r in baseline.get('records', []) if r.get('kind') == _kind(operation)}
            candidates = [r for r in candidates if r['record_id'] not in old_ids]
        if not candidates:
            # An acknowledgement may disappear before polling. A genuinely new
            # or changed record can instead prove the write, but only if every
            # planned field is explicitly present in the rendered record.
            old_records = {r.get('id'): r for r in baseline.get('records', []) if r.get('kind') == _kind(operation)}
            for record in after.get('records', []):
                record_id = record.get('id')
                if record.get('kind') != _kind(operation) or not record_id:
                    continue
                if operation == 'update_request' and record_id != self.plan['record_id']:
                    continue
                if operation != 'update_request' and record_id in old_records:
                    continue
                observed_fields = _record_fields(record)
                if not all(_label(field['label']) in observed_fields and
                           _field_matches(field['value'], observed_fields[_label(field['label'])])
                           for field in self.plan['fields']):
                    continue
                if operation == 'update_request':
                    old_fields = _record_fields(old_records.get(record_id, {}))
                    if not old_fields or all(_label(field['label']) in old_fields and
                        _field_matches(field['value'], old_fields[_label(field['label'])])
                        for field in self.plan['fields']):
                        continue
                candidates.append({'kind': _kind(operation), 'operation': expected_operation,
                                   'record_id': record_id, 'text': record.get('text', ''),
                                   'evidence': 'changed_record_readback'})
        if len(candidates) != 1:
            return None
        # A status acknowledgement alone cannot contradict visible returned
        # fields. Requests retain their submitted editor; appointments clear it.
        after_form = self._form(after)
        if operation != 'appointment' and after_form:
            returned = {_label(f.get('label')): f for f in after_form.get('fields', [])}
            for field in self.plan['fields']:
                if _label(field['label']) in returned and not _field_matches(field['value'], returned[_label(field['label'])]):
                    return None
        self.receipt = {**deepcopy(candidates[0]), 'fields': deepcopy(self.pending['fields'])}
        self.pending = None
        return deepcopy(self.receipt)

    def required_reply_values(self):
        """Resolve only the model-selected output facts, without paraphrasing.

        For a selected dropdown, its submitted visible display text is a human
        label for the same accepted value. The receipt's field snapshot binds
        that label to the actual authorized submit. Never inspect unrelated
        fields or infer a display label that was not observed.
        """
        if not self.plan:
            raise GuardError('No source-backed task plan')
        if 'reply_literals' not in self.plan:
            return list(self.plan['reply_tokens'])
        values = list(self.plan['reply_literals'])
        planned = {_label(field['label']): field['value'] for field in self.plan['fields']}
        submitted = (self.receipt or {}).get('fields', {})
        for label in self.plan.get('reply_fields', []):
            key = _label(label)
            value = planned[key]
            field = submitted.get(key, {})
            if field.get('tag') == 'select' or str(field.get('type', '')).startswith('select'):
                display = field.get('display_value')
                if isinstance(display, str) and display.strip():
                    value = display
            values.append(value)
        return list(dict.fromkeys(values))

    def check_reply(self, handle, text):
        if not self.plan:
            raise GuardError('No source-backed task plan')
        if self.sent or self.complete:
            raise GuardError('This task already has a confirmed reply')
        if handle != self.plan['recipient_handle']:
            raise GuardError('Active conversation does not match the planned recipient')
        if not isinstance(text, str) or not text.strip():
            raise GuardError('Reply is empty')
        if any(_norm(token) not in _norm(text) for token in self.required_reply_values()):
            raise GuardError('Reply omits required facts from the plan')
        if self.plan['operation'] != 'lookup':
            if not self.receipt:
                raise GuardError('A record confirmation requires a verified form submission receipt')
            if self.receipt['record_id'] not in text:
                raise GuardError('Reply must contain the actual saved record ID')
            ids = re.findall(r'(?<![\w-])(?:R|A|REQ|APT)-[A-Za-z0-9][A-Za-z0-9-]*', text)
            if any(record_id != self.receipt['record_id'] for record_id in ids):
                raise GuardError('Reply contains an unsupported record ID')
        return True

    def note_sent(self, before, after, text):
        conversation = after.get('conversation') or {}
        self.check_reply(conversation.get('handle'), text)
        matching = [m for m in new_outgoing(before, after)
                    if m.get('handle') == self.plan['recipient_handle'] and _norm(m.get('text')) == _norm(text)]
        if len(matching) != 1:
            return None
        self.sent = deepcopy(matching[0])
        self.complete = True
        return deepcopy(self.sent)

    def context(self):
        return {'plan': deepcopy(self.plan), 'draft_fields': deepcopy(self.draft_fields),
                'original_fields': deepcopy(self._record_baselines.get((self.plan or {}).get('record_id'), {})),
                'required_reply_values': self.required_reply_values() if self.plan else [],
                'receipt': deepcopy(self.receipt), 'sent': deepcopy(self.sent), 'complete': self.complete}
