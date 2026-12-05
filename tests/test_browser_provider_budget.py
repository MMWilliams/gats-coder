"""Scripted providers/fake local HTTP only; no inference or exact tokenizer."""
from copy import deepcopy
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import math
import threading
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from ledger import browser
from ledger.browser import LocalOllama, function_tool


TOOLS=[function_tool('observe','Read a public page',{},[])]


@contextmanager
def local_provider(responses):
    calls=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            calls.append(payload)
            status,value=responses[min(len(calls)-1,len(responses)-1)]
            raw=json.dumps(value,ensure_ascii=False).encode('utf-8')
            self.send_response(status);self.send_header('Content-Length',str(len(raw)));self.end_headers()
            self.wfile.write(raw)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try: yield f'http://127.0.0.1:{server.server_port}',calls
    finally: server.shutdown();server.server_close();thread.join(timeout=3)


def scripted_client(counts, *, json_mode=False):
    client=LocalOllama(thinking=False);client.json_tools=json_mode;calls=[]
    values=iter(counts)
    def request(path,payload=None):
        calls.append(deepcopy(payload))
        item=next(values)
        if isinstance(item,BaseException): raise item
        response={'message':{'role':'assistant','content':json.dumps({'answer':'done'}) if 'format' in payload else 'done'}}
        if item is not None: response.update(item)
        return response
    client.request=request
    return client,calls


def assess(client,messages,tools=TOOLS,**kwargs):
    fn=getattr(client,'context_assessment',None)
    # Preserve the old character-based admission as the fail-before baseline.
    return fn(messages,tools,**kwargs) if fn else {'state':'normal','admitted':True,'telemetry':{}}


def test_saved12_counters_trigger_pressure_under_small_character_history_before_overflow():
    measured=[21000,22000,22900,31203,31640,32077,32514]
    client,calls=scripted_client([{'prompt_eval_count':n,'eval_count':192} for n in measured])
    messages=[{'role':'user','content':'public task'}]
    stopped=False
    for index in range(len(measured)):
        result=assess(client,messages)
        if result['state']!='normal': stopped=True;break
        client.chat(messages,TOOLS)
        messages.append({'role':'assistant','content':'small saved note '+str(index)})
    assert stopped, 'Provider pressure must stop ordinary admission before the saved32951/32768 overflow'
    assert len(calls)<len(measured) and len(json.dumps(messages))<2000


@pytest.mark.parametrize('mode',['native','json'])
def test_prepared_payload_is_detached_and_exact_dispatch_matches_assessment(mode):
    client,calls=scripted_client([{'prompt_eval_count':200,'eval_count':12}],json_mode=mode=='json')
    messages=[{'role':'system','content':'Keep exact roles'},{'role':'user','content':'Unicode ✓'}]
    tools=deepcopy(TOOLS)
    prepared=client.prepare_request(messages,tools)
    original=deepcopy(prepared.payload)
    messages[-1]['content']='caller mutation';tools[0]['function']['description']='changed'
    assert prepared.payload==original
    exposed=prepared.payload;exposed['messages'][0]['content']='nested mutation'
    assert prepared.payload==original
    clean_messages=[{'role':'system','content':'Keep exact roles'},{'role':'user','content':'Unicode ✓'}]
    before=client.context_assessment(clean_messages,TOOLS)
    client.chat(clean_messages,TOOLS)
    assert calls[0]==original and before['telemetry']['request_id']==client.provider_usage.request_id
    assert client.provider_usage.prompt_tokens==200 and client.provider_usage.output_tokens==12
    assert client.provider_usage.request_id==prepared.request_id


@pytest.mark.parametrize('counts',[None,{'prompt_eval_count':True,'eval_count':1},
    {'prompt_eval_count':-1,'eval_count':1},{'prompt_eval_count':10,'eval_count':False},
    {'cached_tokens':100,'eval_count':1}])
def test_missing_or_invalid_usage_remains_unknown(counts):
    client,_=scripted_client([counts]);client.chat([{'role':'user','content':'small'}],TOOLS)
    assert client.provider_usage.prompt_tokens is None and client.provider_usage.output_tokens is None
    result=client.context_assessment([{'role':'user','content':'small next'}],TOOLS)
    assert result['telemetry']['last_measured_prompt_tokens'] is None
    assert result['telemetry']['estimate_quality']!='exact'


