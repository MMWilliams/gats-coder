"""Explicit terminal decisions, without effects or completion verification."""

from copy import deepcopy
import json


LEGACY_PROTOCOL = 'legacy'
TASK_FINISH_PROTOCOL = 'task_finish-v1'
FINISH_TOOL_NAME = 'task_finish'
SUMMARY_MAX_CHARS = 1024

_STATUSES = ('completed', 'blocked', 'incomplete')
_DECLARATION = {
    'type': 'function',
    'function': {
        'name': FINISH_TOOL_NAME,
        'description': 'Report your terminal task decision and a concise public summary.',
        'parameters': {
            'type': 'object',
            'properties': {
                'status': {'type': 'string', 'enum': list(_STATUSES)},
                'summary': {
                    'type': 'string',
                    'minLength': 1,
                    'maxLength': SUMMARY_MAX_CHARS,
                    'description': 'A nonblank public summary; put longer details in artifacts.',
                },
            },
            'required': ['status', 'summary'],
            'additionalProperties': False,
        },
    },
}


def validate_completion_protocol(value):
    """Accept only the exact versioned protocol strings, without coercion."""
    if type(value) is not str or value not in (LEGACY_PROTOCOL, TASK_FINISH_PROTOCOL):
        raise ValueError('Unsupported completion_protocol; expected legacy or task_finish-v1.')
    return value


def validate_finish_arguments(arguments):
    """Return detached validated model arguments, preserving their exact content."""
    if (type(arguments) is not dict
            or len(arguments) != 2
            or any(type(key) is not str for key in arguments)
            or set(arguments) != {'status', 'summary'}):
        raise ValueError('Terminal decision requires exactly status and summary.')
    status, summary = arguments['status'], arguments['summary']
    if type(status) is not str or status not in _STATUSES:
        raise ValueError('Invalid terminal status.')
    if (type(summary) is not str or not 1 <= len(summary) <= SUMMARY_MAX_CHARS
            or not summary.strip()):
        raise ValueError('Terminal summary must be nonblank and at most 1024 characters.')
    return deepcopy(arguments)


class TaskFinishBroker:
    """Issue syntax-only receipts and recognize only this broker's exact results.

    A caller creates a fresh broker for each agent request. Registered objects
    stay strongly referenced for that lifetime, so an object ID cannot be reused
    to impersonate a receipt. Acceptance neither grades nor verifies the task.
    """

    def __init__(self):
        self._issued = []

    def declaration(self):
        return deepcopy(_DECLARATION)

    def call(self, arguments):
        decision = validate_finish_arguments(arguments)
        receipt = {
            'protocol': TASK_FINISH_PROTOCOL,
            'tool': FINISH_TOOL_NAME,
            'decision': deepcopy(decision),
        }
        result = {'text': json.dumps(receipt, ensure_ascii=False)}
        self._issued.append((result, deepcopy(result), decision))
        return result

    def accepts(self, result, arguments):
        for issued, snapshot, decision in self._issued:
            if result is not issued:
                continue
            if (type(result) is not dict or len(result) != 1
                    or any(type(key) is not str for key in result)
                    or set(result) != {'text'} or type(result['text']) is not str
                    or result != snapshot):
                return False
            try:
                validated = validate_finish_arguments(arguments)
            except ValueError:
                return False
            return validated == decision
        return False
