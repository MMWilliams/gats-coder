"""Standalone, fail-closed Docker execution of Python solve(payload) candidates.

No integration or grading lives here. Candidate output is untrusted JSON data;
an execution receipt never establishes task correctness. No host-Python fallback,
image pulls, daemon starts, expected answers, or host artifact ingestion.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid


PINNED_IMAGE = 'sha256:cdbd05fb6f457ca275ff51ce00d93d865ca0b6a25f5ffb08262d94f6835771e5'
LOCAL_ENDPOINT = 'npipe:////./pipe/dockerDesktopLinuxEngine' if os.name == 'nt' else 'unix:///var/run/docker.sock'
LABEL = 'ledger.code-executor.run'
DRIVER = '''import contextlib, importlib.util, json, sys
with open('/input/inputs.json', encoding='utf-8') as source:
    payloads = json.load(source)
with contextlib.redirect_stdout(sys.stderr):
    spec = importlib.util.spec_from_file_location('candidate', '/input/candidate.py')
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
    actuals = [candidate.solve(payload) for payload in payloads]
sys.stdout.write(json.dumps(actuals, ensure_ascii=False, allow_nan=False))
sys.stdout.flush()
'''
ENTRYPOINT = ['/usr/bin/env']
COMMAND = ['-i', 'PATH=/usr/local/bin:/usr/bin:/bin', 'LANG=C.UTF-8',
           'HOME=/work', 'TMPDIR=/tmp', 'python3', '-I', '-B', '/input/driver.py']


class IsolationError(RuntimeError):
    """No usable candidate result exists when setup/lifecycle proof fails."""


@dataclass(frozen=True)
class Limits:
    wall_seconds: float = 20
    cpu_seconds: int = 5
    cpus: float = 1
    memory_mb: int = 128
    pids: int = 32
    tmpfs_mb: int = 8
    stdout_bytes: int = 262144
    stderr_bytes: int = 65536

    def validate(self):
        for key, maximum in (('wall_seconds', 300), ('cpus', 2)):
            value = getattr(self, key)
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= maximum:
                raise ValueError('Invalid '+key)
        if self.cpus < .01 or not float(self.cpus*1e9).is_integer():
            raise ValueError('cpus must be at least .01 and use integral nanocpus')
        for key, lower, upper in (('cpu_seconds', 1, 300), ('memory_mb', 32, 512),
                                  ('pids', 8, 64), ('tmpfs_mb', 1, 64),
                                  ('stdout_bytes', 128, 1048576), ('stderr_bytes', 128, 262144)):
            value = getattr(self, key)
            if type(value) is not int or not lower <= value <= upper:
                raise ValueError('Invalid '+key)


@dataclass(frozen=True)
class Execution:
    actuals: list | None
    stdout: bytes
    stderr: bytes
    receipt: dict
    error: str | None

    @property
    def ok(self):
        """Execution/protocol success only, never semantic grading."""
        return self.error is None


@dataclass
class _CLI:
    code: int
    stdout: bytes
    stderr: bytes
    timed_out: bool = False
    output_exceeded: bool = False
    observed: dict = field(default_factory=dict)


def _strict_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key')
            result[key] = value
        return result
    def constant(value):
        raise ValueError('Nonfinite JSON number')
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=unique, parse_constant=constant)
    # An exponent such as 1e999 bypasses parse_constant but is still not finite.
    json.dumps(value, allow_nan=False)
    return value


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _json_value(value):
    """Reject Python-only values whose serialization would alter input facts."""
    if type(value) is dict:
        return all(type(key) is str and _json_value(item) for key, item in value.items())
    if type(value) is list:
        return all(_json_value(item) for item in value)
    return (value is None or type(value) in (str, bool, int)
            or type(value) is float and math.isfinite(value))


class IsolatedPythonRunner:
    def __init__(self, *, image=PINNED_IMAGE, endpoint=LOCAL_ENDPOINT,
                 docker=None, staging_parent=None):
        if image != PINNED_IMAGE:
            raise ValueError('Only the verified pinned cached image is supported')
        if endpoint != LOCAL_ENDPOINT:
            raise ValueError('Only the explicit local Docker endpoint is supported')
        self.image = image
        self.endpoint = endpoint
        self.docker = str(Path(docker or shutil.which('docker') or '').resolve())
        if not Path(self.docker).is_file():
            raise IsolationError('Docker executable is unavailable; no fallback')
        self.parent = Path(staging_parent or tempfile.gettempdir()).resolve()
        if not self.parent.is_dir() or ',' in str(self.parent):
            raise ValueError('Staging parent must be an existing path without commas')

    def _cli(self, config, args, *, seconds=10, stdout_limit=1048576, stderr_limit=65536):
        # Empty Docker config prevents inherited registry/proxy settings from
        # becoming container environment. Explicit endpoint excludes contexts.
        env = {k: v for k, v in os.environ.items() if k.upper() in
               {'PATH', 'SYSTEMROOT', 'WINDIR', 'PATHEXT', 'TEMP', 'TMP'}}
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        proc = subprocess.Popen([self.docker, '--host', self.endpoint, '--config', str(config), *args],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=env, cwd=config.parent, creationflags=flags)
        exceeded = threading.Event()
        collected = {'stdout': bytearray(), 'stderr': bytearray()}
        observed = {'stdout': 0, 'stderr': 0}

        def drain(pipe, name, limit):
            try:
                while True:
                    chunk = pipe.read(4096)
                    if not chunk:
                        return
                    observed[name] += len(chunk)
                    remaining = limit-len(collected[name])
                    if remaining > 0:
                        collected[name].extend(chunk[:remaining])
                    if observed[name] > limit:
                        exceeded.set()
            finally:
                pipe.close()

        threads = [threading.Thread(target=drain, args=(pipe, name, limit), daemon=True)
                   for pipe, name, limit in ((proc.stdout, 'stdout', stdout_limit), (proc.stderr, 'stderr', stderr_limit))]
        for thread in threads:
            thread.start()
        deadline = time.monotonic()+seconds
        timed_out = False
        try:
            while proc.poll() is None:
                if exceeded.is_set() or time.monotonic() >= deadline:
                    timed_out = not exceeded.is_set()
                    proc.kill()
                    break
                try:
                    proc.wait(timeout=.02)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)
            for thread in threads:
                thread.join(timeout=5)
            if any(thread.is_alive() for thread in threads):
                raise IsolationError('Docker transport pipes did not close')
        return _CLI(proc.returncode, bytes(collected['stdout']), bytes(collected['stderr']),
                    timed_out, exceeded.is_set(), observed)

    def _json_cli(self, config, args):
        result = self._cli(config, args)
        if result.code or result.timed_out or result.output_exceeded:
            raise IsolationError('Docker metadata command failed: '+args[0])
        try:
            return _strict_json(result.stdout)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise IsolationError('Invalid Docker metadata') from exc

    def _preflight(self, config):
        info = self._json_cli(config, ['info', '--format', '{{json .}}'])
        if (info.get('OSType') != 'linux' or not all(info.get(k) is True for k in
                ('MemoryLimit', 'SwapLimit', 'PidsLimit', 'CpuCfsPeriod', 'CpuCfsQuota'))
                or not any('name=seccomp,profile=builtin' == value for value in info.get('SecurityOptions', []))):
            raise IsolationError('Linux daemon with resource limits and builtin seccomp is required')
        image = self._json_cli(config, ['image', 'inspect', self.image])[0]
        if image.get('Id') != self.image or image.get('Os') != 'linux' or not any(
                x.endswith('@'+self.image) for x in image.get('RepoDigests', [])):
            raise IsolationError('Cached image identity differs from pinned image')
        return {'endpoint': self.endpoint, 'server_version': info['ServerVersion'],
                'kernel_version': info['KernelVersion'], 'cgroup_version': info.get('CgroupVersion'),
                'security_options': info['SecurityOptions'], 'image_id': image['Id'],
                'repo_digests': image['RepoDigests'], 'image_environment': image['Config'].get('Env', []),
                'docker_executable': self.docker, 'docker_executable_sha256': _hash(Path(self.docker).read_bytes())}

    def preflight(self):
        """Metadata only. Never starts a container, service, pull or model."""
        with tempfile.TemporaryDirectory(prefix='ledger-code-', dir=self.parent) as name:
            root = Path(name).resolve()
            if root.parent != self.parent:
                raise IsolationError('Temporary directory escaped intended parent')
            config = root/'docker-config'; config.mkdir()
            return self._preflight(config)

    def _inspect(self, config, reference, name, token):
        value = self._json_cli(config, ['container', 'inspect', reference])[0]
        if (not re.fullmatch('[0-9a-f]{64}', value.get('Id', ''))
                or value.get('Name') != '/'+name
                or value.get('Config', {}).get('Labels', {}).get(LABEL) != token):
            raise IsolationError('Container ownership could not be confirmed')
        return value

    def _verify_policy(self, value, stage, limits, preflight):
        h = value['HostConfig']; c = value['Config']; mounts = value['Mounts']
        expected_tmpfs = {path: self._tmpfs(limits) for path in ('/work', '/tmp')}
        mount = mounts[0] if len(mounts) == 1 else {}
        # Require the daemon's actual and requested mount sources to agree with
        # the dedicated directory. Unknown path translations fail closed.
        request_mounts = h.get('Mounts') or []
        original = request_mounts[0] if len(request_mounts) == 1 else {}
        good = (value.get('Image') == self.image and c.get('Image') == self.image
                and c.get('User') == '1000:1000' and c.get('WorkingDir') == '/work'
                and c.get('Entrypoint') == ENTRYPOINT and c.get('Cmd') == COMMAND
                and c.get('Env') == preflight['image_environment']
                and h.get('NetworkMode') == 'none' and h.get('ReadonlyRootfs') is True
                and h.get('Privileged') is False and h.get('CapDrop') == ['ALL']
                and h.get('CapAdd') in (None, []) and h.get('SecurityOpt') == ['no-new-privileges']
                and h.get('Memory') == limits.memory_mb*1048576
                and h.get('MemorySwap') == limits.memory_mb*1048576
                and h.get('PidsLimit') == limits.pids and h.get('NanoCpus') == int(limits.cpus*1e9)
                and h.get('Tmpfs') == expected_tmpfs and h.get('IpcMode') == 'none'
                and h.get('PidMode') == '' and h.get('UTSMode') == '' and h.get('Runtime') == 'runc'
                and h.get('Devices') in (None, []) and h.get('DeviceRequests') in (None, [])
                and h.get('Binds') in (None, []) and h.get('VolumesFrom') in (None, [])
                and h.get('LogConfig', {}).get('Type') == 'none'
                and h.get('RestartPolicy', {}).get('Name') == 'no'
                and h.get('Ulimits') == [{'Name': 'cpu', 'Hard': limits.cpu_seconds, 'Soft': limits.cpu_seconds},
                                         {'Name': 'nofile', 'Hard': 64, 'Soft': 64}]
                and original.get('Type') == 'bind' and original.get('Source') == str(stage)
                and original.get('Target') == '/input' and original.get('ReadOnly') is True
                and mount.get('Type') == 'bind' and mount.get('Destination') == '/input'
                and mount.get('Source') == str(stage)
                and mount.get('RW') is False and mount.get('Propagation') == 'rprivate')
        if not good:
            raise IsolationError('Created container does not match the required isolation policy')

    @staticmethod
    def _tmpfs(limits):
        return f'rw,noexec,nosuid,nodev,size={limits.tmpfs_mb}m,uid=1000,gid=1000,mode=700'

    def _stop(self, config, value, name, token):
        cid = value['Id']
        current = self._inspect(config, cid, name, token)
        if current['State']['Running'] or current['State'].get('Paused'):
            self._cli(config, ['container', 'kill', '--signal', 'KILL', cid])
            self._cli(config, ['container', 'wait', cid])
            current = self._inspect(config, cid, name, token)
        state = current['State']
        if state['Running'] or state.get('Paused') or state.get('Restarting') or state.get('Pid') != 0:
            raise IsolationError('Owned container stop could not be confirmed; no results returned')
        return current

    def run(self, candidate_bytes, input_payloads, limits=Limits()):
        """Execute one candidate; no expected values are accepted by this API."""
        limits.validate()
        if not isinstance(candidate_bytes, bytes) or not 0 < len(candidate_bytes) <= 100000:
            raise ValueError('Candidate must be 1..100000 UTF-8 bytes')
        candidate_bytes.decode('utf-8')
        if type(input_payloads) is not list or not 1 <= len(input_payloads) <= 100:
            raise ValueError('Provide 1..100 JSON input payloads')
        try:
            if not _json_value(input_payloads):
                raise ValueError('Input payloads must contain only canonical JSON values and string keys')
        except RecursionError as exc:
            raise ValueError('Input payload nesting is too deep or cyclic') from exc
        inputs = json.dumps(input_payloads, ensure_ascii=False, allow_nan=False).encode('utf-8')
        if len(inputs) > 1048576:
            raise ValueError('Input payloads exceed 1 MiB')
        with tempfile.TemporaryDirectory(prefix='ledger-code-', dir=self.parent) as directory:
            root = Path(directory).resolve()
            if root.parent != self.parent:
                raise IsolationError('Temporary directory escaped intended parent')
            config = root/'docker-config'; config.mkdir()
            stage = root/'public'; stage.mkdir()
            for name, content in {'candidate.py': candidate_bytes, 'inputs.json': inputs,
                                  'driver.py': DRIVER.encode('utf-8')}.items():
                (stage/name).write_bytes(content)
            metadata = self._preflight(config)
            token = uuid.uuid4().hex; name = 'ledger-code-'+token
            value = None; result = None; stopped = None; started = time.monotonic()
            args = ['container', 'create', '--pull=never', '--name', name, '--label', LABEL+'='+token,
                    '--network', 'none', '--user', '1000:1000', '--read-only', '--cap-drop', 'ALL',
                    '--security-opt', 'no-new-privileges', '--runtime', 'runc', '--ipc', 'none',
                    '--cpus', str(limits.cpus), '--memory', str(limits.memory_mb*1048576),
                    '--memory-swap', str(limits.memory_mb*1048576), '--pids-limit', str(limits.pids),
                    '--ulimit', f'cpu={limits.cpu_seconds}:{limits.cpu_seconds}', '--ulimit', 'nofile=64:64',
                    '--tmpfs', '/work:'+self._tmpfs(limits), '--tmpfs', '/tmp:'+self._tmpfs(limits),
                    '--log-driver', 'none', '--restart', 'no', '--workdir', '/work',
                    '--mount', f'type=bind,src={stage},dst=/input,readonly,bind-propagation=rprivate',
                    '--entrypoint', ENTRYPOINT[0], self.image, *COMMAND]
            try:
                created = self._cli(config, args)
                # Inspect by unique name even if create returned no ID or timed
                # out, so an ambiguous create never authorizes unrelated cleanup.
                value = self._inspect(config, name, name, token)
                if created.code or created.timed_out or created.output_exceeded or created.stdout.strip().decode('ascii') != value['Id']:
                    raise IsolationError('Container creation did not return its confirmed full ID')
                self._verify_policy(value, stage, limits, metadata)
                if value['State']['Status'] != 'created' or value['State']['Running'] or value['State']['Pid'] != 0:
                    raise IsolationError('New container was already started; refusing candidate execution')
                result = self._cli(config, ['container', 'start', '--attach', value['Id']],
                                   seconds=limits.wall_seconds, stdout_limit=limits.stdout_bytes,
                                   stderr_limit=limits.stderr_bytes)
            finally:
                if value is None:
                    # A failed inspect can still follow a completed create.
                    # Failure to establish ownership/stop is an error, never a
                    # host fallback or permission to remove arbitrary containers.
                    value = self._inspect(config, name, name, token)
                stopped = self._stop(config, value, name, token)
                removed = self._cli(config, ['container', 'rm', stopped['Id']])
                if removed.code or removed.timed_out or removed.output_exceeded:
                    raise IsolationError('Owned stopped container cleanup failed; no results returned')
                remaining = self._cli(config, ['container', 'ls', '--all', '--no-trunc',
                    '--filter', 'label='+LABEL+'='+token, '--format', '{{.ID}}'])
                if remaining.code or remaining.timed_out or remaining.output_exceeded or remaining.stdout.strip():
                    raise IsolationError('Owned container removal could not be independently confirmed')
            self._verify_policy(stopped, stage, limits, metadata)
            receipt = {'container_id': stopped['Id'], 'owned_name': name, 'run_token': token,
                       'image_id': stopped['Image'], 'preflight': metadata,
                       'created_inspect': value, 'stopped_inspect': stopped,
                       'stopped_confirmed': True, 'removed_confirmed': True,
                       'state': stopped['State'], 'policy': stopped['HostConfig'],
                       'mounts': stopped['Mounts'], 'seconds': time.monotonic()-started,
                       'candidate_sha256': _hash(candidate_bytes), 'inputs_sha256': _hash(inputs),
                       'driver_sha256': _hash(DRIVER.encode('utf-8')),
                       'stdout_sha256': _hash(result.stdout), 'stderr_sha256': _hash(result.stderr),
                       'observed_output_bytes': result.observed,
                       'wall_timeout': result.timed_out, 'output_limit': result.output_exceeded,
                       'scope': 'Execution/protocol receipt only; correctness remains parent-private grading'}
            error = ('Output byte limit exceeded' if result.output_exceeded else
                     'Candidate wall deadline exceeded' if result.timed_out else
                     'Candidate exited unsuccessfully' if stopped['State']['ExitCode'] != 0 else
                     'Docker attach transport exited unsuccessfully' if result.code != 0 else None)
            actuals = None
            if error is None:
                try:
                    actuals = _strict_json(result.stdout)
                    if type(actuals) is not list or len(actuals) != len(input_payloads):
                        raise ValueError('Expected one JSON array result per input payload')
                except (ValueError, UnicodeError, RecursionError) as exc:
                    error = 'Invalid candidate result: '+str(exc)
                    actuals = None
            return Execution(actuals, result.stdout, result.stderr, receipt, error)
