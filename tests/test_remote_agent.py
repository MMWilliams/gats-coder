import json
import os
import threading
import time
import uuid
import pytest
from cryptography.exceptions import InvalidTag
from ledger.remote_protocol import Store,seal,unseal,encode
from ledger.remote_agent import Worker,Relay,Cancelled
from ledger.browser import HostPaused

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

def test_same_window_changed_focus_or_pixels_rejects_before_action(monkeypatch):
    from ledger.remote_desktop import WindowsDesktop
    from PIL import Image,ImageGrab
    d=WindowsDesktop.__new__(WindowsDesktop);d.unlocked=lambda:True
    class User:
        def GetForegroundWindow(self):return 2
    d.user=User();d.observation={'id':'current','hwnd':2,'time':time.monotonic(),
                              'binding':(2,3,2,0,0,100,100),'frame':Image.new('RGB',(100,100),'white'),
                              'original':(100,100)}
    d.binding=lambda:(2,4,2,0,0,100,100)
    with pytest.raises(RuntimeError,match='focus'):d.validate('current')
    d.binding=lambda:d.observation['binding'];d.target=lambda *_:((10,10,20,20),None,None)
    monkeypatch.setattr(ImageGrab,'grab',lambda **kwargs:Image.new('RGB',(100,100),'black'))
    with pytest.raises(RuntimeError,match='pixels'):d.validate('current','desktop_click',{'x':15,'y':15})

def test_typing_aborts_when_focus_changes_before_first_character():
    from ledger.remote_desktop import WindowsDesktop
    d=WindowsDesktop.__new__(WindowsDesktop)
    d.validate=lambda *args:{'binding':('original',)}
    d.unlocked=lambda:True;d.binding=lambda:('different',)
    d.user=object() # No input API exists: any attempted input would fail the test.
    with pytest.raises(RuntimeError,match='remaining text'):
        d.act('desktop_type',{'observation_id':'observed','text':'private'})

def test_ambiguous_browser_mutation_retains_durable_intent(tmp_path):
    w=worker(tmp_path);identity=str(uuid.uuid4());command={'type':'task','text':'fixture','mode':'browser'}
    w.store.accept(identity,command);w.commands[identity]=command;w.approve=lambda *args:None
    calls=[]
    def mutate(name,args):
        calls.append(name);raise OSError('lost browser response after input')
    try:
        with pytest.raises(HostPaused) as stopped:w.browser_call(identity,'browser_click',{'target':'fixture'},mutate)
        assert stopped.value.uncertain and stopped.value.reason=='uncertain_action'
        assert calls==['browser_click']
        saved=w.store.get(identity)[0]
        assert saved['_pending_browser']['arguments']=={'target':'fixture'}
        assert not saved.get('_browser_receipts')
    finally:w.store.close()

def test_returned_browser_tool_error_is_uncertain_host_pause(tmp_path):
    w=worker(tmp_path);identity=str(uuid.uuid4());command={'type':'task','text':'fixture','mode':'browser'}
    w.store.accept(identity,command);w.commands[identity]=command;w.approve=lambda *args:None
    try:
        with pytest.raises(HostPaused):
            w.browser_call(identity,'browser_click',{},lambda *_:{'text':'TOOL ERROR: timeout'})
        assert w.store.get(identity)[0]['_pending_browser']['name']=='browser_click'
    finally:w.store.close()

def test_browser_denial_never_creates_input_or_pending_writeahead(tmp_path):
    w=worker(tmp_path);identity=str(uuid.uuid4());command={'type':'task','text':'fixture','mode':'browser'}
    w.store.accept(identity,command);w.commands[identity]=command
    def deny(*args):raise HostPaused(reason='approval_denied')
    w.approve=deny;calls=[]
    try:
        with pytest.raises(HostPaused) as stopped:
            w.browser_call(identity,'browser_click',{},lambda *_:calls.append('bad'))
        assert stopped.value.reason=='approval_denied' and not calls
        assert '_pending_browser' not in w.store.get(identity)[0]
    finally:w.store.close()

def test_desktop_failure_after_input_survives_process_restart(tmp_path,monkeypatch):
    from ledger import browser
    w=worker(tmp_path);identity=str(uuid.uuid4());command={'type':'task','text':'fixture','mode':'desktop'}
    w.store.accept(identity,command);w.commands[identity]=command;w.approve=lambda *args:None
    class Model:
        vision=True
        def __init__(self,*args,**kwargs):pass
        def preflight(self):pass
        def context_assessment(self,*args):return {}
        def chat(self,*args):return {'tool_calls':[{'function':{'name':'desktop_click','arguments':{'observation_id':'fixture','x':5,'y':5}}}]}
    class Desktop:
        def validate(self,*args):pass
        def act(self,*args):raise OSError('input sent but process lost response')
    w.desktop=Desktop();monkeypatch.setattr(browser,'LocalOllama',Model)
    w.observe=lambda _:dict(observation_id='fixture',width=10,height=10,title='test',data='data:image/jpeg;base64,AAAA')
    w.execute(identity,command,False)
    path=w.home/'jobs.sqlite3';key=w.key;w.store.close()
    store=Store(path,key)
    try:
        saved,state=store.get(identity)
        assert state=='paused' and saved['_pending_input']['name']=='desktop_click'
        assert not saved.get('_receipts')
    finally:store.close()

