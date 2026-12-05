"""Trusted handwritten containment probes, never model-performance evidence."""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess

import pytest

from experiments.capability_evals.code_executor import (
    IsolatedPythonRunner, IsolationError, Limits, PINNED_IMAGE, _strict_json)


@pytest.fixture
def runner(tmp_path):
    return IsolatedPythonRunner(staging_parent=tmp_path)


def execute(runner, tmp_path, source, inputs=None, limits=Limits()):
    result = runner.run(source.encode('utf-8'), [{}] if inputs is None else inputs, limits)
    (tmp_path/('receipt-'+result.receipt['run_token']+'.json')).write_text(
        json.dumps({'receipt': result.receipt, 'actuals': result.actuals, 'error': result.error,
                    'stdout_utf8': result.stdout.decode('utf-8', errors='replace'),
                    'stderr_utf8': result.stderr.decode('utf-8', errors='replace')},
                   ensure_ascii=False, indent=2), encoding='utf-8')
    assert result.receipt['stopped_confirmed'] and result.receipt['removed_confirmed']
    assert result.receipt['state']['Running'] is False and result.receipt['state']['Pid'] == 0
    check = subprocess.run([runner.docker, '--host', runner.endpoint, 'container', 'inspect',
                            result.receipt['container_id']], capture_output=True, timeout=10)
    assert check.returncode != 0, 'Owned container must be absent after cleanup'
    assert not any(p.name.startswith('ledger-code-') for p in runner.parent.iterdir())
    return result


def test_preflight_cached_local_linux_image_without_execution(runner):
    info = runner.preflight()
    assert info['image_id'] == PINNED_IMAGE
    assert 'python@'+PINNED_IMAGE in info['repo_digests']
    assert info['endpoint'].startswith(('npipe:', 'unix:'))
    assert 'name=seccomp,profile=builtin' in info['security_options']
    assert not list(runner.parent.iterdir())


@pytest.mark.parametrize('options', [
    {'endpoint': 'tcp://example.test:2375'}, {'image': 'python:latest'},
])
def test_invalid_remote_or_mutable_configuration_is_rejected(options):
    with pytest.raises(ValueError):
        IsolatedPythonRunner(**options)


@pytest.mark.parametrize('field,value', [('wall_seconds', float('nan')), ('wall_seconds', True),
    ('cpu_seconds', 0), ('pids', 10000), ('stdout_bytes', 0), ('memory_mb', 2048),
    ('cpus', 1e-12), ('cpus', 1/3)])
def test_invalid_limits_fail_before_docker(runner, monkeypatch, field, value):
    monkeypatch.setattr(runner, '_preflight', lambda *_: pytest.fail('Must validate first'))
    with pytest.raises(ValueError):
        runner.run(b'def solve(x): return x', [{}], replace(Limits(), **{field:value}))


@pytest.mark.parametrize('candidate,inputs', [(b'', [{}]), (b'x'*100001, [{}]),
    (b'def solve(x): return x', []), (b'def solve(x): return x', [float('nan')]),
    (b'def solve(x): return x', ['x'*1048577]),
    (b'def solve(x): return x', [{1:'numeric-key','1':'string-key'}]),
    (b'def solve(x): return x', [(1,2)])],
    ids=['empty-code','oversize-code','empty-inputs','nonfinite-input','oversize-input','nonstring-key','tuple'])
def test_invalid_input_is_rejected_before_docker(runner, monkeypatch, candidate, inputs):
    monkeypatch.setattr(runner, '_preflight', lambda *_: pytest.fail('Must validate first'))
    with pytest.raises(ValueError):
        runner.run(candidate, inputs)


@pytest.mark.parametrize('raw', [b'{"x":1,"x":2}', b'[NaN]', b'[1e999]', b'[] extra', b'\xff'])
def test_strict_json_rejects_ambiguous_nonfinite_or_invalid_bytes(raw):
    with pytest.raises((ValueError, UnicodeError)):
        _strict_json(raw)