def test_instances_model_template_mode_and_equal_byte_changes_do_not_borrow_exact_counts():
    client,_=scripted_client([{'prompt_eval_count':1000,'eval_count':20}])
    first=[{'role':'user','content':'a'*1200}];client.chat(first,TOOLS)
    other=LocalOllama(thinking=False)
    assert other.context_assessment(first,TOOLS)['telemetry']['last_measured_prompt_tokens'] is None
    replacement=[{'role':'user','content':'/'*1200}]
    changed=client.context_assessment(replacement,TOOLS)
    assert changed['telemetry']['uncertainty_tokens']>0 and changed['telemetry']['estimate_quality']!='exact'
    tools=deepcopy(TOOLS);tools[0]['function']['description']='Code a public page'
    schema_change=client.prepare_request(first,tools)
    assert schema_change.contract_id!=client.prepare_request(first,TOOLS).contract_id
    client.model='other-model'
    assert client.context_assessment(first,TOOLS)['telemetry']['matching_anchor'] is False
    client.json_tools=True
    assert client.context_assessment(first,TOOLS)['telemetry']['matching_anchor'] is False


def test_epoch_drops_old_prompt_floor_without_claiming_exact_removed_tokens():
    client,_=scripted_client([{'prompt_eval_count':24000,'eval_count':100}])
    original=[{'role':'user','content':'x'*35000}]
    client.chat(original,TOOLS)
    assert client.context_assessment(original,TOOLS)['state']!='normal'
    client.new_context_epoch()
    fresh=client.context_assessment([{'role':'user','content':'continue from exact verified checkpoint'}],TOOLS)
    assert fresh['state']=='normal' and fresh['telemetry']['last_measured_prompt_tokens'] is None
    assert fresh['telemetry']['estimate_quality']!='exact'


def test_recovery_is_bounded_by_actual_attempts_including_unknown_failure():
    client,calls=scripted_client([{'prompt_eval_count':12000,'eval_count':25}]*3)
    for _ in range(3):
        client.chat([{'role':'user','content':'chosen checkpoint'}],TOOLS,recovery=True)
    with pytest.raises(browser.ContextBudgetError):
        client.chat([{'role':'user','content':'another chosen checkpoint'}],TOOLS,recovery=True)
    assert len(calls)==3 and all(c['options']['num_predict']<=2048 for c in calls)
    client.new_context_epoch()
    assert client.context_assessment([{'role':'user','content':'fresh'}],TOOLS,recovery=True)['admitted']


def test_normal_sampler_unchanged_and_unsafe_native_to_json_fallback_is_not_sent():
    cause=HTTPError('http://127.0.0.1:11434/api/chat',500,'error',{},io.BytesIO(b'invalid tool call arguments'))
    error=RuntimeError('Local Ollama returned HTTP 500 for /api/chat');error.__cause__=cause
    client,calls=scripted_client([error])
    original=client.generation_options()
    with pytest.raises(browser.ContextBudgetError):
        client.chat([{'role':'user','content':'checkpoint'}],TOOLS,recovery=True)
    assert len(calls)==1 and client.generation_options()==original
    telemetry=client.context_assessment([{'role':'user','content':'again'}],TOOLS,recovery=True)['telemetry']
    assert telemetry['recovery_generated_tokens'] is None and telemetry['recovery_budget_charged_tokens']==2048


def test_unknown_recovery_usage_fails_before_model_tool_dispatch():
    client,calls=scripted_client([None])
    with pytest.raises(browser.ContextBudgetError): client.chat([{'role':'user','content':'recovery'}],TOOLS,recovery=True)
    assert len(calls)==1 and client.context_assessment([{'role':'user','content':'again'}],TOOLS,recovery=True)['state']=='insufficient'
    telemetry=client.context_assessment([{'role':'user','content':'again'}],TOOLS,recovery=True)['telemetry']
    assert telemetry['recovery_generated_tokens'] is None and telemetry['recovery_budget_charged_tokens']==2048


def test_lazy_new_instance_construction_still_prepares_without_init():
    client=LocalOllama.__new__(LocalOllama)
    client.model='lazy-test';client.thinking=False;client.json_tools=False
    prepared=client.prepare_request([{'role':'user','content':'public'}],TOOLS)
    assert prepared.payload['model']=='lazy-test' and prepared.payload['options']['num_ctx']==32768


def test_typed_provider_context_rejection_uses_only_numeric_metadata():
    from ledger.browser_budget import parse_context_rejection
    text='{"error":"{\\"error\\":{\\"code\\":400,\\"message\\":\\"request (32951 tokens) exceeds the available context size (32768 tokens), try increasing it\\",\\"type\\":\\"exceed_context_size_error\\",\\"n_prompt_tokens\\":32951,\\"n_ctx\\":32768}}"}'
    result=parse_context_rejection(text.encode())
    assert result=={'requested_tokens':32951,'context_limit':32768}
    assert parse_context_rejection(b'private unrelated error32768') is None


