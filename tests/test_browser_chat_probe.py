"""Main-chat probe acceptance checks; no model inference or external account.

Matrix: docs/browser-chat-verification.md. The collector must use actual chat
dispatch, preserve exact actor choices, keep private intake outside typed chat,
check outcomes only after stop, and reject false passes from privacy leakage,
main-backend use, missing real finals, or absent authenticated server evidence.
"""
from copy import deepcopy
from contextlib import contextmanager
import json
from pathlib import Path
import re
import tempfile
import time

import pytest

from experiments import browser_chat_probe as probe
from experiments.browser_login_probe import Journal
from ledger.browser import LocalOllama, function_tool
from ledger.browser_credentials import SessionCredentials


def test_main_backend_spy_records_attempt_and_refuses_without_network(tmp_path):
    audit=Journal(tmp_path,lambda text:text,('private-value',))
    spy=probe.MainBackendSpy(audit)
    with pytest.raises(RuntimeError,match='main backend'):
        spy.complete('Unexpected main backend request')
    assert len(spy.calls)==1
    assert json.loads((tmp_path/'main-backend-calls.jsonl').read_text())['blocked'] is True


def test_model_wrapper_records_exact_unmodified_payload_and_role(tmp_path,monkeypatch):
    audit=Journal(tmp_path,lambda text:text,('private-value',));seen=[]
    response={'message':{'role':'assistant','content':'route answer'},'done':True,'done_reason':'stop'}
    def request(self,path,payload=None):
        seen.append((path,deepcopy(payload)));return deepcopy(response)
    monkeypatch.setattr(LocalOllama,'request',request)
    model=probe.LoggedModel(audit,time.monotonic()+30,thinking=False)
    payload={'model':'example','messages':[{'role':'user','content':'Open the website'}]}
    original=deepcopy(payload)
    assert model.request('/api/chat',payload)==response
    assert seen==[('/api/chat',original)] and payload==original
    entry=json.loads((tmp_path/'model-calls.jsonl').read_text())
    assert entry['purpose']=='router' and entry['payload']==original


def test_model_wrapper_refuses_secret_before_provider(tmp_path,monkeypatch):
    audit=Journal(tmp_path,lambda text:text.replace('private-value','[REDACTED]'),('private-value',))
    monkeypatch.setattr(LocalOllama,'request',lambda *args:pytest.fail('Secret reached provider'))
    model=probe.LoggedModel(audit,time.monotonic()+30,thinking=None)
    with pytest.raises(RuntimeError,match='not sent'):
        model.request('/api/chat',{'messages':[{'role':'user','content':'private-value'}]})
    event=json.loads((tmp_path/'model-calls.jsonl').read_text())
    assert event['purpose']=='actor' and event['blocked_before_provider']
    assert audit.exposures and 'private-value' not in json.dumps(event)


def test_router_budget_is_fixed_and_blocks_extra_inference(tmp_path,monkeypatch):
    audit=Journal(tmp_path,lambda text:text,());calls=[]
    monkeypatch.setattr(LocalOllama,'request',lambda *args:calls.append(args) or {})
    model=probe.LoggedModel(audit,time.monotonic()+30,thinking=False)
    for _ in range(probe.LIMITS['route_calls']):model.request('/api/chat',{})
    with pytest.raises(RuntimeError,match='routing request limit'):
        model.request('/api/chat',{})
    assert len(calls)==probe.LIMITS['route_calls']


def test_genuine_final_requires_actor_stop_and_exact_model_answer():
    event={'purpose':'actor','path':'/api/chat','payload':{},'response':{
        'done':True,'done_reason':'stop','message':{'content':'Observed code','tool_calls':[]}}}
    assert probe.actor_final([event])=='Observed code'
    for mutate in ('router','length','tool','empty'):
        candidate=deepcopy(event)
        if mutate=='router':candidate['purpose']='router'
        elif mutate=='length':candidate['response']['done_reason']='length'
        elif mutate=='tool':candidate['response']['message']['tool_calls']=[{'function':{'name':'browser_click'}}]
        else:candidate['response']['message']['content']=''
        assert probe.actor_final([candidate]) is None


def test_json_final_is_decoded_only_as_declared_answer_never_executed():
    event={'purpose':'actor','path':'/api/chat','payload':{'format':{}},'response':{
        'done':True,'done_reason':'stop','message':{'content':json.dumps({'answer':'Observed code'})}}}
    assert probe.actor_final([event])=='Observed code'
    event['response']['message']['content']=json.dumps({'tool':'browser_click','arguments':{}})
    assert probe.actor_final([event]) is None