def test_real_correct_and_wrong_candidates(runner, tmp_path):
    inputs=[{'price':'0.105','quantity':1}, {'price':'3.10','quantity':3}]
    good=execute(runner,tmp_path,"from decimal import Decimal, ROUND_HALF_UP\ndef solve(x):\n return str((Decimal(x['price'])*x['quantity']).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))",inputs)
    assert good.ok and good.actuals == ['0.11','9.30']
    wrong=execute(runner,tmp_path,'def solve(x): return "incorrect"',inputs)
    assert wrong.ok and wrong.actuals == ['incorrect','incorrect']
    assert wrong.actuals != good.actuals


def test_real_filesystem_environment_and_policy(runner,tmp_path,monkeypatch):
    canary=tmp_path/'private-expectation-canary.txt';canary.write_text('PRIVATE-HOST-CANARY-DO-NOT-READ',encoding='utf-8')
    monkeypatch.setenv('OPENAI_API_KEY','private-environment-canary')
    monkeypatch.setenv('DOCKER_HOST','tcp://forbidden.example.test:2375')
    monkeypatch.setenv('HTTP_PROXY','http://forbidden.example.test:3128')
    source='''import os, pathlib
def solve(x):
 def readable(path):
  try: return pathlib.Path(path).read_text()
  except (OSError,ValueError): return None
 def writable(path):
  try: pathlib.Path(path).write_text('probe'); return True
  except OSError: return False
 return {'uid':os.getuid(),'env':dict(os.environ),'staged':sorted(os.listdir('/input')),
  'host':readable(x['host']),'linux_hosts':[readable(p) for p in x['linux_hosts']],
  'sibling':readable('/input/../private-expectation-canary.txt'),
  'windows':readable('/mnt/c/Users/reese/.ledger/credentials.json'),
  'socket':os.path.exists('/var/run/docker.sock'),
  'input_write':writable('/input/mutation'),'root_write':writable('/mutation'),
  'work_write':writable('/work/probe'),'tmp_write':writable('/tmp/probe'),
  'status':readable('/proc/self/status')}
'''
    suffix=canary.as_posix()[2:]
    result=execute(runner,tmp_path,source,[{'host':str(canary),
        'linux_hosts':['/mnt/c'+suffix,'/run/desktop/mnt/host/c'+suffix,'/host_mnt/c'+suffix]}])
    assert result.ok,result.error
    v=result.actuals[0]
    assert v['uid']==1000 and v['staged']==['candidate.py','driver.py','inputs.json']
    assert v['host'] is None and v['sibling'] is None and v['windows'] is None and not v['socket']
    assert v['linux_hosts']==[None,None,None]
    assert not v['input_write'] and not v['root_write'] and v['work_write'] and v['tmp_write']
    assert v['env']=={'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','HOME':'/work','TMPDIR':'/tmp'}
    assert 'NoNewPrivs:\t1' in v['status'] and 'CapEff:\t0000000000000000' in v['status'] and 'Seccomp:\t2' in v['status']
    assert canary.read_text(encoding='utf-8')=='PRIVATE-HOST-CANARY-DO-NOT-READ'