@pytest.mark.parametrize('mode',['native','json'])
def test_preparation_preserves_original_top_nested_schema_and_tool_order(mode):
    client=LocalOllama(thinking=False);client.json_tools=mode=='json'
    ordered=[function_tool('zeta','First',{'zeta':{'type':'string'},'alpha':{'type':'string'}},['zeta','alpha']),
             function_tool('alpha','Second',{},[])]
    messages=[{'role':'user','content':'original'}]
    prepared=client.prepare_request(messages,ordered);payload=prepared.payload
    assert list(payload)==['model','messages','tools' if mode=='native' else 'format','stream','think','keep_alive','truncate','shift','options']
    assert list(payload['messages'][-1])==['role','content']
    if mode=='native':
        assert [x['function']['name'] for x in payload['tools']]==['zeta','alpha']
        props=payload['tools'][0]['function']['parameters']['properties']
    else:
        branches=payload['format']['oneOf']
        assert [x['properties']['tool']['enum'][0] for x in branches[:-1]]==['zeta','alpha']
        props=branches[0]['properties']['arguments']['properties']
    assert list(props)==['zeta','alpha']


def test_actual_http_usage_tracks_lowered_wire_output_cap_not_assumed_default():
    class Lowered(LocalOllama):
        def request(self,path,payload=None):
            if path=='/api/chat':
                payload=deepcopy(payload);payload['options']['num_predict']=512
            return super().request(path,payload)
    response={'message':{'role':'assistant','content':'done'},'prompt_eval_count':1200,'eval_count':15}
    with local_provider([(200,response)]) as (origin,calls):
        client=Lowered(base_url=origin,thinking=False)
        initial=client.context_assessment([{'role':'user','content':'public'}],TOOLS)
        assert client.chat([{'role':'user','content':'public'}],TOOLS)['content']=='done'
    assert initial['telemetry']['output_reserve']==8192 and calls[0]['options']['num_predict']==512
    assert client.provider_usage.output_limit==512 and client.provider_usage.prompt_tokens==1200
    assert client.budget_telemetry()['assessment']['telemetry']['request_id']==client.provider_usage.request_id


@pytest.mark.parametrize('change',['context','output','history','schema'])
def test_unsafe_downstream_payload_mutations_are_blocked_before_http(change):
    class Mutated(LocalOllama):
        def request(self,path,payload=None):
            payload=deepcopy(payload)
            if change=='context': payload['options']['num_ctx']=65536
            elif change=='output': payload['options']['num_predict']=16384
            elif change=='history': payload['messages'][0]['content']='other instructions'
            else: payload['tools'][0]['function']['description']='other schema'
            return super().request(path,payload)
    with local_provider([(200,{'message':{'content':'unexpected'}})]) as (origin,calls):
        client=Mutated(base_url=origin)
        with pytest.raises(browser.ContextBudgetError) as caught:client.chat([{'role':'user','content':'public'}],TOOLS)
    assert calls==[] and caught.value.assessment['telemetry']['reason']=='prepared_request_changed_downstream'


def test_actual_context_http_rejection_is_typed_numeric_and_not_retried():
    response={'error':json.dumps({'error':{'code':400,'message':'request (32951 tokens) exceeds the available context size (32768 tokens), PRIVATE-DETAIL',
                                         'n_prompt_tokens':32951,'n_ctx':32768}})}
    with local_provider([(400,response)]) as (origin,calls):
        client=LocalOllama(base_url=origin,thinking=False)
        with pytest.raises(browser.ContextBudgetError) as caught:client.chat([{'role':'user','content':'public'}],TOOLS)
    assert len(calls)==1 and isinstance(caught.value.__cause__,HTTPError)
    assert str(caught.value)=='Local Ollama returned HTTP 400 for /api/chat'
    assert caught.value.assessment['telemetry']['provider_rejection']=={'requested_tokens':32951,'context_limit':32768}
    assert 'PRIVATE' not in json.dumps(caught.value.assessment) and 'PRIVATE' not in str(caught.value)
    assert client.context_assessment([{'role':'user','content':'public'}],TOOLS)['state']=='insufficient'
    assert client.context_assessment([{'role':'user','content':'public plus a tiny change'}],TOOLS)['state']=='insufficient'


def test_equal_byte_unicode_and_template_replacement_keep_uncertainty():
    client,_=scripted_client([{'prompt_eval_count':1400,'eval_count':50}])
    client._template_id='template-one'
    messages=[{'role':'user','content':'!'*3000}];client.chat(messages,TOOLS)
    unicode=[{'role':'user','content':'汉'*1000}]
    assert client.prepare_request(messages,TOOLS).wire_bytes==client.prepare_request(unicode,TOOLS).wire_bytes
    assessment=client.context_assessment(unicode,TOOLS)
    assert assessment['telemetry']['next_prompt_estimate']>1400 and assessment['telemetry']['uncertainty_tokens']>0
    assert assessment['telemetry']['estimate_exact'] is False
    client._template_id='template-two'
    assert client.context_assessment(messages,TOOLS)['telemetry']['matching_anchor'] is False


