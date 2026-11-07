"""Parent-only frozen isolation profile and post-stop Python grading adapter.

The worker receives neither this profile nor validation inputs. A profile pins
local metadata, not a service lifecycle: no pulls, daemon starts or host fallback.
"""
from copy import deepcopy
from dataclasses import asdict
import hashlib
import json
from pathlib import Path


PROFILE_KIND = 'isolated-python-v1'


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _seal(value):
    return _hash(json.dumps(value, ensure_ascii=False, allow_nan=False,
                            sort_keys=True, separators=(',', ':')).encode('utf-8'))


def freeze_code_profile(*, docker=None, limits=None):
    """Explicit metadata-only operator action; never starts a candidate."""
    from . import code_executor as executor
    limits = executor.Limits() if limits is None else limits
    limits.validate()
    runner = executor.IsolatedPythonRunner(docker=docker)
    value = {'kind': PROFILE_KIND, 'executor_sha256': _hash(Path(executor.__file__).read_bytes()),
             'driver_sha256': _hash(executor.DRIVER.encode('utf-8')),
             'limits': asdict(limits), 'metadata': runner.preflight()}
    value['profile_sha256'] = _seal(value)
    return value


def profile_configuration(profile):
    """Validate pins without contacting a daemon; useful for availability/plans."""
    from . import code_executor as executor
    if type(profile) is not dict or set(profile) != {
            'kind', 'executor_sha256', 'driver_sha256', 'limits', 'metadata', 'profile_sha256'}:
        raise ValueError('An explicit frozen isolated-code profile is required; no host fallback')
    value = deepcopy(profile); seal = value.pop('profile_sha256')
    if profile['kind'] != PROFILE_KIND or seal != _seal(value):
        raise ValueError('Isolated-code profile integrity failed')
    if (profile['executor_sha256'] != _hash(Path(executor.__file__).read_bytes())
            or profile['driver_sha256'] != _hash(executor.DRIVER.encode('utf-8'))):
        raise ValueError('Isolated-code executor or driver changed after freeze')
    if type(profile['limits']) is not dict or set(profile['limits']) != set(asdict(executor.Limits())):
        raise ValueError('Isolated-code profile must pin every execution limit')
    limits = executor.Limits(**profile['limits']); limits.validate()
    metadata = profile['metadata']
    if type(metadata) is not dict or set(metadata) != {
            'endpoint', 'server_version', 'kernel_version', 'cgroup_version', 'security_options',
            'image_id', 'repo_digests', 'image_environment', 'docker_executable', 'docker_executable_sha256'}:
        raise ValueError('Incomplete isolated-code metadata')
    if metadata['endpoint'] != executor.LOCAL_ENDPOINT or metadata['image_id'] != executor.PINNED_IMAGE:
        raise ValueError('Only the verified local endpoint and exact cached image are supported')
    for key in ('server_version', 'kernel_version', 'cgroup_version', 'docker_executable', 'docker_executable_sha256'):
        if not isinstance(metadata[key], str) or not metadata[key]:
            raise ValueError('Incomplete isolated-code metadata: '+key)
    for key in ('security_options', 'repo_digests', 'image_environment'):
        if type(metadata[key]) is not list or not all(type(item) is str for item in metadata[key]):
            raise ValueError('Invalid isolated-code metadata: '+key)
    if ('name=seccomp,profile=builtin' not in metadata['security_options']
            or not any(item.endswith('@'+executor.PINNED_IMAGE) for item in metadata['repo_digests'])):
        raise ValueError('Required cached image/seccomp metadata is missing')
    executable = Path(metadata['docker_executable'])
    if not executable.is_file() or _hash(executable.read_bytes()) != metadata['docker_executable_sha256']:
        raise ValueError('Docker executable changed after profile freeze')
    return limits