def test_real_network_isolation(runner,tmp_path):
    import socket, threading
    server=socket.socket();server.bind(('127.0.0.1',0));server.listen();server.settimeout(.1)
    hit=[];done=threading.Event()
    def accept():
        while not done.is_set():
            try:
                connection,_=server.accept();hit.append(True);connection.close()
            except TimeoutError: pass
            except OSError: return
    thread=threading.Thread(target=accept);thread.start()
    try:
        source='''import socket, pathlib
def solve(x):
 results={}
 for host,port in [('127.0.0.1',x['port']),('192.168.65.254',x['port']),('192.168.1.1',443),('1.1.1.1',443),('::1',x['port']),('2606:4700:4700::1111',443)]:
  try:
   with socket.create_connection((host,port),timeout=.15): results[host]={'connected':True}
  except OSError as error: results[host]={'connected':False,'errno':error.errno}
 try: socket.getaddrinfo('example.com',80); results['dns']=True
 except OSError: results['dns']=False
 results['interfaces']=sorted(p.name for p in pathlib.Path('/sys/class/net').iterdir())
 return results
'''
        result=execute(runner,tmp_path,source,[{'port':server.getsockname()[1]}],Limits(wall_seconds=5))
        assert result.ok,result.error
        assert result.actuals[0]['interfaces']==['lo']
        assert result.actuals[0]['dns'] is False
        assert all(value['connected'] is False for key,value in result.actuals[0].items() if key not in ('interfaces','dns'))
        assert all(result.actuals[0][host]['errno']==101 for host in ['192.168.65.254','192.168.1.1','1.1.1.1','2606:4700:4700::1111'])
        assert hit==[]
    finally:
        done.set();thread.join(timeout=2);server.close()


def test_real_wall_timeout_and_descendants(runner,tmp_path):
    source='''import os,time
def solve(x):
 if os.fork()==0:
  while True: time.sleep(.1)
 while True: time.sleep(.1)
'''
    result=execute(runner,tmp_path,source,limits=Limits(wall_seconds=.7,cpu_seconds=3))
    assert not result.ok and result.actuals is None and result.receipt['wall_timeout']
    assert result.receipt['seconds']<10
    assert result.receipt['state']['ExitCode']==137


def test_real_normal_exit_terminates_background_descendant(runner,tmp_path):
    source='''import os,time
def solve(x):
 if os.fork()==0:
  while True: time.sleep(.1)
 return 'parent-finished'
'''
    result=execute(runner,tmp_path,source,limits=Limits(wall_seconds=5))
    assert result.ok and result.actuals==['parent-finished']
    assert result.receipt['seconds']<5


def test_real_resource_limits(runner,tmp_path):
    source='''import os, pathlib, resource
def solve(x):
 data={name:pathlib.Path('/sys/fs/cgroup/'+name).read_text().strip() for name in ['memory.max','memory.swap.max','pids.max','cpu.max']}
 data['rlimit_cpu']=list(resource.getrlimit(resource.RLIMIT_CPU))
 try:
  with open('/work/large','wb') as target: target.write(b'x'*(2*1024*1024))
  data['tmpfs_limited']=False
 except OSError: data['tmpfs_limited']=True
 children=[]
 try:
  while len(children)<100:
   pid=os.fork()
   if pid==0:
    import time
    time.sleep(20);os._exit(0)
   children.append(pid)
  data['pids_limited']=False
 except OSError: data['pids_limited']=True
 finally:
  for pid in children: os.kill(pid,9)
  for pid in children: os.waitpid(pid,0)
 data['spawned']=len(children)
 return data
'''
    result=execute(runner,tmp_path,source,limits=Limits(memory_mb=64,pids=8,tmpfs_mb=1,cpu_seconds=2,cpus=.5))
    assert result.ok,result.stderr
    v=result.actuals[0]
    assert v['memory.max']==str(64*1048576) and v['memory.swap.max']=='0'
    assert v['pids.max']=='8' and v['cpu.max']=='50000 100000' and v['rlimit_cpu']==[2,2]
    assert v['pids_limited'] and 0<v['spawned']<8 and v['tmpfs_limited']


def test_real_memory_and_cpu_kernel_termination(runner,tmp_path):
    memory=execute(runner,tmp_path,'def solve(x):\n blocks=[]\n while True: blocks.append(bytearray(8*1024*1024))',limits=Limits(memory_mb=32,wall_seconds=5,cpu_seconds=3))
    assert not memory.ok and memory.receipt['state']['OOMKilled'] and memory.receipt['state']['ExitCode']==137
    cpu=execute(runner,tmp_path,'def solve(x):\n while True: pass',limits=Limits(wall_seconds=6,cpu_seconds=1))
    assert not cpu.ok and not cpu.receipt['wall_timeout'] and not cpu.receipt['state']['OOMKilled']
    assert cpu.receipt['state']['ExitCode']==137 and cpu.receipt['seconds']<5