def test_image_heavy_unknown_request_refuses_without_claiming_exact_image_tokens():
    client,calls=scripted_client([])
    messages=[{'role':'user','content':'inspect image','images':['x'*100000]}]
    assessment=client.context_assessment(messages,TOOLS)
    assert assessment['state']=='insufficient' and not assessment['admitted']
    assert assessment['telemetry']['estimate_exact'] is False
    assert assessment['telemetry']['last_measured_prompt_tokens'] is None
    assert assessment['telemetry']['estimate_quality']=='uncalibrated_wire_byte_heuristic'
    with pytest.raises(browser.ContextBudgetError): client.chat(messages,TOOLS)
    assert calls==[] and messages[0]['images']==['x'*100000]


@pytest.mark.parametrize('recovery',[False,True])
def test_actual_counters_survive_an_outer_post_response_metering_rejection(recovery):
    class Rejected(LocalOllama):
        def request(self,path,payload=None):
            response=super().request(path,payload)
            raise RuntimeError('Outer metering guard rejected response')
    response={'message':{'content':'done'},'prompt_eval_count':1700,'eval_count':100}
    with local_provider([(200,response)]) as (origin,calls):
        client=Rejected(base_url=origin)
        with pytest.raises(RuntimeError,match='Outer metering'):
            client.chat([{'role':'user','content':'public'}],TOOLS,recovery=recovery)
    assert len(calls)==1 and client.provider_usage.prompt_tokens==1700 and client.provider_usage.output_tokens==100
    if recovery:
        telemetry=client.context_assessment([{'role':'user','content':'again'}],TOOLS,recovery=True)['telemetry']
        assert telemetry['recovery_generated_tokens']==100 and telemetry['recovery_budget_charged_tokens']==2048


def test_a_wrapper_cannot_hide_an_additional_wire_retry_inside_one_recovery_attempt():
    class Retrying(LocalOllama):
        def request(self,path,payload=None):
            try:return super().request(path,payload)
            except RuntimeError:return super().request(path,payload)
    with local_provider([(500,{'error':'provider failed'})]) as (origin,calls):
        client=Retrying(base_url=origin)
        with pytest.raises(browser.ContextBudgetError) as caught:
            client.chat([{'role':'user','content':'public'}],TOOLS,recovery=True)
    assert len(calls)==1 and caught.value.assessment['telemetry']['reason']=='prepared_request_already_dispatched'


def test_added_bytes_are_billed_at_the_measured_marginal_rate():
    budget=browser.RequestBudget()
    client=LocalOllama(thinking=False)
    first=[{'role':'user','content':'start'}]
    a=client.prepare_request(first,TOOLS)
    budget.observe(a,{'prompt_eval_count':1000,'eval_count':20})
    assert budget.assess(a).telemetry['added_token_rate']==1.0  # nothing measured yet
    second=first+[{'role':'user','content':'p'*4000}]
    b=client.prepare_request(second,TOOLS)
    added=len(json.dumps(second[-1],ensure_ascii=False,separators=(',',':')).encode())
    budget.observe(b,{'prompt_eval_count':1020+round(.35*added),'eval_count':30})
    marginal=round(.35*added)/added
    assert budget.marginal[b.provider_id]==pytest.approx(marginal)
    third=second+[{'role':'user','content':'q'*3000}]
    more=len(json.dumps(third[-1],ensure_ascii=False,separators=(',',':')).encode())
    t=budget.assess(client.prepare_request(third,TOOLS)).telemetry
    assert t['matching_anchor'] is True
    expected=1020+round(.35*added)+30+math.ceil(more*marginal*1.2)
    assert t['next_prompt_estimate']==expected


def test_menu_change_keeps_the_anchor_but_never_bills_above_the_calibrated_estimate():
    budget=browser.RequestBudget()
    client=LocalOllama(thinking=False)
    messages=[{'role':'user','content':'x'*2000}]
    small=client.prepare_request(messages,TOOLS)
    budget.observe(small,{'prompt_eval_count':700,'eval_count':10})
    menu=TOOLS+[function_tool('tool_%d'%i,'Unused action. '*40,{},[]) for i in range(20)]
    big=client.prepare_request(messages,menu)
    assert big.contract_id!=small.contract_id
    t=budget.assess(big).telemetry
    calibrated=math.ceil(big.prompt_input_bytes*(700/small.prompt_input_bytes)*1.2)+512
    assert t['matching_anchor'] is True and t['next_prompt_estimate']<=calibrated
    budget.new_epoch()
    assert budget.assess(big).telemetry['matching_anchor'] is False
