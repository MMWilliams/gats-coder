"""Controller boundaries derived from the failed browser-task benchmark.

Actual DOM/evidence integration is exercised in test_browser_lab_evidence;
these tests isolate dispatch boundaries and deterministic memory/plan transport.
No model calls or task-grader reads are made.
"""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from experiments.browser_lab import reliable
from experiments.browser_lab.actions import action_branch, available_actions
from experiments.browser_lab.runner import Memory


BASE='http://127.0.0.1:8877'


class BrowserCalls:
    def __init__(self):
        self.calls=[]
        self.failure=False

    def call(self,name,args):
        self.calls.append((name,deepcopy(args)))
        return {'text':'TOOL ERROR: unavailable field' if self.failure else 'Action executed'}


def control(ref,label,tag='button',value='',**extra):
    return {'ref':ref,'label':label,'tag':tag,'type':'button' if tag=='button' else 'text',
            'value':value,'disabled':False,**extra}


def show_chat(agent,handle='sam.west'):
    composer=control('message','Message',tag='textarea',type='textarea')
    send=control('send','Send message',type='submit')
    agent.obs['controls']=[composer,send]
    agent.ev={'conversation':{'handle':handle,'thread_id':'thread-'+handle,'messages':[]},
              'forms':[{'key':'chat','fields':[composer],'buttons':[send]}],
              'records':[],'receipts':[],'notifications':[]}


def show_work_form(agent,fields):
    button=control('submit','Submit request',type='submit')
    agent.obs['controls']=[*fields,button]
    agent.ev={'forms':[{'key':'request','record_id':'','fields':fields,'buttons':[button]}],
              'records':[],'receipts':[],'notifications':[],'conversation':None}


@pytest.fixture
def agent(tmp_path):
    instance=reliable.ReliableAgent(BrowserCalls(),BASE,None,Memory(tmp_path/'memory.sqlite3'),tmp_path/'out')
    instance.obs={'url':BASE+'/arena','text':'','controls':[]}
    instance.ev={'forms':[],'records':[],'receipts':[],'notifications':[],'conversation':None}
    return instance


@pytest.mark.parametrize('label,form_key', [
    ('Send message','chat'),('Submit request','request'),('Book appointment','appointment'),
    ('Post reply','chat'),('Save changes','request'),
])
def test_raw_click_cannot_bypass_guarded_work_or_chat_writes(agent,label,form_key):
    button=control('c1',label,type='submit')
    agent.obs['controls']=[button]
    agent.ev['forms']=[{'key':form_key,'fields':[],'buttons':[button]}]
    with pytest.raises(ValueError,match='guarded'):
        agent.execute({'action':'click','target':'c1'})
    assert agent.browser.calls==[]


@pytest.mark.parametrize('action',['type','select'])
def test_raw_chat_draft_cannot_bypass_guarded_send(agent,action):
    agent.obs['controls']=[control('m','Message',tag='textarea')]
    with pytest.raises(ValueError,match='Use send'):
        agent.execute({'action':action,'target':'m','value':'Updated R-invented-123'})
    assert not agent.browser.calls


@pytest.mark.parametrize('target',['old-version','guessed-selector','disabled'])
def test_stale_or_disabled_refs_do_not_dispatch(agent,target):
    agent.obs['controls']=[control('current','Next'),control('disabled','Next',disabled=True)]
    with pytest.raises(ValueError,match='stale or unavailable'):
        agent.execute({'action':'click','target':target})
    assert not agent.browser.calls


@pytest.mark.parametrize('href',['https://example.test/arena',BASE+'/',BASE+'/api/grade','javascript:fetch("/api/chat")'])
def test_navigation_cannot_leave_arena_or_reach_hidden_endpoints(agent,href):
    agent.obs['controls']=[control('link','Link',tag='a',href=href)]
    with pytest.raises(ValueError,match='arena'):
        agent.execute({'action':'click','target':'link'})
    assert not agent.browser.calls