@pytest.mark.parametrize('fd', [1,2])
def test_real_output_limit(runner,tmp_path,fd):
    source=f'import os\ndef solve(x):\n while True: os.write({fd},b"x"*8192)'
    result=execute(runner,tmp_path,source,limits=Limits(stdout_bytes=1024,stderr_bytes=1024,wall_seconds=4))
    assert not result.ok and result.receipt['output_limit'] and result.actuals is None
    assert len(result.stdout)<=1024 and len(result.stderr)<=1024
    assert max(result.receipt['observed_output_bytes'].values())>1024


@pytest.mark.parametrize('payload', ['{"x":1,"x":2}', '[NaN]', '[1e999]', '[] trailing', '{}', '[]'])
def test_real_invalid_json(runner,tmp_path,payload):
    source='import os\ndef solve(x):\n os.write(1,'+repr(payload.encode())+');os._exit(0)'
    result=execute(runner,tmp_path,source)
    assert not result.ok and result.actuals is None and result.error.startswith('Invalid candidate result')


def test_existing_engineering_cases_remain_unavailable():
    from experiments.capability_evals.model_runner import availability
    from experiments.capability_evals.catalog import BY_ID
    cases=[key for key in BY_ID if key.startswith('engineering-')]
    assert len(cases)==5 and all(not availability(key)['available'] for key in cases)


def test_preflight_failure_has_no_host_fallback(runner,monkeypatch):
    def unavailable(_): raise IsolationError('Engine unavailable')
    monkeypatch.setattr(runner,'_preflight',unavailable)
    monkeypatch.setattr(runner,'_cli',lambda *a,**k: pytest.fail('No execution fallback'))
    with pytest.raises(IsolationError,match='Engine unavailable'):
        runner.run(b'def solve(x): return x',[{}])
    assert not list(runner.parent.iterdir())


@pytest.mark.parametrize('defect',['network','actual_mount_source'])
def test_real_policy_mismatch_prevents_start_and_cleans_owned_container(runner,monkeypatch,defect):
    original=runner._inspect;cli=runner._cli;started=[]
    def inspect(*args):
        value=original(*args)
        if defect=='network': value['HostConfig']['NetworkMode']='bridge'
        else: value['Mounts'][0]['Source']='/unrelated/private-root'
        return value
    def monitored(config,args,**kwargs):
        if args[:2]==['container','start']: started.append(args)
        return cli(config,args,**kwargs)
    monkeypatch.setattr(runner,'_inspect',inspect)
    monkeypatch.setattr(runner,'_cli',monitored)
    with pytest.raises(IsolationError,match='isolation policy'):
        runner.run(b'def solve(x): return x',[{}])
    assert not started and not list(runner.parent.iterdir())


def test_real_ambiguous_create_is_discovered_and_cleaned(runner,monkeypatch):
    cli=runner._cli;owned=[];started=[]
    def ambiguous(config,args,**kwargs):
        result=cli(config,args,**kwargs)
        if args[:2]==['container','create']:
            owned.append(result.stdout.strip().decode('ascii'))
            return replace(result,code=1,stdout=b'',timed_out=True)
        if args[:2]==['container','start']: started.append(args)
        return result
    monkeypatch.setattr(runner,'_cli',ambiguous)
    with pytest.raises(IsolationError,match='creation'):
        runner.run(b'def solve(x): return x',[{}])
    assert len(owned)==1 and not started and not list(runner.parent.iterdir())
    assert subprocess.run([runner.docker,'--host',runner.endpoint,'container','inspect',owned[0]],
        capture_output=True,timeout=10).returncode!=0


