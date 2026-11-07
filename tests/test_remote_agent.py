import json
import os
import threading
import time
import uuid
import pytest
from cryptography.exceptions import InvalidTag
from ledger.remote_protocol import Store,seal,unseal,encode
from ledger.remote_agent import Worker,Relay,Cancelled

def test_envelope_authenticates_identity_and_secret():
    key=os.urandom(32); identity=str(uuid.uuid4()); data={'type':'task','text':'private words'}
    envelope=seal(key,identity,data)
    assert 'private words' not in json.dumps(envelope)
    assert unseal(key,identity,envelope)==data
    with pytest.raises(InvalidTag):unseal(key,'different',envelope)
    with pytest.raises(InvalidTag):unseal(os.urandom(32),identity,envelope)
    with pytest.raises(ValueError):unseal(key,identity,{**envelope,'v':2})

def test_local_restart_pauses_work_and_keeps_encrypted_outbox(tmp_path):
    path=tmp_path/'state.db';key=os.urandom(32);identity=str(uuid.uuid4());event=str(uuid.uuid4())
    store=Store(path,key)
    try:
        assert store.accept(identity,{'type':'task','text':'unique-private-task'})
        assert not store.accept(identity,{'type':'task','text':'other'})
        store.state(identity,'running');store.event(identity,event,{'text':'unique-private-result'})
        store.update(identity,{'type':'task','text':'unique-private-task','_receipts':[{'input_sent':True}]})
    finally:store.close()
    store=Store(path,key)
    try:
        command,state=store.get(identity)
        assert state=='paused' and command['_receipts']==[{'input_sent':True}]
        assert unseal(key,event,store.pending()[0]['payload'])=={'text':'unique-private-result'}
        store.delivered(event);assert not store.pending()
    finally:store.close()
    assert b'unique-private' not in path.read_bytes()

class FakeRelay:
    def __init__(self):self.acks=[]
    def call(self,path,data=None):self.acks.append((path,data));return {}

def worker(tmp_path):
    config={'key':encode(os.urandom(32)),'root':str(tmp_path),'data_dir':str(tmp_path),
            'url':'https://remote.example','agent_token':'a'*64,'model':'local'}
    result=Worker(config);result.relay=FakeRelay();return result

def test_receipt_prevents_duplicate_execution(tmp_path):
    w=worker(tmp_path);started=[]
    def start(identity,*args,**kw):
        started.append(identity);w.store.state(identity,'running')
    w.start=start
    identity=str(uuid.uuid4());command={'type':'task','text':'Observe','mode':'desktop'}
    packet={'id':identity,'payload':seal(w.key,identity,command)}
    try:
        w.receive(packet);w.receive(packet)
        assert len(started)==1
        assert len(w.relay.acks)==2 and w.store.get(identity)
    finally:w.store.close()

def test_lost_ack_redelivery_dispatches_durable_queued_receipt(tmp_path):
    w=worker(tmp_path);started=[];identity=str(uuid.uuid4())
    packet={'id':identity,'payload':seal(w.key,identity,{'type':'task','text':'Read desktop','mode':'desktop'})}
    def start(identity,*args,**kw):
        started.append(identity);w.store.state(identity,'running')
    w.start=start
    class LostAck:
        def call(self,*args):raise OSError('connection lost after ACK')
    w.relay=LostAck()
    try:
        assert not w.store.pending(), 'startup must not emit events for an unknown command'
        with pytest.raises(OSError):w.receive(packet)
        assert w.store.get(identity)[1]=='running' and started==[identity]
        w.relay=FakeRelay();w.receive(packet);w.receive(packet)
        assert started==[identity]
    finally:w.store.close()

def test_invalid_task_is_not_acknowledged(tmp_path):
    w=worker(tmp_path);identity=str(uuid.uuid4())
    try:
        with pytest.raises(ValueError):w.receive({'id':identity,'payload':seal(w.key,identity,{'type':'shell','text':'bad'})})
        assert not w.relay.acks
    finally:w.store.close()

def test_approval_is_explicit_and_cancel_interrupts_wait(tmp_path):
    w=worker(tmp_path);identity=str(uuid.uuid4());w.store.accept(identity,{'type':'task'})
    errors=[]
    def wait():
        try:w.approve(identity,'desktop_click',{'x':1,'y':2})
        except BaseException as exc:errors.append(exc)
    thread=threading.Thread(target=wait);thread.start()
    try:
        deadline=time.monotonic()+3
        while not w.approvals and time.monotonic()<deadline:time.sleep(.01)
        assert w.approvals and thread.is_alive()
        w.cancel.set();thread.join(3)
        assert len(errors)==1 and isinstance(errors[0],Cancelled)
        assert not w.approvals
    finally:w.cancel.set();thread.join(3);w.store.close()

def test_relay_requires_tls():
    with pytest.raises(ValueError):Relay('http://public.example','secret')

def test_foreground_and_expired_observation_rejected_before_input():
    from ledger.remote_desktop import WindowsDesktop
    d=WindowsDesktop.__new__(WindowsDesktop);d.unlocked=lambda:True
    class User:
        def GetForegroundWindow(self):return 2
    d.user=User();d.observation={'id':'current','hwnd':1,'time':time.monotonic()}
    with pytest.raises(RuntimeError,match='Foreground'):d.validate('current')
    d.observation['hwnd']=2;d.observation['time']=time.monotonic()-121
    with pytest.raises(RuntimeError,match='expired'):d.validate('current')
    d.observation['time']=time.monotonic()
    with pytest.raises(RuntimeError,match='expired'):d.validate('stale')

def test_same_window_changed_focus_or_pixels_rejects_before_action():
    from ledger.remote_desktop import WindowsDesktop
    d=WindowsDesktop.__new__(WindowsDesktop);d.unlocked=lambda:True
    class User:
        def GetForegroundWindow(self):return 2
    d.user=User();d.observation={'id':'current','hwnd':2,'time':time.monotonic(),
                              'binding':(2,3,2,0,0,100,100),'fingerprint':'initial'}
    d.binding=lambda:(2,4,2,0,0,100,100);d.fingerprint=lambda:'initial'
    with pytest.raises(RuntimeError,match='focus'):d.validate('current')
    d.binding=lambda:d.observation['binding'];d.fingerprint=lambda:'changed'
    with pytest.raises(RuntimeError,match='pixels'):d.validate('current')

def test_typing_aborts_when_focus_changes_before_first_character():
    from ledger.remote_desktop import WindowsDesktop
    d=WindowsDesktop.__new__(WindowsDesktop)
    d.validate=lambda value:{'binding':('original',)}
    d.unlocked=lambda:True;d.binding=lambda:('different',)
    d.user=object() # No input API exists: any attempted input would fail the test.
    with pytest.raises(RuntimeError,match='remaining text'):
        d.act('desktop_type',{'observation_id':'observed','text':'private'})