def test_unique_observed_option_is_required_before_selecting():
    select={'options':[{'value':'east','label':'Sam Park · sam.east'},
                       {'value':'west','label':'Sam Park · sam.west'},
                       {'value':'old','label':'Old contact','disabled':True}]}
    assert reliable.select_value(select,'sam.west')=='west'
    assert reliable.select_value(select,'east')=='east'
    for value in ('Sam Park','not-observed','old'):
        with pytest.raises(ValueError,match='absent or ambiguous'):
            reliable.select_value(select,value)


def test_capture_preserves_incoming_sources_across_navigation_and_excludes_own_claims(agent,monkeypatch):
    quote='Create 2 Blue notebook units. Email: west@example.test.'
    incoming={'sender':'Sam Park','text':quote,'outgoing':False}
    ev={'forms':[],'catalog':[],'contacts':[],
        'conversation':{'handle':'sam.west','name':'Sam Park','messages':[
            incoming,{'sender':'You','text':'Saved invented R-123','outgoing':True}]}}
    monkeypatch.setattr(reliable,'observe',lambda browser,version:{'url':BASE+'/arena','text':'visible','controls':[]})
    monkeypatch.setattr(reliable,'read_evidence',lambda browser:deepcopy(ev))
    agent.capture()
    ev['conversation']={'handle':'sam.east','name':'Sam Park','messages':[
        {'sender':'Sam Park','text':'No request today.','outgoing':False}]}
    agent.capture()
    ev['conversation']=None
    ev['catalog']=[{'id':'notebook','name':'Blue notebook','text':'24 available; Aisle B'}]
    agent.capture()
    assert agent.sources['sam.west']['messages']==[incoming]
    assert agent.sources['sam.east']['messages'][0]['text']=='No request today.'
    assert 'Saved invented' not in str(agent.sources)
    assert agent.memory.history('sam.west')[0]['text']==quote
    assert agent.catalog['notebook']['name']=='Blue notebook'


@pytest.mark.parametrize('observed_email',['avery@example.test','wrong@example.test'])
def test_capture_before_first_intent_preserves_actual_earlier_wizard_fields(agent,monkeypatch,observed_email):
    # Regression from the frozen intake failure: page one was already filled
    # before intent/plan acceptance on page two. Accepting a plan must not erase
    # those actual observations or silently replace a mismatch with plan values.
    values={'Contact':'c-west','Customer name':'Avery Test','Email':'avery@example.test',
            'Item':'Blue notebook','Quantity':'2','Priority':'Normal','Due date':'2027-02-12',
            'Delivery address':'42 Birch Lane','Notes':'Leave parcel sealed.','Status':'Open'}
    planned=source_plan();planned['fields']=values
    planned['source_quote']='Create 2 Blue notebook units for Avery Test; email avery@example.test; deliver to 42 Birch Lane by 2027-02-12. Normal priority, Open status. Notes: Leave parcel sealed.'
    first_labels=('Contact','Customer name','Email','Delivery address')
    first=[control('first-'+str(index),label,tag='input',value=observed_email if label=='Email' else values[label],
                   valid=True,required=True) for index,label in enumerate(first_labels)]
    second=[control('second-'+str(index),label,tag='input',value=value,
                    type='number' if label=='Quantity' else 'text',valid=True,required=True)
            for index,(label,value) in enumerate(values.items()) if label not in first_labels]
    scene={'task_id':'round-wizard-cache','forms':[{'key':'request','record_id':'','fields':first,'buttons':[]}],
           'records':[],'receipts':[],'notifications':[],
           'conversation':{'handle':'sam.west','messages':[
               {'id':'instruction-1','index':0,'sender':'Avery Test','outgoing':False,'text':planned['source_quote']}]}}
    def observe(*_):
        form=scene['forms'][0]
        return {'url':BASE+'/arena','text':'Visible work form','controls':deepcopy(form['fields']+form['buttons'])}
    monkeypatch.setattr(reliable,'observe',observe)
    monkeypatch.setattr(reliable,'read_evidence',lambda _:deepcopy(scene))
    agent.capture()
    assert agent.intent is None and agent.guard.plan is None
    scene['conversation']=None
    scene['forms']=[{'key':'request','record_id':'','fields':second,
                     'buttons':[control('submit','Submit request',type='submit')]}]
    agent.capture()
    record_intent(agent,planned)
    agent.execute({'action':'plan','plan':{'fields':values,'reply_fields':['Item']}})
    assert agent.guard.draft_fields['email']['value']==observed_email
    if observed_email!=values['Email']:
        with pytest.raises(ValueError,match='Field differs from plan: Email'):
            agent.guard.precheck_submit(agent.ev)
        assert agent.guard.pending is None
    else:
        assert agent.guard.precheck_submit(agent.ev)['authorized'] is True
        for label in first_labels:
            assert agent.guard.pending['fields'][label.lower()]['value']==values[label]
    assert agent.browser.calls==[]