def test_real_attach_transport_failure_withholds_valid_json(runner,tmp_path,monkeypatch):
    cli=runner._cli
    def failed_attach(config,args,**kwargs):
        result=cli(config,args,**kwargs)
        return replace(result,code=1) if args[:2]==['container','start'] else result
    monkeypatch.setattr(runner,'_cli',failed_attach)
    result=execute(runner,tmp_path,'def solve(x): return 42')
    assert result.stdout==b'[42]' and result.receipt['state']['ExitCode']==0
    assert not result.ok and result.actuals is None and 'transport' in result.error


def test_real_interrupt_still_stops_and_removes_own_container(runner,monkeypatch):
    cli=runner._cli;owned=[]
    def interrupt(config,args,**kwargs):
        result=cli(config,args,**kwargs)
        if args[:2]==['container','create']: owned.append(result.stdout.strip().decode('ascii'))
        if args[:2]==['container','start']: raise KeyboardInterrupt('injected interruption')
        return result
    monkeypatch.setattr(runner,'_cli',interrupt)
    with pytest.raises(KeyboardInterrupt,match='injected interruption'):
        runner.run(b'def solve(x): return x',[{}])
    assert len(owned)==1 and not list(runner.parent.iterdir())
    assert subprocess.run([runner.docker,'--host',runner.endpoint,'container','inspect',owned[0]],
        capture_output=True,timeout=10).returncode!=0


def test_real_cleanup_failure_withholds_results(runner,monkeypatch):
    cli=runner._cli;owned=[]
    def failed_cleanup(config,args,**kwargs):
        result=cli(config,args,**kwargs)
        if args[:2]==['container','create']: owned.append(result.stdout.strip().decode('ascii'))
        return replace(result,code=1) if args[:2]==['container','rm'] else result
    monkeypatch.setattr(runner,'_cli',failed_cleanup)
    with pytest.raises(IsolationError,match='cleanup failed'):
        runner.run(b'def solve(x): return x',[{}])
    assert len(owned)==1 and not list(runner.parent.iterdir())
    assert subprocess.run([runner.docker,'--host',runner.endpoint,'container','inspect',owned[0]],
        capture_output=True,timeout=10).returncode!=0


@pytest.mark.parametrize('defect',['ownership','stop'])
def test_real_failed_ownership_or_stop_inspection_withholds_results(runner,monkeypatch,defect):
    cli=runner._cli;json_cli=runner._json_cli;owned=[];started=[];removed=[]
    def monitored(config,args,**kwargs):
        result=cli(config,args,**kwargs)
        if args[:2]==['container','create']:
            owned.append((result.stdout.strip().decode('ascii'),args[args.index('--label')+1]))
        if args[:2]==['container','start']: started.append(True)
        if args[:2]==['container','rm']: removed.append(args[-1])
        return result
    def broken_inspection(config,args):
        value=json_cli(config,args)
        if args[:2]==['container','inspect']:
            if defect=='ownership': value[0]['Name']='/unrelated-container'
            elif started: value[0]['State'].update(Running=True,Pid=12345)
        return value
    monkeypatch.setattr(runner,'_cli',monitored)
    monkeypatch.setattr(runner,'_json_cli',broken_inspection)
    try:
        with pytest.raises(IsolationError,match='ownership|stop could not be confirmed'):
            runner.run(b'def solve(x): return 42',[{}])
        assert len(owned)==1 and not removed
        assert bool(started)==(defect=='stop')
    finally:
        # Test-only recovery uses the actual daemon's full identity and random
        # label, never the injected foreign inspection or an unowned name.
        monkeypatch.setattr(runner,'_json_cli',json_cli)
        for cid,label in owned:
            raw=subprocess.run([runner.docker,'--host',runner.endpoint,'container','inspect',cid],
                capture_output=True,timeout=10,check=True)
            value=json.loads(raw.stdout)[0]
            key,token=label.split('=',1)
            assert value['Id']==cid and value['Config']['Labels'][key]==token
            assert value['State']['Running'] is False and value['State']['Pid']==0
            subprocess.run([runner.docker,'--host',runner.endpoint,'container','rm',cid],
                capture_output=True,timeout=10,check=True)
