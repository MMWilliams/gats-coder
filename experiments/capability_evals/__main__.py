"""Operator CLI: reference smokes, frozen local setups, and single Ledger trials."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .catalog import BY_ID, CASES
from .harness import comparison_plan, encoded, prepare, run_reference, write_new
from .metrics import summarize
from .reference import SMOKE_CASES, reference_actor


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('list')
    plan = commands.add_parser('plan')
    plan.add_argument('--setups', type=Path, required=True, help='JSON array of two setup configurations with id/model/revision')
    plan.add_argument('--output', type=Path, required=True)
    smoke = commands.add_parser('smoke')
    smoke.add_argument('--output', type=Path, required=True, help='Fresh directory; never overwrites prior trials')
    smoke.add_argument('--code-profile', type=Path, help='Explicit frozen isolated-code profile; adds five real code smokes')
    collect = commands.add_parser('summarize')
    collect.add_argument('results', nargs='+', type=Path, help='Operator-produced result.json files or directories')
    collect.add_argument('--output', type=Path, required=True)
    freeze = commands.add_parser('freeze', help='Read local metadata and freeze a setup; no inference')
    freeze.add_argument('--id', required=True)
    freeze.add_argument('--model', required=True)
    freeze.add_argument('--base-url', default='http://127.0.0.1:11434')
    freeze.add_argument('--json-tools', action='store_true')
    freeze.add_argument('--no-thinking', action='store_true')
    freeze.add_argument('--python', default=__import__('sys').executable)
    freeze.add_argument('--output', type=Path, required=True)
    freeze.add_argument('--code-profile', type=Path, help='Explicit frozen isolated-code profile (parent only)')
    profile = commands.add_parser('code-profile', help='Freeze local Docker/image/executor metadata; no candidate or model inference')
    profile.add_argument('--output', type=Path, required=True)
    profile.add_argument('--docker', help='Exact local Docker executable; defaults to installed docker')
    run = commands.add_parser('run', help='One actual local Ledger trial; requires frozen setup')
    run.add_argument('--setup', type=Path, required=True)
    run.add_argument('--case', choices=BY_ID, required=True)
    run.add_argument('--repetition', type=int, default=1)
    run.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == 'list':
        from .model_runner import availability
        print(encoded([{**case.public(), 'actual_runner': availability(case.id)} for case in CASES]))
    elif args.command == 'plan':
        setups = json.loads(args.setups.read_text(encoding='utf-8'))
        result = comparison_plan(setups)
        write_new(args.output, result)
        print(encoded({key: value for key, value in result.items() if key != 'jobs'}))
    elif args.command == 'smoke':
        args.output.mkdir(parents=True, exist_ok=False)
        revision = hashlib.sha256(Path(__file__).with_name('reference.py').read_bytes()).hexdigest()
        setup = {'id': 'scripted-reference', 'model': 'none', 'revision': revision}
        cases = SMOKE_CASES
        if args.code_profile:
            from .code_profile import validate_code_profile
            setup['isolated_code_profile'] = json.loads(args.code_profile.read_text(encoding='utf-8'))
            validate_code_profile(setup['isolated_code_profile'])
            cases = (*SMOKE_CASES, *(case.id for case in CASES if case.category == 'engineering'))
        records = []
        for case_id in cases:
            trial = prepare(args.output/case_id, case_id, setup)
            records.append(run_reference(trial, reference_actor(case_id), claimed_success=True))
        result = {'execution_kind': 'scripted_reference', 'fixture_smokes': len(records),
                  'fixture_smokes_passed': sum(row['passed'] for row in records),
                  'model_capability_metrics': summarize(records, expected_case_ids=BY_ID),
                  'browser_desktop_status': 'adapter_required; not run'}
        write_new(args.output/'summary.json', result)
        print(encoded(result))
        return 0 if all(row['passed'] for row in records) else 1
    elif args.command == 'freeze':
        from .model_runner import freeze_setup
        result = freeze_setup(setup_id=args.id, model=args.model, base_url=args.base_url,
                              thinking=False if args.no_thinking else None,
                              json_tools=args.json_tools, python=args.python,
                              isolated_code_profile=json.loads(args.code_profile.read_text(encoding='utf-8')) if args.code_profile else None)
        write_new(args.output, result)
        print(encoded({'id': result['id'], 'model': result['model'], 'revision': result['revision'],
                       'freeze_sha256': result['freeze_sha256'], 'inference_requests': 0}))
    elif args.command == 'code-profile':
        from .code_profile import freeze_code_profile
        result = freeze_code_profile(docker=args.docker)
        write_new(args.output, result)
        print(encoded({'profile_sha256': result['profile_sha256'], 'kind': result['kind'],
                       'candidate_executions': 0, 'inference_requests': 0}))
    elif args.command == 'run':
        from .model_runner import run_model
        result = run_model(args.output, args.case, json.loads(args.setup.read_text(encoding='utf-8')), args.repetition)
        print(encoded(result))
        return 0 if result['passed'] else 2 if result['status'] == 'unavailable' else 1
    else:
        paths = []
        for path in args.results:
            paths.extend(sorted(path.rglob('result.json')) if path.is_dir() else [path])
        if len(set(path.resolve() for path in paths)) != len(paths):
            raise ValueError('Duplicate result file path')
        result = summarize([json.loads(path.read_text(encoding='utf-8')) for path in paths], expected_case_ids=BY_ID)
        write_new(args.output, result)
        print(encoded(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
