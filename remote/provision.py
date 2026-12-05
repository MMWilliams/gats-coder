"""Provision this user's separate Linode Ledger service; never output secrets."""
from pathlib import Path
import hashlib
import json
import os
import secrets
import shlex
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ledger.remote_protocol import encode,read_config,save_config

home=Path.home()/'.ledger/remote'
path=home/'config.dpapi'
if path.exists():
    config=read_config(path)
else:
    config={'url':'https://ledger.66-175-212-149.sslip.io','agent_token':secrets.token_hex(32),
            'control_token':secrets.token_hex(32),'key':encode(os.urandom(32)),
            'model':'qwen3.5-9b-uncensored:latest','root':str(Path.home()),'data_dir':str(home/'data')}
    save_config(path,config)

settings={'LEDGER_PUBLIC_ORIGIN':config['url'],
          'LEDGER_AGENT_TOKEN_SHA256':hashlib.sha256(config['agent_token'].encode()).hexdigest(),
          'LEDGER_CONTROL_TOKEN_SHA256':hashlib.sha256(config['control_token'].encode()).hexdigest(),
          'LEDGER_REMOTE_DB':'/srv/teqri/sites/ledger/data/remote.sqlite3'}
remote='''import json,sys,urllib.request,pathlib
settings=json.load(sys.stdin)
values={}
for line in pathlib.Path('/etc/teqri-cloud/hostd.env').read_text().splitlines():
    if '=' in line:
        k,v=line.split('=',1);values[k]=v.strip().strip('"').strip("'")
base='http://127.0.0.1:7070'
def api(method,path,body):
    req=urllib.request.Request(base+path,data=json.dumps(body).encode(),method=method,
        headers={'Authorization':'Bearer '+values['HOSTD_TOKEN'],'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=120) as result:return json.load(result)
try:api('POST','/sites',{'name':'ledger','kind':'service','svcApp':'app.main:app'})
except urllib.error.HTTPError as error:
    if error.code not in (400,409):raise
envpath=pathlib.Path('/srv/teqri/sites/ledger/env.json')
current=json.loads(envpath.read_text()) if envpath.exists() else {}
current.update(settings)
api('PUT','/sites/ledger/env',current)
print('Ledger service settings applied; secrets were not printed.')
'''
command=['C:/Windows/System32/OpenSSH/ssh.exe','-i',str(Path.home()/'teqri-cloud/.local/ssh/teqri_cloud'),
         '-o','BatchMode=yes','-o','ConnectTimeout=15','root@66.175.212.149',
         'python3 -c '+shlex.quote(remote)]
result=subprocess.run(command,input=json.dumps(settings).encode(),capture_output=True,timeout=150)
if result.returncode:
    print('Provisioning failed:',result.stderr.decode(errors='replace')[-1500:]);raise SystemExit(result.returncode)
print(result.stdout.decode().strip())
print('Local configuration sealed with Windows DPAPI:',path)