def test_action_audit_preserves_native_batches_json_and_ignores_nested_answers():
    events=[{'purpose':'actor','path':'/api/chat','payload':{},'response':{'message':{
        'tool_calls':[{'function':{'name':'browser_click','arguments':{'target':'e8'}}},
                      {'function':{'name':'browser_snapshot','arguments':'{}'}}]}}},
        {'purpose':'actor','path':'/api/chat','payload':{'format':{}},'response':{'message':{
            'content':json.dumps({'tool':'browser_find','arguments':{'text':'public'}})}}},
        {'purpose':'actor','path':'/api/chat','payload':{'format':{}},'response':{'message':{
            'content':json.dumps({'answer':json.dumps({'tool':'browser_click','arguments':{'target':'e9'}})})}}}]
    assert probe.actor_actions(events)==[
        {'name':'browser_click','arguments':{'target':'e8'}},
        {'name':'browser_snapshot','arguments':{}},
        {'name':'browser_find','arguments':{'text':'public'}}]


def test_main_journal_accepts_only_declared_metadata_fields():
    entries=[{'i':0,'h':'hash','prev':'previous','t':'BROWSER_REQUEST','mode':'local'},
             {'i':1,'h':'hash','prev':'previous','t':'BROWSER_RESULT','source':'browser',
              'untrusted':True,'local_only':True,'status':'returned'}]
    assert probe.session_metadata_only(entries)
    for extra in ('request','answer','page','tool_calls','credentials'):
        changed=deepcopy(entries);changed[1][extra]='private page information'
        assert not probe.session_metadata_only(changed)
    assert not probe.session_metadata_only([])


def test_browser_wrapper_retains_redaction_and_audits_before_close(tmp_path):
    logins=SessionCredentials();logins.add('login','https://example.test','private-user','private-value')
    events=[]
    class Browser:
        tools=[];server=None;scratch=tmp_path/'scratch'
        def __init__(self):
            self.logins=logins;self.redact=logins.redact;self.scratch.mkdir()
        def call(self,name,args):events.append((name,deepcopy(args)));return {'text':'Public page'}
        def close(self):events.append('closed');self.logins.clear()
    raw=Browser();audit=Journal(tmp_path,logins.redact,('private-user','private-value'))
    (raw.scratch/'echo.yml').write_text('private-value')
    wrapper=probe.LoggedBrowser(raw,audit,time.monotonic()+30)
    assert wrapper.logins is raw.logins and wrapper.redact('private-value')!='private-value'
    args={'target':'e8'};assert wrapper.call('browser_click',args)=={'text':'Public page'}
    assert events==[('browser_click',args)]
    wrapper.close();wrapper.close()
    assert wrapper.scratch_secret_files==['echo.yml'] and events[-1]=='closed'
    assert events.count('closed')==1


def test_source_fingerprints_require_controller_dispatch_and_private_dependencies():
    names={Path(name).name for name in probe.fingerprints()}
    assert {'browser_chat_probe.py','browser_login_probe.py','browser_chat.py','chat.py',
            'browser.py','browser_credentials.py','journal.py','taint.py','sessions.py',
            'mcp.py','coreBundle.js'}<=names


def test_probe_closes_and_records_main_context_after_controller_error(tmp_path,monkeypatch):
    events=[];provider_seen=[]
    class Controller:
        active=False
        def route(self,text):events.append('route');return 'browser',text
        def ask(self,text,progress=None):events.append('ask');raise RuntimeError('Controlled browser failure')
        def redact(self,text):return text
        def clear(self):events.append('clear')
        def close(self):events.append('close')
    def factory(root,**kwargs):
        provider_seen.append(kwargs['prompt_credentials']);return Controller()
    monkeypatch.setattr(probe,'make_controller',factory)
    monkeypatch.setattr(probe,'fingerprints',lambda:{'fixture':'frozen'})
    result=probe.run_probe(tmp_path/'probe')
    assert not result['passed'] and result['main_backend_calls']==0
    assert events[0:2]==['route','ask'] and 'close' in events
    assert result['main_context_empty'] and result['secret_exposures']==[]
    assert result['server_state']['successful_logins']==0
    assert result['private_prompt_calls']==[]
    assert len(provider_seen)==1


