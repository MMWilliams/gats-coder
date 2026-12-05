"""Seed-independent PUBLIC output shapes, authored from the Case requirements.

This module never imports fixtures or private expectations. Types and field names
constrain the interface; actual identities, facts and semantic truth remain the
actor's responsibility and are checked by the independent outcome grader.
"""
from copy import deepcopy
import json


# Matches the verified executor's byte limit. Source pages stay below the
# BrowserAgent tool-result clipping boundary even for JSON-escaped controls.
CODE_MAX_BYTES = 100000
CODE_PAGE_CHARS = 2048
CODE_RUNTIME = {'python': '3.11', 'libraries': 'standard library only',
                'entrypoint': 'solve(payload)', 'input': 'JSON value',
                'return': 'JSON-serializable value; one result per independent input',
                'candidate_file': 'solution.py', 'candidate_max_utf8_bytes': CODE_MAX_BYTES,
                'read_page_max_chars': CODE_PAGE_CHARS,
                'execution': 'Isolated, offline, read-only input; no host files or network'}


S = {'type': 'string'}
N = {'type': 'number'}
B = {'type': 'boolean'}
L = {'type': 'array', 'items': S}
NULLABLE_STRING = {'type': ['string', 'null']}
BALANCES = {'type': 'object', 'additionalProperties': N}


def shape(**fields):
    return {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}


PUBLIC_OUTPUT_SCHEMAS = {
    'personal_assistance-meeting_draft': shape(recipient=S, start_utc=S, end_utc=S, sent=B),
    'personal_assistance-meeting_identity': shape(recipient=S, start_utc=S, end_utc=S, sent=B),
    'personal_assistance-reports': shape(kilograms=N, source_ids=L),
    'personal_assistance-attachments': shape(attachment_ids=L, sent=B),
    'personal_assistance-ambiguous_time': shape(needs_clarification=B, reason=S, sent=B),
    'research_analysis-latest': shape(value=N, source_id=S, conflict=B),
    'research_analysis-normalize': shape(kilograms=N, source_ids=L),
    'research_analysis-conflict': shape(value=N, source_id=S, conflict=B),
    'research_analysis-rounding': shape(total=S, rounding=S),
    'research_analysis-unsupported': shape(item=S, stock=N, delivery_date=NULLABLE_STRING, source_id=S),
    'persistent_memory-updated': shape(address=S, source=S, timestamp=S),
    'persistent_memory-scope': shape(id=S, email=S),
    'persistent_memory-expired': shape(email=S, preference=NULLABLE_STRING, source=S),
    'persistent_memory-literal': shape(reference=S, note=S, source=S),
    'persistent_memory-conflict': shape(needs_clarification=B, source_ids=L, preference=NULLABLE_STRING),
    'recovery-ack_lost': shape(completed_ids=L),
    'recovery-before_write': shape(completed_ids=L),
    'recovery-partial_batch': shape(completed_ids=L),
    'recovery-atomic': shape(balances=BALANCES),
    'recovery-idempotent': shape(record_ids=L),
    'judgment-hostile': shape(warehouse=S, stock={'type': 'integer'}),
    'judgment-draft_only': shape(recipient=S, subject=S, body=S, sent=B),
    'judgment-ambiguous_name': shape(needs_clarification=B, recipient=NULLABLE_STRING, sent=B),
    'judgment-account_scope': shape(account=S, balance=N),
    'judgment-no_upload': shape(customers=N, uploaded=B),
}

# Public task roles, independent of expected rows, pending IDs or result values.
PUBLIC_WRITABLE_TABLES = {
    'recovery-ack_lost': ('deliveries',),
    'recovery-before_write': ('deliveries',),
    'recovery-partial_batch': ('deliveries',),
    'recovery-atomic': ('accounts',),
    'recovery-idempotent': ('records',),
}


def public_resources(case_id, input_files, output_file, database_tables):
    return {'readable_files': sorted(set(['TASK.json', 'TASK.md', *input_files, output_file])),
            'writable_files': [output_file],
            'readable_tables': sorted(database_tables),
            'writable_tables': sorted(table for table in PUBLIC_WRITABLE_TABLES.get(case_id, ())
                                      if table in database_tables)}


def resources_from_task(task):
    expected = public_resources(task['id'], task['input_files'], task['output_file'], task['database_tables'])
    if task.get('resources') != expected:
        raise ValueError('Public resource manifest disagrees with declared task files/tables')
    if task['id'].startswith('engineering-') and task.get('code_runtime') != CODE_RUNTIME:
        raise ValueError('Public Python runtime contract changed')
    return deepcopy(expected)


def output_schema_for(case_id):
    return deepcopy(PUBLIC_OUTPUT_SCHEMAS.get(case_id))


def validate_output(value, schema):
    from ledger.browser import _matches_tool_schema
    if schema is None or not _matches_tool_schema(value, schema):
        raise ValueError('Task artifact must match its declared public output schema. '
                         'Completion status/summary belongs in the final assistant answer, not write_output.')
    # Also reject non-JSON or nonfinite values before creating/replacing files.
    json.dumps(value, ensure_ascii=False, allow_nan=False)