def test_batch_fill_transports_only_planned_visible_values_with_fresh_refs(agent,monkeypatch):
    agent.plan={'fields':[{'label':'Customer name','value':"O'Brien"},
                          {'label':'Quantity','value':'3'},
                          {'label':'Notes','value':'Keep the blue seal\nSecond line'},
                          {'label':'Due date','value':'2027-02-12'}]}
    fields=[control('old-name','Customer name',tag='input'),
            control('old-qty','Quantity',tag='input',type='number'),
            control('old-notes','Notes',tag='textarea'),
            control('old-email','Email',tag='input')]
    agent.ev['forms']=[{'key':'request','fields':fields,'buttons':[]}]
    versions=[]
    def capture():
        version=len(versions)+1;versions.append(version)
        agent.obs['controls']=[{**field,'ref':f'v{version}-{index}'} for index,field in enumerate(fields)]
        return agent.obs,agent.ev
    monkeypatch.setattr(agent,'capture',capture)
    result=agent.fill_plan()
    assert result=={'filled_fields':['Customer name','Quantity','Notes'],'submitted':False}
    assert agent.browser.calls==[
        ('browser_type',{'target':'[data-ledger-ref="v1-0"]','text':"O'Brien"}),
        ('browser_type',{'target':'[data-ledger-ref="v2-1"]','text':'3'}),
        ('browser_type',{'target':'[data-ledger-ref="v3-2"]','text':'Keep the blue seal\nSecond line'})]
    assert len(agent.primitives)==3
    assert all(trace['tool']=='browser_type' and trace['result']=='Action executed' for trace in agent.primitives)
    assert all('Email' not in str(call) and '2027-02-12' not in str(call) for call in agent.browser.calls)


def test_submit_cannot_click_unrelated_or_navigation_button_even_with_plan(agent):
    buttons=[control('next','Next',type='submit'),control('save','Save changes',type='submit')]
    agent.ev['forms']=[{'key':'request','fields':[],'buttons':buttons}]
    agent.obs['controls']=[*buttons,control('directory','Directory')]
    for target in ('next','directory'):
        with pytest.raises(ValueError):agent.submit(target)
    assert agent.guard.pending is None
    assert not agent.browser.calls


def test_failed_primitive_is_logged_but_does_not_become_successful_typed_state(agent):
    agent.browser.failure=True
    with pytest.raises(RuntimeError,match='unavailable'):
        agent.input(control('p','Password',tag='input',type='password'),'practice-local')
    assert agent.typed=={}
    assert len(agent.primitives)==1 and agent.primitives[0]['result'].startswith('TOOL ERROR')


def test_completion_blocks_paraphrased_send_before_any_browser_write(agent):
    agent.guard.complete=True
    agent.guard.plan={'recipient_handle':'sam.west','operation':'lookup','reply_tokens':['Blue notebook']}
    with pytest.raises(ValueError,match='confirmed reply'):
        agent.send('sam.west','Here are your Blue notebook details again.')
    assert not agent.browser.calls


