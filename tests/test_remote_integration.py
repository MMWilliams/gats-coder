"""Real relay HTTP/SQLite plus worker acceptance, encryption and retry behavior."""
import hashlib
import json
import os
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from remote.app.main import create_app
from ledger.remote_agent import Worker
from ledger.remote_protocol import encode,seal,unseal

class Adapter:
    def __init__(self,client,token):self.client=client;self.token=token;self.lose_once=None
    def call(self,path,data=None):
        headers={'Authorization':'Bearer '+self.token}
        response=(self.client.get(path,headers=headers) if data is None else self.client.post(path,json=data,headers=headers))
        response.raise_for_status()
        if self.lose_once==path:
            self.lose_once=None;raise OSError('response lost after server commit')
        return response.json()

@pytest.fixture
def connected(tmp_path):
    config={'key':encode(os.urandom(32)),'root':str(tmp_path),'data_dir':str(tmp_path/'local'),
            'url':'https://relay.example','agent_token':'agent-secret','model':'test-local'}
    app=create_app(db_path=tmp_path/'relay.db',control_hash=hashlib.sha256(b'control-secret').hexdigest(),
                   agent_hash=hashlib.sha256(b'agent-secret').hexdigest(),origin=config['url'])
    client=TestClient(app);worker=Worker(config);worker.relay=Adapter(client,config['agent_token'])
    controller=Adapter(client,'control-secret')
    try:yield worker,controller
    finally:
        worker.cancel.set()
        if worker.thread:worker.thread.join(5)
        worker.store.close();client.close()

def submit(worker,controller,command):
    identity=str(uuid.uuid4());packet={'id':identity,'payload':seal(worker.key,identity,command)}
    controller.call('/api/commands',packet);return identity

def wait_for(predicate):
    deadline=time.monotonic()+3
    while not predicate() and time.monotonic()<deadline:time.sleep(.01)
    assert predicate()

def test_lost_ack_after_server_commit_does_not_drop_task(connected):
    worker,controller=connected;ran=[]
    def task(identity,command,resume):
        ran.append(identity);worker.state(identity,'paused')
    worker.run_desktop=task
    identity=submit(worker,controller,{'type':'task','mode':'desktop','text':'original request'})
    worker.relay.lose_once='/api/agent/ack'
    with pytest.raises(OSError):worker.tick()
    wait_for(lambda:ran==[identity])
    assert worker.relay.call('/api/agent/next') is None
    worker.tick()
    assert ran==[identity] and worker.store.get(identity)[0]['text']=='original request'
    events=controller.call('/api/events?after=0')['events']
    assert any(unseal(worker.key,e['event_id'],e['payload']).get('state')=='paused' for e in events)

def test_lost_event_response_keeps_outbox_and_retry_is_idempotent(connected):
    worker,controller=connected
    worker.observe=lambda identity:worker.emit(identity,{'type':'message','text':'private-result'})
    identity=submit(worker,controller,{'type':'observe'})
    worker.tick();wait_for(lambda:worker.store.get(identity)[1]=='completed')
    worker.relay.lose_once='/api/events'
    with pytest.raises(OSError):worker.tick()
    assert worker.store.pending()
    worker.tick();assert worker.store.pending()==[]
    events=controller.call('/api/events?after=0')['events']
    decoded=[unseal(worker.key,e['event_id'],e['payload']) for e in events]
    assert sum(e.get('text')=='private-result' for e in decoded)==1
    assert 'private-result' not in json.dumps(events)

def test_cancel_pending_approval_reaches_worker_without_input(connected):
    worker,controller=connected;inputs=[]
    def task(identity,command,resume):
        worker.approve(identity,'desktop_type',{'text':'harmless fixture'});inputs.append('input')
    worker.run_desktop=task
    identity=submit(worker,controller,{'type':'task','mode':'desktop','text':'fixture'})
    worker.tick();wait_for(lambda:bool(worker.approvals))
    submit(worker,controller,{'type':'cancel','task_id':identity})
    worker.tick();wait_for(lambda:worker.store.get(identity)[1]=='cancelled')
    worker.tick()
    assert not inputs and not worker.approvals
    events=controller.call('/api/events?after=0')['events']
    assert any(unseal(worker.key,e['event_id'],e['payload']).get('state')=='cancelled' for e in events)