@pytest.mark.parametrize('marker,mode',[('_pending_browser','browser'),('_pending_input','desktop')])
@pytest.mark.parametrize('reason',['approval_denied','approval_timeout'])
def test_uncertain_resume_requires_operator_review_before_model(tmp_path,marker,mode,reason):
    w=worker(tmp_path);identity=str(uuid.uuid4());command={'type':'task','text':'fixture','mode':mode,
        marker:{'name':'fixture_input','outcome':'unknown'}}
    w.store.accept(identity,command);w.commands[identity]=command;attempts=[]
    def deny(*args):
        attempts.append(args[1]);raise HostPaused(reason=reason)
    w.approve=deny;w.run_browser=w.run_desktop=lambda *args:attempts.append('model')
    try:
        w.execute(identity,command,True)
        assert attempts==['resume_uncertain_action']
        saved,state=w.store.get(identity)
        assert saved[marker]['outcome']=='unknown' and state=='paused'
        events=[unseal(w.key,p['event_id'],p['payload']) for p in w.store.pending()]
        task=[event for event in events if event['type']=='task'][-1]
        error=[event for event in events if event['type']=='error'][-1]
        assert task['requires_review'] is True and error['requires_review'] is True
        assert task['reason']==error['reason']==reason
    finally:w.store.close()

@pytest.mark.parametrize('marker',['_pending_browser','_pending_input'])
def test_cancelled_uncertain_task_keeps_review_flag_but_cannot_resume(tmp_path,marker):
    w=worker(tmp_path);identity=str(uuid.uuid4())
    command={'type':'task','text':'fixture','mode':'browser',marker:{'outcome':'unknown'}}
    w.store.accept(identity,command);started=[];w.start=lambda *args,**kwargs:started.append(args)
    try:
        w.state(identity,'cancelled',requires_review=False)
        task=unseal(w.key,w.store.pending()[0]['event_id'],w.store.pending()[0]['payload'])
        assert task['state']=='cancelled' and task['requires_review'] is True
        resume_id=str(uuid.uuid4());resume={'type':'resume','task_id':identity}
        w.store.accept(resume_id,resume);w.dispatch(resume_id,resume)
        assert not started and w.store.get(identity)[1]=='cancelled'
        assert w.store.get(identity)[0][marker]['outcome']=='unknown'
    finally:w.store.close()

@pytest.mark.parametrize('reviewed_history',[False,True])
def test_ordinary_pause_does_not_require_review_without_current_pending_marker(tmp_path,reviewed_history):
    w=worker(tmp_path);identity=str(uuid.uuid4())
    command={'type':'task','text':'fixture','mode':'browser'}
    if reviewed_history:command['_uncertainties']=[{'name':'older_input','outcome':'unknown'}]
    w.store.accept(identity,command)
    def deny(*args):raise HostPaused(reason='approval_denied')
    w.run_browser=deny
    try:
        w.execute(identity,command,False)
        events=[unseal(w.key,p['event_id'],p['payload']) for p in w.store.pending()]
        task=[event for event in events if event['type']=='task'][-1]
        error=[event for event in events if event['type']=='error'][-1]
        assert task['requires_review'] is False and error['requires_review'] is False
        assert w.store.get(identity)[1]=='paused'
        if reviewed_history:assert w.store.get(identity)[0]['_uncertainties']==command['_uncertainties']
    finally:w.store.close()

def test_browser_post_input_persistence_failure_is_uncertain(tmp_path):
    w=worker(tmp_path);identity=str(uuid.uuid4());command={'type':'task','text':'fixture','mode':'browser'}
    w.store.accept(identity,command);w.commands[identity]=command;w.approve=lambda *args:None
    original=w.store.update;writes=[]
    def update(*args):
        writes.append(1)
        if len(writes)>1:raise OSError('disk unavailable after input')
        return original(*args)
    w.store.update=update
    try:
        with pytest.raises(HostPaused) as signal:
            w.browser_call(identity,'browser_click',{},lambda *_:{'text':'input sent'})
        assert signal.value.uncertain and '_pending_browser' in w.store.get(identity)[0]
        assert '_pending_browser' in command
    finally:w.store.close()

def test_delivery_failure_after_durable_input_receipt_is_not_action_failure(tmp_path):
    w=worker(tmp_path);identity=str(uuid.uuid4());command={'type':'task','text':'fixture','mode':'browser'}
    w.store.accept(identity,command);w.commands[identity]=command;w.approve=lambda *args:None
    def delivery(*args):raise OSError('outbox write unavailable')
    w.emit=delivery
    try:
        result=w.browser_call(identity,'browser_click',{},lambda *_:{'text':'actual input result'})
        assert result['text']=='actual input result'
        saved=w.store.get(identity)[0]
        assert saved['_browser_receipts'][-1]['result']=='actual input result'
        assert '_pending_browser' not in saved
    finally:w.store.close()