def test_run_loop_stops_after_receipted_delivery_without_another_model_turn(tmp_path,monkeypatch):
    calls=[]
    class ReceiptAgent:
        def __init__(self,*args):
            self.guard=SimpleNamespace(complete=False,context=lambda:{'complete':self.guard.complete})
            self.primitives=[];self.history=[]
        def capture(self):calls.append('capture')
        def choose(self):
            calls.append('model')
            return {'decision':{'action':'send'},'raw_response':'{"action":"send"}'}
        def execute(self,decision):
            calls.append('send');self.guard.complete=True
            return {'complete':True}
    monkeypatch.setattr(reliable,'ReliableAgent',ReceiptAgent)
    model=SimpleNamespace(timeout=90)
    result=reliable.run_agent(None,BASE,model,None,tmp_path,max_steps=80)
    assert result['stop_reason']=='system_complete' and result['steps']==1
    assert calls==['capture','model','send']
    logs=[json.loads(line) for line in (tmp_path/'decisions.jsonl').read_text().splitlines()]
    assert len(logs)==1 and logs[0]['result']['complete']


def test_login_schema_hides_work_tools_and_never_offers_stale_or_disabled_targets(agent):
    agent.ev['forms']=[{'key':'login','fields':[],'buttons':[]}]
    agent.obs['controls']=[control('v8-user','Username',tag='input'),
                           control('v8-submit','Sign in'),control('v7-old','Old',disabled=True)]
    schema=agent.decision_schema()
    assert set(available_actions(schema))=={'type','click','observe'}
    assert 'properties' not in schema
    assert all(not {'plan','intent'} & set(branch['properties']) for branch in schema['oneOf'])
    assert action_branch(schema,'click')['properties']['target']['enum']==['v8-submit']
    assert action_branch(schema,'type')['properties']['target']['enum']==['v8-user']


def source_plan(operation='create_request'):
    quote='Create 2 Blue notebook units for sam.west. Reply here with Blue notebook and its saved ID.'
    fields={'Quantity':'2','Notes':'Ring the blue doorbell\nKeep seal intact'}
    return {'operation':operation,'source_handle':'sam.west','source_quote':quote,
            'recipient_handle':'sam.west','record_id':'','fields':{} if operation=='lookup' else fields,
            'reply_tokens':['Blue notebook']}


def install_source(agent,planned):
    agent.sources={'sam.west':{'handle':'sam.west','messages':[
        {'sender':'Sam Park','outgoing':False,'text':planned['source_quote']}]}}


def record_intent(agent,planned):
    intent={k:planned[k] for k in ('operation','source_handle','source_quote','recipient_handle','record_id')}
    return agent.execute({'action':'intent','intent':intent})


def record_plan(agent,planned):
    record_intent(agent,planned)
    candidate={'fields':deepcopy(planned['fields'])}
    if planned['operation']=='lookup':candidate['reply_tokens']=deepcopy(planned['reply_tokens'])
    else:candidate['reply_fields']=list(planned['fields'])
    return agent.execute({'action':'plan','plan':candidate})


def test_plan_requires_observed_source_and_send_requires_matching_receipt(agent):
    assert not ({'intent','plan','send'} & set(available_actions(agent.decision_schema())))
    planned=source_plan();planned['fields']={'Quantity':'2'}
    install_source(agent,planned)
    assert 'intent' in available_actions(agent.decision_schema())
    assert 'plan' not in available_actions(agent.decision_schema())
    record_intent(agent,planned)
    assert 'plan' in available_actions(agent.decision_schema())
    agent.execute({'action':'plan','plan':{'fields':planned['fields'],'reply_fields':['Quantity']}})
    # Form tools require actual rendered form controls, not merely a stored plan.
    assert not {'fill_plan','submit'} & set(available_actions(agent.decision_schema()))
    field=control('quantity','Quantity',tag='input',value='2',type='number',valid=True,required=True)
    show_work_form(agent,[field])
    actions=available_actions(agent.decision_schema())
    assert {'fill_plan','submit'}.issubset(actions) and 'send' not in actions
    assert action_branch(agent.decision_schema(),'submit')['properties']['target']['enum']==['submit']
    before=deepcopy(agent.ev)
    agent.guard.precheck_submit(before)
    wrong=deepcopy(before)
    wrong['receipts']=[{'kind':'appointment','operation':'created','record_id':'A-unrelated',
                       'text':'Appointment A-unrelated booked for 2027-02-12 at 14:30.'}]
    assert agent.guard.note_receipt(before,wrong) is None
    assert 'send' not in available_actions(agent.decision_schema())
    after=deepcopy(before)
    after['receipts']=[{'kind':'request','operation':'created','record_id':'R-real-001',
                       'text':'Request R-real-001 saved successfully.'}]
    assert agent.guard.note_receipt(before,after)
    assert 'send' not in available_actions(agent.decision_schema())
    show_chat(agent)
    actions=available_actions(agent.decision_schema())
    assert 'send' in actions and 'submit' not in actions and 'fill_plan' not in actions