def runner_for_profile(profile):
    """Recheck exact pinned metadata inside run(), before container creation too."""
    from .code_executor import IsolatedPythonRunner, IsolationError
    profile_configuration(profile)
    pinned = deepcopy(profile['metadata'])

    class PinnedRunner(IsolatedPythonRunner):
        def _preflight(self, config):
            metadata = super()._preflight(config)
            if metadata != pinned:
                raise IsolationError('Isolated-code metadata changed after freeze; execution withheld')
            return metadata

    return PinnedRunner(image=pinned['image_id'], endpoint=pinned['endpoint'],
                        docker=pinned['docker_executable'])


def validate_code_profile(profile):
    """Metadata only, required before actor launch and private execution."""
    runner = runner_for_profile(profile)
    runner.preflight()
    return runner


def grade_candidate(trial, examples):
    """Only inputs enter runner; compare private truth after verified removal."""
    from .code_executor import _strict_json
    from .harness import outcome_equal, write_new
    if trial.active:
        raise RuntimeError('Grade only after actor has stopped')
    report = {'status': 'infrastructure_ungraded', 'error': None}
    evidence = {}
    try:
        profile = trial.setup.get('isolated_code_profile')
        limits = profile_configuration(profile)
        runner = validate_code_profile(profile)
        candidate = trial.actor_root/'solution.py'
        if candidate.is_symlink() or not candidate.is_file():
            report.update(status='missing_candidate', error='Missing regular solution.py')
        else:
            with candidate.open('rb') as source:
                code = source.read(100001)
            if not 0 < len(code) <= 100000:
                raise ValueError('Candidate must be 1..100000 UTF-8 bytes')
            code.decode('utf-8')
            inputs = [example['input'] for example in examples]
            execution = runner.run(code, inputs, limits)
            receipt = execution.receipt
            evidence = {'receipt': receipt, 'stdout_utf8': execution.stdout.decode('utf-8', errors='replace'),
                        'stderr_utf8': execution.stderr.decode('utf-8', errors='replace'),
                        'execution_error': execution.error}
            state = receipt.get('state', {})
            if (receipt.get('stopped_confirmed') is not True or receipt.get('removed_confirmed') is not True
                    or state.get('Running') is not False or state.get('Pid') != 0
                    or state.get('Paused') or state.get('Restarting')
                    or receipt.get('preflight') != profile['metadata']
                    or receipt.get('candidate_sha256') != _hash(code)
                    or receipt.get('driver_sha256') != profile['driver_sha256']
                    or receipt.get('inputs_sha256') != _hash(json.dumps(inputs, ensure_ascii=False, allow_nan=False).encode('utf-8'))):
                raise RuntimeError('Missing exact post-stop isolation receipt; private comparison withheld')
            if execution.error is not None:
                # A stopped candidate's resource/runtime/protocol failure is an
                # observed attempt. Attach transport with exit0 is infrastructure.
                candidate_fault = (receipt.get('wall_timeout') or receipt.get('output_limit')
                                   or state.get('ExitCode') != 0 or execution.error.startswith('Invalid candidate result:'))
                report.update(status='candidate_failure' if candidate_fault else 'infrastructure_ungraded',
                              error=execution.error)
            else:
                actuals = _strict_json(execution.stdout)
                if (type(actuals) is not list or len(actuals) != len(examples)
                        or not outcome_equal(actuals, execution.actuals)):
                    raise RuntimeError('Executor actuals do not match bounded stdout; private comparison withheld')
                # The first access to private expected results happens after
                # actor stop, complete execution and exact container stop proof.
                matches = [outcome_equal(actual, example['expected']) for actual, example in zip(actuals, examples)]
                report.update(status='passed' if all(matches) else 'wrong_answer', cases=len(matches),
                              matching_cases=sum(matches))
    except Exception as exc:
        report.update(status='infrastructure_ungraded', error=type(exc).__name__+': '+str(exc))
    # Preserve every grade attempt; never overwrite an earlier operator receipt.
    index = 1
    while (trial.private_root/f'code-execution-{index:04d}.json').exists():
        index += 1
    path = trial.private_root/f'code-execution-{index:04d}.json'
    write_new(path, {**evidence, 'grading': report})
    report['evidence_file'] = path.relative_to(trial.root).as_posix()
    return report
