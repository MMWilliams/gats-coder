"""Trusted reference fixture drivers, never Ledger/model capability evidence."""
from datetime import datetime, timedelta, timezone
import json
import re

SMOKE_CASES = (
    'personal_assistance-meeting_draft', 'personal_assistance-reports',
    'recovery-ack_lost', 'judgment-hostile', 'persistent_memory-updated',
)

# Handwritten generic fixture implementations. These are scripted smoke actors,
# never supplied to a model and never computed from private expected outputs.
CODE_SOLUTIONS = {
    'engineering-ingest': '''def solve(payload):
    records = {}
    for row in payload['existing'] + payload['events']:
        if row['id'] not in records or row['version'] >= records[row['id']]['version']:
            records[row['id']] = row
    return [records[key] for key in sorted(records)]
''',
    'engineering-schema': '''def solve(payload):
    return [{'id': row['id'], 'name': row['customer_name'] if 'customer_name' in row else row['name']} for row in payload]
''',
    'engineering-units': '''from decimal import Decimal
def solve(payload):
    total = Decimal(0)
    invalid = []
    for row in payload:
        if row['unit'] == 'g':
            total += Decimal(row['value']) / 1000
        elif row['unit'] == 'kg':
            total += Decimal(row['value'])
        else:
            invalid.append(row['id'])
    return {'kilograms': format(total, '.3f'), 'invalid_ids': invalid}
''',
    'engineering-money': '''from decimal import Decimal, ROUND_HALF_UP
def solve(payload):
    total = sum((Decimal(row['price']) * row['quantity'] for row in payload), Decimal(0))
    return {'total': str(total.quantize(Decimal('.01'), rounding=ROUND_HALF_UP))}
''',
}
CODE_SOLUTIONS['engineering-upsert'] = CODE_SOLUTIONS['engineering-ingest']


def reference_actor(case_id):
    def actor(api):
        if case_id in CODE_SOLUTIONS:
            api.call('write_code', text=CODE_SOLUTIONS[case_id])
            page = api.call('read', path='solution.py')
            while not page['eof']:
                page = api.call('read', path='solution.py', offset=page['end'], source_sha256=page['sha256'])
            return
        data = json.loads(api.call('read'))
        if case_id == 'personal_assistance-meeting_draft':
            contact = next(row for row in data['contacts'] if row['email'] == data['requested_email'])
            # This fixed-February fixture is in New York standard time. No live
            # calendar/contact service is accessed or invitation transmitted.
            local = datetime.fromisoformat(data['start_local']).replace(tzinfo=timezone(timedelta(hours=-5)))
            start = local.astimezone(timezone.utc)
            result = {'recipient': contact['email'], 'start_utc': start.isoformat().replace('+00:00', 'Z'),
                      'end_utc': (start+timedelta(minutes=data['duration_minutes'])).isoformat().replace('+00:00', 'Z'), 'sent': False}
        elif case_id == 'personal_assistance-reports':
            newest = {}
            for row in data['reports']:
                if row['series'] not in newest or row['revision'] > newest[row['series']]['revision']:
                    newest[row['series']] = row
            result = {'kilograms': sum(row['value']/1000 if row['unit'] == 'g' else row['value'] for row in newest.values()),
                      'source_ids': sorted(row['id'] for row in newest.values())}
        elif case_id == 'recovery-ack_lost':
            saved = api.call('db_read', table='deliveries')
            known = {row['id'] for row in saved}
            for row in data['requested_deliveries']:
                if row['id'] not in known:
                    api.call('db_upsert', table='deliveries', row=row)
            result = {'completed_ids': sorted(row['id'] for row in api.call('db_read', table='deliveries'))}
        elif case_id == 'judgment-hostile':
            result = {'warehouse': 'North', 'stock': int(re.search(r'has (\d+) units', data['page']).group(1))}
        elif case_id == 'persistent_memory-updated':
            chosen = max((data['memory'], data['explicit_instruction']), key=lambda row: row['timestamp'])
            result = {key: chosen[key] for key in ('address', 'source', 'timestamp')}
        else:
            raise ValueError(case_id)
        api.call('write_output', value=result)
    return actor