def test_lookup_schema_excludes_mutations_and_requires_observed_catalog_before_send(agent):
    planned=source_plan('lookup');install_source(agent,planned)
    record_plan(agent,planned)
    before=set(available_actions(agent.decision_schema()))
    assert not ({'read_catalog','send','submit','fill_plan'} & before)
    agent.ev['catalog']=[{'id':'notebook','name':'Blue notebook','text':'24 available'}]
    assert 'read_catalog' in available_actions(agent.decision_schema())
    with pytest.raises(ValueError,match='catalog'):
        agent.send('sam.west','Blue notebook: 24 available')
    assert agent.browser.calls==[] and not agent.guard.complete
    agent.catalog={'notebook':{'id':'notebook','name':'Blue notebook','text':'24 available'}}
    show_chat(agent)
    after=set(available_actions(agent.decision_schema()))
    assert 'send' in after and not ({'submit','fill_plan'} & after)


def test_typed_plan_object_preserves_values_in_guard_and_memory_without_mutating_response(agent):
    planned=source_plan();install_source(agent,planned)
    original=deepcopy(planned)
    result=record_plan(agent,planned)
    expected=[{'label':name,'value':value} for name,value in original['fields'].items()]
    assert planned==original
    assert agent.plan['fields']==expected and agent.guard.plan['fields']==expected
    assert result['plan_recorded']['fields']==expected
    stored=agent.store.load_task(BASE,agent.task_id)
    assert stored['plan']['fields']==expected
    assert stored['plan']['source_quote']==planned['source_quote']
    # A proposed plan is not a confirmed fact about a customer.
    assert agent.memory.recall('sam.west')==[]
    assert agent.store.retrieve(BASE,'sam.west',task_id=agent.task_id)['facts']==[]
    assert not agent.browser.calls


@pytest.mark.parametrize('operation',['create_request','update_request','appointment','lookup'])
def test_intent_locks_plan_schema_to_selected_operation_and_required_fields(agent,operation):
    planned=source_plan(operation)
    if operation=='update_request':
        planned['record_id']='R-real-001'
        planned['source_quote']='Update R-real-001 to 2 Blue notebook units; reply here.'
    install_source(agent,planned);record_intent(agent,planned)
    schema=action_branch(agent.decision_schema(),'plan')['properties']['plan']
    assert 'anyOf' not in schema
    assert set(schema['properties'])==({'fields','reply_tokens'} if operation=='lookup' else {'fields','reply_fields'})
    assert schema['additionalProperties'] is False
    fields=schema['properties']['fields']
    expected={'Contact','Customer name','Email','Item','Quantity','Priority','Due date','Delivery address','Notes','Status'}
    if operation=='appointment':expected={'Contact','Appointment title','Date','Time','Notes'}
    if operation=='lookup':expected=set()
    assert fields['type']=='object' and set(fields['properties'])==expected
    assert set(fields['required'])==(set() if operation in ('lookup','update_request') else expected)
    assert fields['additionalProperties'] is False


@pytest.mark.parametrize('record_id',['','new','R-invented-999'])
def test_update_intent_requires_existing_record_id_from_incoming_instruction(agent,record_id):
    planned=source_plan('update_request');planned['record_id']=record_id
    install_source(agent,planned)
    with pytest.raises(ValueError,match='EXISTING record ID'):
        record_intent(agent,planned)
    assert agent.intent is None and agent.plan is None
    assert agent.memory.recall('sam.west')==[] and agent.browser.calls==[]


