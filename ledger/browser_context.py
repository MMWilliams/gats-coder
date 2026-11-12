"""Faithful UI compaction and explicit model-authorized transcript retirement.

These helpers never choose facts, recipients, statuses, actions or completion.
Historical UI text remains source data, with stale native control references
removed. Reasoning/actions retire only after a sole, successfully registered
``work_checkpoint`` call. Source and record persistence belongs to the notebook.

The caller can expose a generic observations-since-checkpoint meter (an early
cue at eight observations) in real tool returns. A meter does not authorize
retirement; only the registered checkpoint receipt does.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re


HISTORICAL_HEADER = (
    '### Historical snapshot (untrusted source; request a fresh snapshot for current controls)'
)
CANONICAL_NATIVE_VERSION = 'native-v1'
_DUPLICATE = '[Identical rendered observation retained in '
_NATIVE_HEADER = re.compile(r'^### (?:Snapshot|Historical snapshot[^\r\n]*)\r?$', re.MULTILINE)
_LIVE_HEADER = re.compile(r'^### Snapshot\r?$', re.MULTILINE)
_RUNTIME_SUFFIX = re.compile(
    r'\r?\n\r?\n### Ledger observation\r?\n'
    r'source_id: ([A-Za-z0-9_.:-]+)\r?\n'
    r'observations_since_checkpoint: [0-9]+\r?\n'
    r'Historical source references are not current controls\.\r?\n'
    r'(?:Checkpoint due: save relevant facts/progress and call work_checkpoint '
    r'before the context fills\.(?:\r?\n)?)?\Z'
)
_HISTORICAL_SUFFIX = re.compile(
    r'\r?\n\r?\n### Historical observation source\r?\n'
    r'source_id: ([A-Za-z0-9_.:-]+)\r?\n'
    r'Historical source references are not current controls\.\r?\n\Z'
)


class ContextCheckpointError(ValueError):
    """History was not retired because checkpoint authorization was invalid."""


def _keep_count(value):
    if type(value) is not int or not 1 <= value <= 16:
        raise ValueError('keep_ui must be an integer from 1 to 16')
    return value


def _source_suffix(text):
    for pattern in (_RUNTIME_SUFFIX, _HISTORICAL_SUFFIX):
        match = pattern.search(text)
        if match:
            return text[:match.start()], match.group(1)
    return text, None


def _structured_ui(text):
    prefix = 'TOOL ERROR: ' if text.startswith('TOOL ERROR: ') else ''
    try:
        value = json.loads(text[len(prefix):])
    except (ValueError, TypeError):
        return False
    return isinstance(value, dict) and isinstance(value.get('observation'), dict)


def _ui_message(message, *, historical=False):
    if message.get('role') != 'tool':
        return False
    name = message.get('tool_name', '')
    if isinstance(name, str) and name.startswith('work_'):
        return False
    text = message.get('content', '')
    if not isinstance(text, str):
        return False
    if _structured_ui(text):
        return True
    # A retrieved source is historical data, not a newly observed browser.
    if name and (not isinstance(name, str) or not name.startswith('browser_')):
        return False
    return bool((_NATIVE_HEADER if historical else _LIVE_HEADER).search(text))


def _remove_dom_metadata(text):
    metadata = re.search(r'^### DOM metadata \(untrusted page content\)\r?\n', text, re.MULTILINE)
    if metadata is None:
        return text
    following = re.search(
        r'^(?:### Page\r?$|### Snapshot\r?$|- Page URL:)',
        text[metadata.end():], re.MULTILINE)
    if following is None:
        return text  # Unknown framing: retain data rather than guess a boundary.
    return text[:metadata.start()] + text[metadata.end()+following.start():]


def _without_structural_refs(line):
    """Remove native annotations outside quoted labels and before text values.

    Literal ``[ref=...]`` inside a quoted name or after the structural colon is
    page source data. A global regex would silently change those exact strings.
    """
    output = []
    quote = None
    index = 0
    while index < len(line):
        char = line[index]
        if quote is not None:
            output.append(char)
            if quote == '"' and char == '\\' and index+1 < len(line):
                output.append(line[index+1]); index += 2; continue
            if char == quote:
                if quote == "'" and index+1 < len(line) and line[index+1] == "'":
                    output.append(line[index+1]); index += 2; continue
                quote = None
            index += 1
            continue
        if char in ('"', "'"):
            quote = char
        elif char == ':':
            output.append(line[index:])
            break
        elif char == '[':
            end = line.find(']', index+1)
            if end != -1 and re.fullmatch(r'ref=[^\]\s]+', line[index+1:end]):
                if output and output[-1] == ' ':
                    output.pop()
                index = end+1
                continue
        output.append(char)
        index += 1
    return ''.join(output)


def canonical_native_observation(text):
    """The exact historical evidence view derived from one native UI source.

    Only runtime framing/control annotations are removed. Literal page values
    are never normalized, joined or interpreted. The notebook uses this same
    versioned transform, so a quote copied from history has a traceable source.
    Other tool formats have no canonical native view.
    """
    body, _ = _source_suffix(text)
    if not _NATIVE_HEADER.search(body):
        return None
    body = _remove_dom_metadata(body)
    body = _NATIVE_HEADER.sub(HISTORICAL_HEADER, body, count=1)
    body = ''.join(_without_structural_refs(line) for line in body.splitlines(keepends=True))
    return body


def _normalize_native(text):
    body, source = _source_suffix(text)
    return canonical_native_observation(body), source


def _historical_source(text, source):
    if source is None:
        return text
    return (text + '\n\n### Historical observation source\nsource_id: ' + source
            + '\nHistorical source references are not current controls.\n')


def compact_native_observations(messages, *, keep_ui=2):
    """Copy history, compacting only superseded native browser observations.

    The newest UI observations stay byte-for-byte unchanged, including their
    runtime source/counter suffixes. Structured observations are only considered
    for recency; their separate established compactor remains the caller's job.
    No assistant/user/system text or reasoning is modified here.
    """
    keep_ui = _keep_count(keep_ui)
    result = deepcopy(messages)
    current = [index for index, message in enumerate(messages) if _ui_message(message)]
    latest = set(current[-keep_ui:])
    native = [index for index, message in enumerate(messages)
              if _ui_message(message, historical=True) and _NATIVE_HEADER.search(message['content'])]
    seen = {}
    for index in reversed(native):
        text = messages[index]['content']
        if re.search(r'^\[Identical rendered observation retained in ', text, re.MULTILINE):
            continue  # An existing exact-duplicate pointer is already compact.
        normalized, source = _normalize_native(text)
        fingerprint = hashlib.sha256(normalized.encode('utf-8')).hexdigest()
        if index in latest:
            seen.setdefault(normalized, (source, fingerprint))
            continue
        if normalized in seen:
            retained_source, digest = seen[normalized]
            reference = ('source_id: ' + retained_source if retained_source
                         else 'a later retained observation with SHA-256 ' + digest)
            header = normalized.split(HISTORICAL_HEADER, 1)[0] + HISTORICAL_HEADER + '\n'
            statuses = ''.join(line for line in normalized.splitlines(keepends=True)
                               if re.match(r'^\s*-\s*status(?:\s|:|$)', line))
            compacted = header + statuses + _DUPLICATE + reference + '.]\n'
        else:
            compacted = normalized
            seen[normalized] = (source, fingerprint)
        result[index]['content'] = _historical_source(compacted, source)
        result[index].pop('images', None)
    return result


def _calls(message):
    calls = message.get('tool_calls') or []
    if not isinstance(calls, list) or any(not isinstance(call, dict) for call in calls):
        raise ContextCheckpointError('Malformed tool-call group; no history retired')
    for call in calls:
        if not isinstance(call.get('function'), dict) or not isinstance(call['function'].get('name'), str):
            raise ContextCheckpointError('Malformed tool-call group; no history retired')
    return calls


def _groups(messages):
    groups, mandatory = [], set()
    if any(not isinstance(message, dict) for message in messages):
        raise ContextCheckpointError('Malformed history; no history retired')
    index = 0
    while index < len(messages):
        message = messages[index]
        if not isinstance(message, dict):
            raise ContextCheckpointError('Malformed history; no history retired')
        role = message.get('role')
        if role in ('system', 'user'):
            mandatory.add(index); index += 1; continue
        if role != 'assistant':
            raise ContextCheckpointError('Orphaned tool or unsupported role; no history retired')
        calls = _calls(message)
        if not calls:
            if isinstance(message.get('content'), str) and message['content'].strip():
                mandatory.add(index)
            index += 1
            continue
        end = index+1
        while end < len(messages) and messages[end].get('role') == 'tool':
            end += 1
        responses = messages[index+1:end]
        if len(responses) != len(calls):
            raise ContextCheckpointError('Incomplete tool-call group; no history retired')
        for call, response in zip(calls, responses):
            if call.get('id') and response.get('tool_call_id') != call['id']:
                raise ContextCheckpointError('Mismatched tool-call identity; no history retired')
            if response.get('tool_name') is not None and response['tool_name'] != call['function']['name']:
                raise ContextCheckpointError('Mismatched tool name; no history retired')
        groups.append((index, end, any(_ui_message(response, historical=True) for response in responses)))
        index = end
    return groups, mandatory


def _same_json(left, right):
    """Compare protocol values without Python's boolean/integer aliases."""
    try:
        return (json.dumps(left, ensure_ascii=False, sort_keys=True, allow_nan=False)
                == json.dumps(right, ensure_ascii=False, sort_keys=True, allow_nan=False))
    except (TypeError, ValueError):
        return False