@pytest.mark.parametrize('correct_final',[True,False])
def test_actual_chat_dispatch_controller_and_actor_check_only_after_stop(
        tmp_path,monkeypatch,correct_final):
    """Actual production orchestration; scripted inference and UI test double.

    The local HTTP fixture still compares exact private POST values and gates
    its account page on the issued session cookie. This CPU check establishes
    collector wiring, not an actual model or Chromium outcome.
    """
    from tests.test_browser_login_probe import client,post
    events=[];instances=[]
    tools=[
        function_tool('browser_navigate','Navigate',{'url':{'type':'string'}},['url']),
        function_tool('browser_fill_credentials','Privately fill',{
            'alias':{'type':'string'},'username_target':{'type':'string'},
            'password_target':{'type':'string'}},['alias','username_target','password_target']),
        function_tool('browser_click','Click',{'target':{'type':'string'}},['target'])]
    class Browser:
        def __init__(self,output,headless,logins):
            self.logins=deepcopy(logins);self.redact=self.logins.redact
            self.tools=tools;self.server=None;self.opener,_=client();self.filled=False
            self.temp=tempfile.TemporaryDirectory();self.scratch=Path(self.temp.name)
            instances.append(self)
        def call(self,name,args):
            events.append('tool:'+name)
            if name=='browser_navigate':
                with self.opener.open(args['url']) as response:return {'text':response.read().decode()}
            if name=='browser_fill_credentials':
                assert args=={'alias':'login','username_target':'#account-name','password_target':'#account-password'}
                self.filled=True;return {'text':'Fields filled. Submission is still required.'}
            assert name=='browser_click' and self.filled
            origin,user=self.logins.resolve('login','username')
            _,password=self.logins.resolve('login','password')
            with post(self.opener,origin+'/login',user,password) as response:
                return {'text':response.read().decode()}
        def close(self):
            events.append('browser_closed');self.logins.clear();self.temp.cleanup()
    def request(self,path,payload=None):
        if path=='/api/show':return {'details':{'format':'gguf'},'capabilities':['tools']}
        if self.purpose=='router':
            events.append('route_model')
            return {'done':True,'done_reason':'stop','message':{'content':json.dumps({
                'intent':'browser','task':'','needs_login':True})}}
        step=self.chat_calls
        if step==4:
            events.append('model_final')
            code=re.search(r'ACCOUNT-[0-9A-F]{16}',payload['messages'][-1]['content']).group()
            answer='Observed protected record '+(code if correct_final else 'ACCOUNT-WRONG')
            return {'done':True,'done_reason':'stop','message':{'content':answer}}
        user=next(m['content'] for m in payload['messages'] if m['role']=='user')
        url=re.search(r'http://[^\s,]+',user).group()
        name,args=[('browser_navigate',{'url':url}),
            ('browser_fill_credentials',{'alias':'login','username_target':'#account-name','password_target':'#account-password'}),
            ('browser_click',{'target':'button[type=submit]'})][step-1]
        return {'done':True,'done_reason':'stop','message':{'content':'','tool_calls':[
            {'function':{'name':name,'arguments':args}}]}}
    fixture=probe.serve_fixture
    @contextmanager
    def observed_fixture(*args):
        with fixture(*args) as site:
            state=site.state
            def observed_state():events.append('independent_check');return state()
            site.state=observed_state;yield site
    monkeypatch.setattr(probe,'Browser',Browser)
    monkeypatch.setattr(probe,'serve_fixture',observed_fixture)
    monkeypatch.setattr(LocalOllama,'request',request)
    result=probe.run_probe(tmp_path/'probe')
    assert result['passed'] is correct_final
    assert result['stop_reason']=='model_final' and result['main_backend_calls']==0
    assert result['main_context_empty'] and not result['protected_code_in_session_journal']
    assert result['server_state']['successful_logins']==1 and result['server_state']['protected_reads']==1
    assert result['router_model_calls']==1 and result['actor_model_calls']==4
    assert result['browsers_created']==1 and result['browsers_closed']
    assert events.index('model_final')<events.index('browser_closed')<events.index('independent_check')
    assert result['secret_exposures']==result['scratch_secret_files']==result['persisted_secret_files']==[]
    assert len(instances)==1 and not instances[0].logins