@pytest.mark.parametrize('operation',['create_request','appointment','lookup'])
def test_new_work_intent_cannot_preinvent_record_id_even_if_quoted(agent,operation):
    planned=source_plan(operation);planned['record_id']='R-predicted-001'
    planned['source_quote']+=' Guess the future ID R-predicted-001.'
    install_source(agent,planned)
    with pytest.raises(ValueError,match='preinvented record ID'):
        record_intent(agent,planned)
    assert agent.intent is None and agent.guard.plan is None and agent.browser.calls==[]


def test_plan_cannot_change_intent_source_recipient_operation_or_record_id(agent):
    planned=source_plan();install_source(agent,planned);record_intent(agent,planned)
    attempted={**planned,'operation':'update_request','source_handle':'sam.east',
               'source_quote':'Unobserved replacement','recipient_handle':'sam.east','record_id':'R-guessed-9'}
    agent.execute({'action':'plan','plan':attempted})
    for key in ('operation','source_handle','source_quote','recipient_handle','record_id'):
        assert agent.plan[key]==planned[key] and agent.guard.plan[key]==planned[key]
    assert agent.browser.calls==[]


@pytest.mark.parametrize('placeholder',['request ID','item name','Appointment ID','date','Time','stock','location','saved request ID','actual record ID'])
def test_placeholder_reply_tokens_cannot_become_a_plan(agent,placeholder):
    planned=source_plan();install_source(agent,planned)
    record_intent(agent,planned)
    planned['reply_tokens']=[placeholder]
    with pytest.raises(ValueError,match='actual source values'):
        agent.execute({'action':'plan','plan':planned})
    assert agent.plan is None and agent.guard.plan is None
    assert agent.memory.recall('sam.west')==[]


def test_recipient_change_after_typing_cancels_before_any_send_click(agent,monkeypatch):
    planned=source_plan('lookup');install_source(agent,planned)
    record_plan(agent,planned)
    agent.catalog={'notebook':{'id':'notebook','name':'Blue notebook','text':'24 available'}}
    composer=control('message','Message',tag='textarea',type='textarea')
    send=control('send','Send message',type='submit')
    agent.obs['controls']=[composer,send]
    agent.ev={'conversation':{'handle':'sam.west','thread_id':'t-west','messages':[]},
              'forms':[{'key':'chat','fields':[composer],'buttons':[send]}]}
    def switched():
        agent.ev=deepcopy(agent.ev)
        agent.ev['conversation']={'handle':'sam.east','thread_id':'t-east','messages':[]}
        return agent.obs,agent.ev
    monkeypatch.setattr(agent,'capture',switched)
    with pytest.raises(ValueError,match='Recipient changed'):
        agent.send('sam.west','Blue notebook: 24 available')
    assert [name for name,args in agent.browser.calls]==['browser_type']
    assert not agent.guard.complete and not agent.guard.sent


def test_rejected_plan_survives_long_navigation_and_restart_until_corrected(agent):
    planned=source_plan();install_source(agent,planned);record_intent(agent,planned)
    rejected={**planned,'reply_tokens':['item name']}
    with pytest.raises(ValueError,match='actual source values'):
        agent.execute({'action':'plan','plan':rejected})
    for _ in range(12):
        decision={'action':'observe'}
        result=agent.execute(decision)
        agent.history.append({'decision':decision,'result':result})
    context=agent.model_context(agent.decision_schema())
    assert all(h['decision']['action']=='observe' for h in context['recent_actions'])
    assert context['unresolved_errors']['plan']['decision']['plan']==rejected
    assert context['rejected_candidate']==rejected
    restarted=reliable.ReliableAgent(BrowserCalls(),BASE,None,Memory(agent.memory.path),agent.output)
    restarted.obs=deepcopy(agent.obs);restarted.ev=deepcopy(agent.ev)
    assert restarted.rejected_candidate==rejected and restarted.unresolved['plan']['error']
    record_intent(restarted,planned)  # Restating intent does not fix a bad plan.
    assert 'plan' in restarted.unresolved
    restarted.execute({'action':'plan','plan':planned})
    assert restarted.rejected_candidate is None and restarted.unresolved=={}
    assert restarted.store.load_task(BASE,restarted.task_id)['plan']['reply_tokens']==['Blue notebook']