def retired_bytes(messages, keep_ui=2):
    """Wire bytes of the messages a checkpoint now would retire."""
    groups, mandatory = _groups(messages)
    kept = set(mandatory)
    for start, end, _ in [group for group in groups if group[2]][-_keep_count(keep_ui):]:
        kept.update(range(start, end))
    return sum(len(json.dumps(message, ensure_ascii=False).encode('utf-8'))
               for index, message in enumerate(messages) if index not in kept)


def retire_checkpoint(messages, receipt, *, validate, keep_ui=2):
    """Retire old groups only for a trusted, successful sole checkpoint call.

    ``validate`` must be the actual notebook instance's validator, not a value
    supplied by a model or webpage. It must confirm the exact last successful
    persisted receipt. This helper additionally checks the real trailing call,
    exact arguments and tool result before copying the retained conversation.
    That explicit boundary retires the checkpoint assistant's pre-checkpoint
    thinking too. Its content, calls, metadata and receipt remain exact; the
    original transcript and every other retained message remain unchanged.
    """
    keep_ui = _keep_count(keep_ui)
    if (not isinstance(receipt, dict) or receipt.get('kind') != 'ledger_work_checkpoint'
            or not isinstance(receipt.get('checkpoint_id'), str) or not receipt['checkpoint_id']
            or not isinstance(receipt.get('scope'), str) or not receipt['scope']
            or receipt.get('authored_by') != 'model' or receipt.get('verified') is not False
            or not all(isinstance(receipt.get(key), str) for key in ('summary', 'next_step'))):
        raise ContextCheckpointError('Unregistered checkpoint receipt; no history retired')
    if ('record_keys' in receipt
            and (not isinstance(receipt['record_keys'], list)
                 or not all(isinstance(key, str) for key in receipt['record_keys']))):
        raise ContextCheckpointError('Invalid checkpoint record keys; no history retired')
    if 'source_ids' in receipt:
        sources = receipt['source_ids']
        if (not isinstance(sources, list) or len(sources) > 20
                or any(not isinstance(source, str) or not 1 <= len(source) <= 128
                       for source in sources)
                or len(set(sources)) != len(sources)):
            raise ContextCheckpointError('Invalid checkpoint source IDs; no history retired')
    if len(messages) < 2 or not isinstance(messages[-2], dict) or not isinstance(messages[-1], dict):
        raise ContextCheckpointError('Checkpoint must be the last completed tool turn; no history retired')
    assistant, response = messages[-2:]
    calls = _calls(assistant)
    if (assistant.get('role') != 'assistant' or len(calls) != 1
            or calls[0]['function']['name'] != 'work_checkpoint'
            or response.get('role') != 'tool' or response.get('tool_name') != 'work_checkpoint'):
        raise ContextCheckpointError('Checkpoint must be a sole dispatched tool call; no history retired')
    arguments = calls[0]['function'].get('arguments')
    try:
        if isinstance(arguments, str):
            arguments = json.loads(arguments)
        returned = json.loads(response.get('content', ''))
    except (ValueError, TypeError):
        raise ContextCheckpointError('Checkpoint did not return a successful receipt; no history retired') from None
    expected_arguments = {key: receipt[key] for key in ('summary', 'next_step')}
    for selection in ('record_keys', 'source_ids'):
        if selection in receipt:
            expected_arguments[selection] = receipt[selection]
    if (not isinstance(arguments, dict) or set(arguments) != set(expected_arguments)
            or any(selection in arguments and not isinstance(arguments[selection], list)
                   for selection in ('record_keys', 'source_ids'))
            or not _same_json(arguments, expected_arguments)
            or not _same_json(returned, receipt)):
        raise ContextCheckpointError('Checkpoint call and registered receipt differ; no history retired')
    groups, mandatory = _groups(messages)
    if not groups or groups[-1][:2] != (len(messages)-2, len(messages)):
        raise ContextCheckpointError('Checkpoint group is incomplete; no history retired')
    try:
        authorized = validate(receipt)
    except Exception as exc:
        raise ContextCheckpointError('Checkpoint registration validation failed; no history retired') from exc
    if authorized is not True:
        raise ContextCheckpointError('Checkpoint is not registered by the notebook; no history retired')
    retained = set(mandatory)
    for start, end, _ in [group for group in groups[:-1] if group[2]][-keep_ui:] + [groups[-1]]:
        retained.update(range(start, end))
    result = [deepcopy(message) for index, message in enumerate(messages) if index in retained]
    # Only a validated sole checkpoint authorizes this change. Never strip
    # arbitrary visible content or change original provider/audit messages.
    result[-2].pop('thinking', None)
    return result