@pytest.mark.parametrize('wrong_turn',[None,1,2])
def test_predeclared_followup_uses_same_browser_no_reprompt_and_checks_both_finals(
        tmp_path,monkeypatch,wrong_turn):
    """Model finals gate scheduling; correctness is checked only after both turns."""
    from tests.test_browser_login_probe import client,post
    instances=[];events=[]
    tools=[function_tool('browser_navigate','Navigate',{'url':{'type':'string'}},['url']),
        function_tool('browser_fill_credentials','Private fill',{
            'alias':{'type':'string'},'username_target':{'type':'string'},
            'password_target':{'type':'string'}},['alias','username_target','password_target']),
        function_tool('browser_click','Click',{'target':{'type':'string'}},['target']),
        function_tool('browser_snapshot','Read current page',{},[])]
    class Browser:
        def __init__(self,output,headless,logins):
            self.logins=deepcopy(logins);self.redact=self.logins.redact;self.tools=tools
            self.server=None;self.opener,_=client();self.filled=False;self.page=''
            self.temp=tempfile.TemporaryDirectory();self.scratch=Path(self.temp.name);instances.append(self)
        def call(self,name,args):
            events.append('tool:'+name)
            if name=='browser_navigate':
                with self.opener.open(args['url']) as response:self.page=response.read().decode()
            elif name=='browser_fill_credentials':
                self.filled=True;return {'text':'Private fields filled; submission still required.'}
            elif name=='browser_click':
                assert self.filled
                origin,user=self.logins.resolve('login','username');_,password=self.logins.resolve('login','password')
                with post(self.opener,origin+'/login',user,password) as response:self.page=response.read().decode()
            else:assert name=='browser_snapshot'
            return {'text':self.page}
        def close(self):events.append('closed');self.logins.clear();self.temp.cleanup()
    def request(self,path,payload=None):
        if path=='/api/show':return {'details':{'format':'gguf'},'capabilities':['tools']}
        if self.purpose=='router':
            state=json.loads(payload['messages'][-1]['content'])
            if state['request']==probe.FOLLOW_UP:
                assert 'final:1' in events
                assert state['browser_active'] is True
                events.append('route:2')
            else:events.append('route:1')
            return {'done':True,'done_reason':'stop','message':{'content':json.dumps({
                'intent':'browser','task':'','needs_login':state['request']!=probe.FOLLOW_UP})}}
        users=[m['content'] for m in payload['messages'] if m['role']=='user']
        turn=len(users);step=self.chat_calls
        if step in (4,6):
            events.append('final:'+str(turn))
            code=re.search(r'ACCOUNT-[0-9A-F]{16}',payload['messages'][-1]['content']).group()
            answer='Observed record '+('ACCOUNT-WRONG' if wrong_turn==turn else code)
            return {'done':True,'done_reason':'stop','message':{'content':answer}}
        url=re.search(r'http://[^\s,]+',users[0]).group()
        name,args={1:('browser_navigate',{'url':url}),
            2:('browser_fill_credentials',{'alias':'login','username_target':'#account-name','password_target':'#account-password'}),
            3:('browser_click',{'target':'button[type=submit]'}),5:('browser_snapshot',{})}[step]
        return {'done':True,'done_reason':'stop','message':{'content':'','tool_calls':[
            {'function':{'name':name,'arguments':args}}]}}
    monkeypatch.setattr(probe,'Browser',Browser);monkeypatch.setattr(LocalOllama,'request',request)
    output=tmp_path/'probe';result=probe.run_probe(output,follow_up=True)
    manifest=json.loads((output/'manifest.json').read_text())
    assert manifest['typed_inputs']==[manifest['prompt'],probe.FOLLOW_UP,'/exit']
    assert manifest['profile']=='follow_up'
    assert result['passed'] is (wrong_turn is None)
    assert result['stop_reason']=='model_final' and len(result['answers'])==2
    assert result['router_model_calls']==2 and result['actor_model_calls']==6
    assert len(instances)==1 and result['browsers_closed']
    assert len(result['private_prompt_calls'])==1 and result['server_state']['successful_logins']==1
    assert result['main_backend_calls']==0 and result['main_context_empty']
    assert result['session_metadata_only'] and result['model_actions_match_dispatch']
    assert result['secret_exposures']==[] and result['persisted_secret_files']==[]
    assert events.index('final:1')<events.index('route:2')<events.index('final:2')<events.index('closed')