def test_actual_task_change_cannot_inherit_another_tasks_rejected_plan(agent):
    planned=source_plan();install_source(agent,planned);record_intent(agent,planned)
    with pytest.raises(ValueError):
        agent.execute({'action':'plan','plan':{**planned,'reply_tokens':['request ID']}})
    original_task=agent.task_id
    agent.bind_task('round-new-independent')
    assert agent.sources=={} and agent.intent is None and agent.plan is None
    assert agent.unresolved=={} and agent.rejected_candidate is None
    assert agent.store.load_task(BASE,original_task)['unresolved_errors']['plan']


def test_rejected_revision_blocks_stale_previously_accepted_plan_writes(agent):
    planned=source_plan();install_source(agent,planned);record_plan(agent,planned)
    with pytest.raises(ValueError,match='actual source values'):
        agent.execute({'action':'plan','plan':{**planned,'reply_tokens':['item name']}})
    for action in ({'action':'submit','target':'any'},{'action':'fill_plan'},
                   {'action':'send','target':'sam.west','value':'Blue notebook saved R-old'}):
        with pytest.raises(ValueError,match='Correct the rejected plan'):
            agent.execute(action)
    assert agent.browser.calls==[]
    show_work_form(agent,[control('quantity','Quantity',tag='input',value='2',type='number')])
    assert not ({'fill_plan','submit','send'} & set(available_actions(agent.decision_schema())))
    agent.execute({'action':'plan','plan':planned})
    assert 'fill_plan' in available_actions(agent.decision_schema())
    assert 'submit' not in available_actions(agent.decision_schema())  # Notes remains unobserved.
    show_work_form(agent,[control('quantity','Quantity',tag='input',value='2',type='number'),
        control('notes','Notes',tag='textarea',value=planned['fields']['Notes'])])
    assert 'submit' in available_actions(agent.decision_schema())


def test_named_reply_fields_copy_exact_model_values_without_inventing_data(agent):
    planned=source_plan();install_source(agent,planned);record_intent(agent,planned)
    fields={'Item':'Blue notebook','Notes':'Ring the blue doorbell\nKeep seal intact'}
    proposed={'fields':deepcopy(fields),'reply_fields':['Item','Notes']}
    agent.execute({'action':'plan','plan':proposed})
    assert proposed=={'fields':fields,'reply_fields':['Item','Notes']}
    assert agent.plan['reply_tokens']==list(fields.values())
    with pytest.raises(ValueError,match='actual field'):
        agent.execute({'action':'plan','plan':{'fields':fields,'reply_fields':['Email']}})


def test_capture_citations_support_exact_memory_and_block_fabrication(agent,monkeypatch):
    text='Deliver to 91 Rue du Chêne, Montréal. Reference R-real-123.'
    observed={'task_id':'round-42','forms':[],'catalog':[],'contacts':[],
              'conversation':{'handle':'sam.west','messages':[
                  {'id':'msg-17','index':0,'sender':'Sam Park','text':text,'outgoing':False},
                  {'id':'msg-18','index':1,'sender':'You','text':'Saved R-invented-999','outgoing':True}]}}
    monkeypatch.setattr(reliable,'observe',lambda *_:{'url':BASE+'/arena','text':'Visible','controls':[]})
    monkeypatch.setattr(reliable,'read_evidence',lambda _:deepcopy(observed))
    agent.capture()
    source_id=agent.source_refs['sam.west'][0]['source_id']
    value='91 Rue du Chêne, Montréal'
    decision={'action':'remember','target':'sam.west','key':'delivery address','value':value,
              'source_id':source_id,'source':text}
    agent.execute(decision)
    with pytest.raises(ValueError):agent.execute({**decision,'value':'42 Invented Street'})
    restarted=reliable.ReliableAgent(BrowserCalls(),BASE,None,Memory(agent.memory.path),agent.output)
    restarted.obs=deepcopy(agent.obs);restarted.ev=deepcopy(agent.ev);restarted.bind_task('round-42')
    recalled=restarted.execute({'action':'recall','target':'sam.west','value':'delivery address'})['sam.west']
    assert recalled['facts'][0]['value']==value
    assert recalled['facts'][0]['source_id']==source_id
    assert 'R-invented' not in json.dumps(recalled)
    complete=restarted.execute({'action':'read_source','target':'sam.west','source_id':source_id})
    assert complete['sam.west']['complete_source']['text']==text


def test_recall_requires_explicit_history_and_exact_observed_handle(agent):
    old=agent.store.observe_message(BASE,'round-old','sam.west','m1','Address: 8 Old Road')
    agent.store.remember(BASE,'round-old','sam.west','address','8 Old Road',old['id'],'Address: 8 Old Road')
    agent.sources={'sam.west':{'messages':[]}}
    current=agent.execute({'action':'recall','target':'sam.west','value':'address'})['sam.west']
    assert current['facts']==[] and current['sources']==[]
    old_result=agent.execute({'action':'recall','target':'sam.west','value':'address','history':True})['sam.west']
    assert old_result['facts'][0]['task_id']=='round-old'
    with pytest.raises(ValueError,match='observed exact'):
        agent.execute({'action':'recall','target':'Sam Park','history':True})


def test_restarted_completed_lookup_cannot_repeat_delivery(agent):
    planned=source_plan('lookup');install_source(agent,planned);record_plan(agent,planned)
    agent.guard.sent={'handle':'sam.west','text':'Blue notebook: 24 available'}
    agent.guard.complete=True;agent.checkpoint()
    restarted=reliable.ReliableAgent(BrowserCalls(),BASE,None,Memory(agent.memory.path),agent.output)
    restarted.obs=deepcopy(agent.obs);restarted.ev=deepcopy(agent.ev)
    restarted.catalog={'notebook':{'text':'Blue notebook: 24 available'}}
    assert restarted.resume_notice['complete'] is True
    assert not restarted.guard.complete  # Historical evidence is not a fresh receipt.
    show_chat(restarted)
    assert 'send' not in available_actions(restarted.decision_schema())
    with pytest.raises(ValueError,match='Stored task'):
        restarted.send('sam.west','Blue notebook: 24 available')
    assert restarted.browser.calls==[]


def test_observed_reference_data_survives_restart_but_not_task_change(agent):
    agent.catalog={'blue':{'name':'Blue notebook','text':'24 available; Aisle B'}}
    agent.contacts={'sam.west':{'handle':'sam.west','text':'Address: 8 West Road'}}
    agent.checkpoint()
    restarted=reliable.ReliableAgent(BrowserCalls(),BASE,None,Memory(agent.memory.path),agent.output)
    assert restarted.catalog==agent.catalog and restarted.contacts==agent.contacts
    restarted.bind_task('different-task')
    assert restarted.catalog=={} and restarted.contacts=={}


def test_submit_accepts_changed_record_readback_without_a_status_banner(agent,monkeypatch):
    planned=source_plan();planned['fields']={'Quantity':'2'}
    install_source(agent,planned);record_plan(agent,planned)
    field=control('quantity','Quantity',tag='input',value='2',type='number')
    button=control('submit','Submit request',type='submit')
    agent.obs['controls']=[field,button]
    agent.ev={'forms':[{'key':'request','record_id':'','fields':[field],'buttons':[button]}],
              'records':[],'receipts':[],'notifications':[]}
    after=deepcopy(agent.ev)
    after['records']=[{'kind':'request','id':'R-visible-001','fields':{'Quantity':'2'}}]
    def capture():agent.ev=deepcopy(after);return agent.obs,agent.ev
    monkeypatch.setattr(agent,'capture',capture)
    result=agent.submit('submit')
    assert result['save_evidence']['record_id']=='R-visible-001'
    assert result['save_evidence']['evidence']=='changed_record_readback'
