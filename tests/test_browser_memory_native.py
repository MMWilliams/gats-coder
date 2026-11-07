"""Actual Ledger conversation plumbing with scripted HTTP and real SQLite.

Acceptance is defined before implementation in
docs/browser-memory-native-verification.md. No model is called by these tests.
"""
from copy import deepcopy
import hashlib
import inspect
import io
import json
import sqlite3
import sys
import urllib.error

import pytest

from experiments import browser_memory_native as native
from experiments import browser_memory_recall as original
from experiments.browser_lab.memory import MemoryStore
from experiments.browser_lab.prompt_only import tool_contract


class ScriptTransport:
    def __init__(self, specification, *, wrong_value=False, store_final_early=False,
                 retrieve_final_early=False, no_retrieve_final=False, length_on_final=False):
        self.specification = specification
        self.requests = []
        self.responses = []
        self.wrong_value = wrong_value
        self.store_final_early = store_final_early
        self.retrieve_final_early = retrieve_final_early
        self.no_retrieve_final = no_retrieve_final
        self.length_on_final = length_on_final

    def __call__(self, path, payload):
        if path == '/api/show':
            return {'details':{'format':'gguf'},'capabilities':['tools','thinking'],
                    'template':"message.reasoning_content content.split('</think>') split('<think>')"}
        assert path == '/api/chat'
        self.requests.append(deepcopy(payload))
        user = next(message['content'] for message in payload['messages'] if message['role']=='user')
        context = json.loads(user.split('Starting task data:\n',1)[1])
        phase = context['phase']
        results = [json.loads(message['content']) for message in payload['messages'] if message['role']=='tool']
        step = len(results)
        name, args = None, {}
        if phase == 'store' and not self.store_final_early:
            if step in (0,2):
                source = next(source for source in context['incoming_sources'] if source['handle']==original.TARGET)
                key = self.specification['keys'][step//2]
                value = self.specification['expected'][key]
                if step == 0:
                    value += '.'  # Explicit commit, not storage, narrows this candidate.
                name, args = 'remember', {'contact_handle':original.TARGET,'key':key,'value':value,
                    'source_id':source['source_id'],'source_quote':source['text']}
            elif step in (1,3):
                candidate = results[-1]['candidate']
                value = candidate['value']
                if step == 1 and not self.wrong_value:
                    value = self.specification['expected'][candidate['key']]
                name, args = 'commit_memory', {'contact_handle':original.TARGET,
                    'candidate_id':candidate['candidate_id'],'value':value,
                    'value_kind':'field_fragment' if step==1 else 'sentence_text',
                    'punctuation_role':'outside_value' if step==1 else 'part_of_value',
                    'reason':'The model chooses this field boundary from the source clause.'}
        elif phase == 'retrieve' and not self.retrieve_final_early:
            if step == 0:
                name, args = 'recall', {'contact_handle':original.TARGET,'query':'delivery address preference','history':True}
            elif step == 1:
                # Retrieval follows actual database results, not fixture values.
                facts = {fact['key']:fact for fact in results[0]['facts']}
                name, args = 'answer', {'contact_handle':original.TARGET,'fields':[
                    {'key':key,'value':facts.get(key,{}).get('value','missing'),
                     'source_id':facts.get(key,{}).get('source_id',9999)} for key in context['requested_keys']]}
            elif self.no_retrieve_final:
                name, args = 'read_source', {'contact_handle':original.TARGET,'source_id':results[0]['sources'][0]['id']}
        message = {'role':'assistant','thinking':f'My own {phase} plan at step {step}.','content':''}
        if name:
            message['tool_calls'] = [{'id':f'{phase}-{step}','function':{'name':name,'arguments':args}}]
        else:
            message['content'] = f'My natural {phase} final answer.'
        response = {'message':message,'done_reason':'length' if phase=='retrieve' and not name and self.length_on_final else 'stop'}
        self.responses.append(deepcopy(response))
        return response


class JsonScriptTransport(ScriptTransport):
    """HTTP responses for actual LocalOllama JSON decoding, not a fake chat loop."""
    def __call__(self,path,payload):
        response = super().__call__(path,payload)
        if path=='/api/chat':
            assert 'format' in payload and 'tools' not in payload
            message = response['message']
            if message.get('tool_calls'):
                function = message['tool_calls'][0]['function']
                value = {'tool':function['name'],'arguments':function['arguments']}
            else:
                value = {'answer':message['content']}
            response['message'] = {'content':json.dumps(value),'thinking':message['thinking']}
        return response


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def phase_requests(transport,phase):
    return [request for request in transport.requests
            if f'"phase": "{phase}"' in next(m['content'] for m in request['messages'] if m['role']=='user')]


def test_real_native_loop_reopens_sqlite_preserves_state_and_model_selects_final(tmp_path):
    spec = original.fixture(20261103)
    transport = ScriptTransport(spec)
    stores = []
    def factory(path):
        result = MemoryStore(path)
        stores.append(result)
        return result
    output = tmp_path/'run'
    report = native.run_probe(output,request_transport=transport,store_factory=factory)
    assert report['passed'] and report['grade_calls']==1
    assert len(stores)==2 and stores[0] is not stores[1] and stores[0].path==stores[1].path
    assert [phase['decisions'] for phase in report['phases']] == [5,3]
    assert [phase['tool_calls'] for phase in report['phases']] == [4,2]
    assert all(phase['native_model_final'] and phase['stop_reason']=='model_final' for phase in report['phases'])
    assert report['model_memory_action_counts'] == {'remember':2,'commit_memory':2,'recall':1,'answer':1}
    assert report['model_successful_candidate_calls'] == report['model_successful_commit_calls'] == 2
    assert report['automatic_source_archives']==3 and len(report['fixture_seeded_other_site_fact_ids'])==2
    with sqlite3.connect(output/'memory.sqlite3') as db:
        rows = db.execute('SELECT value,status,review_json FROM browser_memory_candidates ORDER BY id').fetchall()
    assert rows[0][0] == spec['expected']['Delivery address']+'.'
    assert json.loads(rows[0][2])['value'] == spec['expected']['Delivery address']
    assert all(row[1]=='committed' for row in rows)
    manifest = load(output/'manifest.json')
    assert manifest['options']['num_ctx']==32768 and manifest['options']['num_predict']==8192
    assert manifest['max_steps_per_phase']==manifest['max_tools_per_phase']==12
    assert manifest['seconds_per_phase']==90 and manifest['check_complete'] is None
    assert manifest['request_transport']=='injected_test_transport'
    history = load(output/'01-store/action-history.json')
    assert history[-1] == {'decision':{'action':'done'},'origin':'model_final',
                          'result':{'final_answer':'My natural store final answer.'}}
    assert report['source_unchanged'] and load(output/'report.json')['passed']


def test_actual_localollama_replays_assistant_thinking_and_tool_id_with_one_user_prompt(tmp_path):
    transport = ScriptTransport(original.fixture(20261103))
    native.run_probe(tmp_path/'run',request_transport=transport)
    requests = phase_requests(transport,'store')
    first_response = transport.responses[0]['message']
    replayed = requests[1]['messages'][2]
    assert replayed['thinking'] == first_response['thinking']
    assert first_response['thinking'] in replayed['content'] and '<think>' in replayed['content']
    assert replayed['tool_calls'] == first_response['tool_calls']
    assert requests[1]['messages'][3]['role']=='tool'
    assert requests[1]['messages'][3]['tool_call_id']==first_response['tool_calls'][0]['id']
    for request in transport.requests:
        assert len([m for m in request['messages'] if m['role']=='user'])==1
        assert request['truncate'] is False and request['shift'] is False
        assert request['think'] is True and 'tools' in request and 'format' not in request


def test_fresh_retrieval_context_has_no_old_values_source_ids_or_transcript(tmp_path):
    spec = original.fixture(20261103)
    transport = ScriptTransport(spec)
    native.run_probe(tmp_path/'run',request_transport=transport)
    first = phase_requests(transport,'retrieve')[0]
    assert [message['role'] for message in first['messages']] == ['system','user']
    user = first['messages'][1]['content']
    context = json.loads(user.split('Starting task data:\n',1)[1])
    assert context['recent_actions']==[] and context['task_id']==spec['task_retrieve']
    assert 'incoming_sources' not in context
    assert spec['task_store'] not in user
    assert 'My own store plan' not in user and 'candidate_id' not in user and 'source_id' not in user
    for source in spec['sources']:
        assert source['text'] not in user
        assert all(value not in user for value in source['values'].values())
    next_request = phase_requests(transport,'retrieve')[1]
    recalled = json.loads(next_request['messages'][-1]['content'])
    assert len(recalled['facts'])==2 and all(fact['handle']==spec['target'] and fact['site']==spec['site'] for fact in recalled['facts'])


def test_static_schemas_match_actual_ledger_memory_tools_and_do_not_hide_final(tmp_path):
    transport = ScriptTransport(original.fixture(20261103))
    native.run_probe(tmp_path/'run',request_transport=transport)
    originals = {tool['function']['name']:tool for tool in tool_contract()}
    for phase,names in [('store',{'remember','commit_memory','cancel_memory'}),
                        ('retrieve',{'recall','read_source','answer'})]:
        requests = phase_requests(transport,phase)
        assert all(request['tools']==requests[0]['tools'] for request in requests)
        assert {tool['function']['name'] for tool in requests[0]['tools']}==names
        for tool in requests[0]['tools']:
            name = tool['function']['name']
            if name!='answer':
                assert tool==originals[name]
            assert 'contact_handle' in tool['function']['parameters']['properties']
            assert 'target' not in tool['function']['parameters']['properties']


def test_original_fixture_setup_grader_are_imported_unchanged():
    expected = {'fixture':'8c977b10bad2ec698be24fd77980ed12c5036b82db8d7a7eb6c02d1c28028586',
                'prepare_store':'2687a6c11cb3fc28d86320d872af323f648547e57581d51c3f070e0bdb66e450',
                'grade_probe':'93a26d8d3644c823efae3ddd76f77479dbcf275962e7ee393bf2f20e1ee76523'}
    for name,digest in expected.items():
        assert getattr(native,name) is getattr(original,name)
        text = inspect.getsource(getattr(native,name)).rstrip('\n')
        assert hashlib.sha256(text.encode()).hexdigest()==digest
    hashes = native.fingerprint()
    assert any(path.endswith('prompt_only.py') for path in hashes)
    assert any(path.endswith('browser_memory_native.py') for path in hashes)


def test_original_grader_runs_once_after_both_phases_without_model_feedback(tmp_path,monkeypatch):
    transport = ScriptTransport(original.fixture(20261103))
    calls = []
    def grade(*args,**kwargs):
        assert len(transport.requests)==8
        assert transport.responses[-1]['message']['content']=='My natural retrieve final answer.'
        calls.append(True)
        return original.grade_probe(*args,**kwargs)
    monkeypatch.setattr(native,'grade_probe',grade)
    result = native.run_probe(tmp_path/'run',request_transport=transport)
    assert calls==[True] and result['passed']
    serialized = json.dumps(transport.requests)
    for forbidden in ('"grade":','"checks":','"expected":'):
        assert forbidden not in serialized


@pytest.mark.parametrize('options,expected_check', [
    ({'wrong_value':True},'exact_two_model_stored_facts'),
    ({'store_final_early':True},'exact_two_model_stored_facts'),
    ({'retrieve_final_early':True},'exact_answer_values_and_handle'),
])
def test_model_semantic_errors_or_early_finals_fail_original_acceptance(tmp_path,options,expected_check):
    transport = ScriptTransport(original.fixture(20261103),**options)
    report = native.run_probe(tmp_path/'run',request_transport=transport)
    assert not report['passed'] and report['grade_calls']==1
    assert any(check['name']==expected_check and not check['passed'] for check in report['grade']['checks'])


def test_recording_correct_answer_does_not_stop_loop_or_pass_without_model_final(tmp_path):
    transport = ScriptTransport(original.fixture(20261103),no_retrieve_final=True)
    report = native.run_probe(tmp_path/'run',request_transport=transport,max_steps=6)
    assert report['grade']['passed']  # Original value/citation criteria can pass.
    assert not report['passed'] and not report['phases'][1]['native_model_final']
    assert report['phases'][1]['stop_reason']=='resource_limit'
    assert report['phases'][1]['tool_calls']==6
    assert len(phase_requests(transport,'retrieve'))==6
    history = load(tmp_path/'run/02-retrieve/action-history.json')
    assert history[1]['decision']['action']=='answer' and history[1]['result']=={'answer_recorded':True}
    assert history[-1]['decision']['action']=='read_source'


def test_model_output_limit_after_correct_answer_is_not_a_native_final(tmp_path):
    transport = ScriptTransport(original.fixture(20261103),length_on_final=True)
    report = native.run_probe(tmp_path/'run',request_transport=transport)
    assert report['grade']['passed'] and not report['passed']
    assert not report['phases'][1]['native_model_final']
    assert report['phases'][1]['stop_reason']=='model_or_tool_error'
    assert 'token limit' in report['phases'][1]['error']


def test_tool_budget_cannot_be_turned_into_a_synthetic_model_done(tmp_path):
    transport = ScriptTransport(original.fixture(20261103))
    report = native.run_probe(tmp_path/'run',request_transport=transport,max_steps=4)
    assert report['phases'][0]['successful_commit_calls']==2
    assert report['phases'][0]['native_model_final'] is False
    assert report['phases'][0]['stop_reason']=='resource_limit'
    assert not report['passed']
    history = load(tmp_path/'run/01-store/action-history.json')
    assert history[-1]['decision']['action']=='commit_memory'
    assert all(entry['origin']=='model_tool_call' for entry in history)


def test_json_parser_fallback_is_logged_and_cannot_claim_native_acceptance(tmp_path):
    script = ScriptTransport(original.fixture(20261103))
    failed = False
    def transport(path,payload):
        nonlocal failed
        if path=='/api/chat' and not failed:
            failed = True
            cause = urllib.error.HTTPError('http://127.0.0.1:11434/api/chat',500,'parser failed',{},
                                           io.BytesIO(b'invalid tool call arguments'))
            raise RuntimeError('Simulated native parser HTTP 500') from cause
        response = script(path,payload)
        if path=='/api/chat' and 'format' in payload:
            message = response['message']
            if message.get('tool_calls'):
                function = message['tool_calls'][0]['function']
                content = {'tool':function['name'],'arguments':function['arguments']}
            else:
                content = {'answer':message['content']}
            response['message'] = {'content':json.dumps(content),'thinking':message['thinking']}
        return response
    report = native.run_probe(tmp_path/'run',request_transport=transport)
    assert report['grade']['passed'] and not report['passed']
    assert all(phase['native_model_final'] for phase in report['phases'])
    assert report['phases'][0]['json_fallback'] is True
    assert report['phases'][0]['http_calls']==report['phases'][0]['decisions']+1
    assert any(check['name']=='native_transport_no_fallback' and not check['passed'] for check in report['native_checks'])
    logs = [json.loads(line) for line in (tmp_path/'run/01-store/model-calls.jsonl').read_text(encoding='utf-8').splitlines()]
    assert 'error' in logs[0] and 'format' in logs[1]['payload']


def test_unknown_arguments_cannot_smuggle_an_action_or_foreign_scope(tmp_path):
    spec = original.fixture(20261103)
    store = MemoryStore(tmp_path/'memory.sqlite3')
    visible,_ = original.prepare_store(store,spec)
    phase = native.NativePhase('store',store,None,original.SITE,spec['task_store'],spec['handles'],
                               original.TARGET,spec['keys'],visible,output=tmp_path)
    source = next(source for source in visible if source['handle']==original.TARGET)
    arguments = {'contact_handle':original.TARGET,'key':spec['keys'][0],
                 'value':spec['expected'][spec['keys'][0]],'source_id':source['source_id'],'source_quote':source['text']}
    assert phase.call('remember',{**arguments,'action':'done'})['text'].startswith('TOOL ERROR')
    assert phase.call('remember',{**arguments,'contact_handle':original.OTHER_HANDLE})['text'].startswith('TOOL ERROR')
    assert phase.successful_proposals==[] and store.retrieve(original.SITE,original.TARGET)['facts']==[]


def test_inference_and_tool_deadlines_block_late_dispatch(tmp_path,monkeypatch):
    calls = []
    model = native.NativeModel(tmp_path,request_transport=lambda *a:calls.append(a))
    model.deadline = 10
    monkeypatch.setattr(native.time,'monotonic',lambda:11)
    with pytest.raises(native.BudgetExpired):
        model.chat([],[])
    assert calls==[]
    model.deadline = 12
    model.http_calls = model.max_decisions
    with pytest.raises(native.BudgetExpired,match='request limit'):
        model.request('/api/chat',{})
    spec = original.fixture(20261103)
    store = MemoryStore(tmp_path/'memory.sqlite3')
    phase = native.NativePhase('store',store,None,original.SITE,spec['task_store'],spec['handles'],
                               original.TARGET,spec['keys'],output=tmp_path,deadline=10)
    assert 'deadline' in phase.call('remember',{})['text']
    assert store.retrieve(original.SITE,original.TARGET)['facts']==[]


def test_model_output_arriving_after_deadline_cannot_dispatch_a_tool(tmp_path,monkeypatch):
    current = [10]
    monkeypatch.setattr(native.time,'monotonic',lambda:current[0])
    def transport(path,payload):
        current[0] = 101
        return {'message':{'content':'','tool_calls':[{'function':{'name':'recall',
                'arguments':{'contact_handle':original.TARGET,'query':'delivery','history':True}}}]}}
    model = native.NativeModel(tmp_path,request_transport=transport)
    spec = original.fixture(20261103)
    store = MemoryStore(tmp_path/'memory.sqlite3')
    phase = native.NativePhase('retrieve',store,model,original.SITE,spec['task_retrieve'],spec['handles'],
                               original.TARGET,spec['keys'],output=tmp_path)
    result = native.run_phase(phase,seconds=90)
    assert result['stop_reason']=='budget_limit' and not result['native_model_final']
    assert result['decisions']==1 and result['http_calls']==1 and result['tool_calls']==0
    assert phase.successful_history_recalls==[]


def test_existing_output_is_preserved_and_invalid_budgets_rejected(tmp_path):
    output = tmp_path/'existing'
    output.mkdir()
    (output/'marker').write_text('original',encoding='utf-8')
    with pytest.raises(FileExistsError):
        native.run_probe(output,request_transport=ScriptTransport(original.fixture(20261103)))
    assert (output/'marker').read_text(encoding='utf-8')=='original'
    with pytest.raises(ValueError):
        native.run_probe(tmp_path/'unused',max_steps=0)


@pytest.mark.parametrize('seconds',[float('nan'),float('inf'),float('-inf'),0,-1])
def test_nonfinite_or_nonpositive_time_budget_cannot_disable_deadline(tmp_path,seconds):
    with pytest.raises(ValueError):
        native.run_probe(tmp_path/'unused',seconds=seconds)
    assert not (tmp_path/'unused').exists()


def test_caller_field_kinds_are_declared_before_first_inference_in_both_fresh_tasks(tmp_path):
    spec = original.fixture(20261103)
    requested = {'Delivery address':'field_fragment','Delivery preference':'sentence_text'}
    script = ScriptTransport(spec)
    output = tmp_path/'typed'
    def transport(path,payload):
        if path=='/api/chat':
            manifest = load(output/'manifest.json')
            assert manifest['request_mode']=='typed_fields'
            assert manifest['requested_value_kinds']==requested
            user = next(m['content'] for m in payload['messages'] if m['role']=='user')
            context = json.loads(user.split('Starting task data:\n',1)[1])
            assert context['requested_value_kinds']==requested
        return script(path,payload)
    report = native.run_probe(output,request_transport=transport,requested_value_kinds=requested)
    assert report['passed'] and report['request_mode']=='typed_fields'
    first_retrieval = phase_requests(script,'retrieve')[0]
    user = first_retrieval['messages'][1]['content']
    context = json.loads(user.split('Starting task data:\n',1)[1])
    assert context['requested_value_kinds']==requested
    assert context['recent_actions']==[] and 'incoming_sources' not in context
    assert 'source_id' not in user and 'candidate_id' not in user and spec['task_store'] not in user
    assert all(value not in user for source in spec['sources'] for value in source['values'].values())
    requested['Delivery address']='sentence_text'
    assert report['requested_value_kinds']['Delivery address']=='field_fragment'


@pytest.mark.parametrize('invalid',[
    [],'field_fragment',{'Unknown field':'field_fragment'},
    {'Delivery address':'street_address'},{'Delivery preference':None},{'Delivery preference':False},
])
def test_invalid_field_kind_requirements_fail_before_output_or_model_access(tmp_path,invalid):
    def no_transport(*args):
        pytest.fail('Invalid caller requirements must fail before any service call')
    with pytest.raises(ValueError):
        native.run_probe(tmp_path/'unused',request_transport=no_transport,requested_value_kinds=invalid)
    assert not (tmp_path/'unused').exists()


def test_value_kind_validation_is_generic_for_arbitrary_requested_field_names():
    mapping = {'Postal label':'field_fragment','Dispatch instructions':'sentence_text'}
    assert native.validate_requested_value_kinds(mapping,list(mapping))==mapping
    assert native.validate_requested_value_kinds(None,list(mapping)) is None
    assert native.validate_requested_value_kinds({},list(mapping))=={}


def test_static_kind_requirement_rejects_mismatch_without_choosing_final_value(tmp_path):
    store = MemoryStore(tmp_path/'memory.sqlite3')
    source = store.observe_message(original.SITE,'typed-task',original.TARGET,'m1','Instructions: Please ring once.')
    phase = native.NativePhase('store',store,None,original.SITE,'typed-task',[original.TARGET],
        original.TARGET,['Instructions'],output=tmp_path,requested_value_kinds={'Instructions':'sentence_text'})
    before = deepcopy(phase.tools)
    proposed = phase.call('remember',{'contact_handle':original.TARGET,'key':'Instructions',
        'value':'Please ring once.','source_id':source['id'],'source_quote':source['text']})
    candidate = json.loads(proposed['text'])['candidate']
    args = {'contact_handle':original.TARGET,'candidate_id':candidate['candidate_id'],
            'value':'Please ring once','value_kind':'field_fragment',
            'punctuation_role':'outside_value','reason':'A model-chosen boundary.'}
    result = phase.call('commit_memory',args)
    assert 'caller requested value_kind=sentence_text' in result['text']
    assert store.retrieve(original.SITE,original.TARGET)['facts']==[]
    assert store.get_candidate(original.SITE,'typed-task',original.TARGET,candidate['candidate_id'])['status']=='pending'
    # Type conformity is not semantic correctness. The store must not append
    # punctuation or silently substitute the correctly punctuated sentence.
    result = phase.call('commit_memory',{**args,'value_kind':'sentence_text'})
    assert json.loads(result['text'])['remembered']['value']=='Please ring once'
    assert store.retrieve(original.SITE,original.TARGET)['facts'][0]['value']=='Please ring once'
    assert phase.tools==before


def test_default_none_preserves_previous_untyped_initial_prompt(tmp_path):
    spec = original.fixture(20261103)
    store = MemoryStore(tmp_path/'memory.sqlite3')
    visible,_ = original.prepare_store(store,spec)
    phase = native.NativePhase('store',store,None,original.SITE,spec['task_store'],spec['handles'],
        original.TARGET,spec['keys'],visible,output=tmp_path)
    initial = original.Phase.request_messages(phase)
    assert phase.prompt()==initial[1]['content']+'\n\nStarting task data:\n'+initial[2]['content']
    assert 'requested_value_kinds' not in phase.prompt()


@pytest.mark.parametrize('from_file',[False,True])
def test_cli_accepts_explicit_json_or_file_as_caller_requirements(tmp_path,monkeypatch,from_file):
    kinds = {'Delivery address':'field_fragment','Delivery preference':'sentence_text'}
    arguments = ['browser_memory_native','--output',str(tmp_path/'output')]
    if from_file:
        path = tmp_path/'kinds.json'
        path.write_text(json.dumps(kinds),encoding='utf-8-sig')
        arguments += ['--field-kinds-file',str(path)]
    else:
        arguments += ['--field-kinds',json.dumps(kinds)]
    called = []
    def run(*args,**kwargs):
        called.append((args,kwargs))
        return {'passed':True,'phases':[]}
    monkeypatch.setattr(sys,'argv',arguments)
    monkeypatch.setattr(native,'run_probe',run)
    assert native.main()==0
    assert called[0][1]['requested_value_kinds']==kinds


def test_cli_rejects_unknown_field_kind_before_running(tmp_path,monkeypatch):
    monkeypatch.setattr(sys,'argv',['browser_memory_native','--output',str(tmp_path/'unused'),
                                  '--field-kinds','{"Delivery preference":"normalized"}'])
    monkeypatch.setattr(native,'run_probe',lambda *a,**k:pytest.fail('Invalid kinds must not run'))
    with pytest.raises(SystemExit) as exc:
        native.main()
    assert exc.value.code==2


def test_explicit_non_thinking_profile_reaches_manifest_and_native_requests(tmp_path):
    script = ScriptTransport(original.fixture(20261103))
    kinds = {'Delivery address':'field_fragment','Delivery preference':'sentence_text'}
    report = native.run_probe(tmp_path/'run',request_transport=script,
                              requested_value_kinds=kinds,thinking=False)
    assert report['passed'] and report['requested_value_kinds']==kinds
    manifest = load(tmp_path/'run/manifest.json')
    assert manifest['thinking_override'] is False and manifest['think'] is False
    assert manifest['options']['temperature']==0.7 and manifest['options']['top_p']==0.8
    assert manifest['options']['num_ctx']==32768 and manifest['options']['num_predict']==8192
    assert all(request['think'] is False and request['options']==manifest['options'] for request in script.requests)


def test_invalid_thinking_override_fails_before_service_or_output(tmp_path):
    def no_transport(*args):
        pytest.fail('Invalid thinking override must fail before service calls')
    for invalid in ('false',0,1,[],{}):
        with pytest.raises(ValueError,match='thinking'):
            native.run_probe(tmp_path/'unused',request_transport=no_transport,thinking=invalid)
    assert not (tmp_path/'unused').exists()


def test_cli_no_thinking_is_explicit_opt_in(tmp_path,monkeypatch):
    called = []
    def run(*args,**kwargs):
        called.append(kwargs)
        return {'passed':True,'phases':[]}
    monkeypatch.setattr(native,'run_probe',run)
    base = ['browser_memory_native','--output',str(tmp_path/'output')]
    monkeypatch.setattr(sys,'argv',base)
    assert native.main()==0 and called[-1]['thinking'] is None
    monkeypatch.setattr(sys,'argv',base+['--no-thinking'])
    assert native.main()==0 and called[-1]['thinking'] is False


def test_selected_local_model_is_fixed_before_preflight_and_all_native_requests(tmp_path):
    selected = 'huihui_ai/qwen3-abliterated:8b'
    script = ScriptTransport(original.fixture(20261103))
    output = tmp_path/'run'
    seen = []
    def transport(path,payload):
        seen.append(path)
        assert payload['model']==selected
        if path=='/api/chat':
            assert load(output/'manifest.json')['model']==selected
        return script(path,payload)
    result = native.run_probe(output,request_transport=transport,model_name=selected)
    assert result['passed'] and result['model']==selected
    assert seen[:2]==['/api/show','/api/show']
    assert len(seen)==10 and all(request['model']==selected for request in script.requests)


def test_invalid_model_names_fail_before_output_or_service(tmp_path):
    def no_transport(*args):
        pytest.fail('Invalid names must fail before service calls')
    for invalid in ('','  ',None,12,False,[]):
        with pytest.raises(ValueError,match='model_name'):
            native.run_probe(tmp_path/'unused',request_transport=no_transport,model_name=invalid)
        with pytest.raises(ValueError,match='model_name'):
            native.NativeModel(tmp_path,request_transport=no_transport,model_name=invalid)
    assert not (tmp_path/'unused').exists()


def test_alternative_model_still_uses_original_local_gguf_tool_preflight(tmp_path):
    invalid_infos = [
        {'details':{'format':'safetensors'},'capabilities':['tools']},
        {'details':{'format':'gguf'},'capabilities':['completion']},
        {'details':{'format':'gguf'},'capabilities':['tools'],'remote_host':'https://remote.invalid'},
    ]
    for index,info in enumerate(invalid_infos):
        seen = []
        def transport(path,payload):
            seen.append(path)
            assert path=='/api/show' and payload['model']=='another-local:8b'
            return info
        with pytest.raises(RuntimeError):
            native.run_probe(tmp_path/f'run-{index}',request_transport=transport,model_name='another-local:8b')
        assert seen==['/api/show']


def test_cli_model_selection_preserves_default_and_forwards_explicit_name(tmp_path,monkeypatch):
    called = []
    def run(*args,**kwargs):
        called.append(kwargs)
        return {'passed':True,'phases':[]}
    monkeypatch.setattr(native,'run_probe',run)
    base = ['browser_memory_native','--output',str(tmp_path/'unused')]
    monkeypatch.setattr(sys,'argv',base)
    assert native.main()==0 and called[-1]['model_name']==original.MODEL
    monkeypatch.setattr(sys,'argv',base+['--model','another-local:8b'])
    assert native.main()==0 and called[-1]['model_name']=='another-local:8b'


def test_declared_json_uses_actual_encoding_from_first_request_and_can_pass(tmp_path):
    output = tmp_path/'json-profile'
    script = JsonScriptTransport(original.fixture(20261103))
    def transport(path,payload):
        if path=='/api/chat':
            manifest = load(output/'manifest.json')
            assert manifest['transport_profile']=='json'
            assert manifest['mode']=='json_ledger_memory_with_reopened_store'
        return script(path,payload)
    report = native.run_probe(output,request_transport=transport,transport='json')
    assert report['passed'] and report['grade']['passed']
    assert report['transport_profile']=='json' and report['mode']=='json_ledger_memory_with_reopened_store'
    assert len(script.requests)==8
    for phase in report['phases']:
        assert phase['native_model_final'] is True
        assert phase['declared_transport']==phase['effective_transport']=='json'
        assert phase['unexpected_transport_switch'] is False and phase['json_fallback'] is False
    assert any(check['name']=='declared_json_transport_unchanged' and check['passed'] for check in report['native_checks'])
    for name in ('store','retrieve'):
        requests = phase_requests(script,name)
        assert all(request['format']==requests[0]['format'] for request in requests)
        assert all(len([message for message in request['messages'] if message['role']=='user'])==1 for request in requests)
    first_retrieval = phase_requests(script,'retrieve')[0]
    initial_user = first_retrieval['messages'][1]['content']
    assert all(value not in initial_user for source in script.specification['sources'] for value in source['values'].values())


def test_declared_json_flag_is_set_before_preflight(tmp_path):
    model = None
    def transport(path,payload):
        assert path=='/api/show'
        assert model.declared_transport=='json' and model.json_tools is True
        return {'details':{'format':'gguf'},'capabilities':['tools','thinking']}
    model = native.NativeModel(tmp_path,request_transport=transport,transport='json')
    model.preflight()
    assert model.json_tools is True


def test_declared_json_correct_answer_without_real_model_final_still_fails(tmp_path):
    script = JsonScriptTransport(original.fixture(20261103),no_retrieve_final=True)
    report = native.run_probe(tmp_path/'run',request_transport=script,transport='json',max_steps=6)
    assert report['grade']['passed'] and not report['passed']
    assert report['phases'][1]['native_model_final'] is False
    assert report['phases'][1]['stop_reason']=='resource_limit'
    assert report['phases'][1]['unexpected_transport_switch'] is False


def test_invalid_transport_cannot_reach_preflight_or_create_output(tmp_path):
    def no_transport(*args):
        pytest.fail('Invalid transport must not reach the service')
    for invalid in (None,'automatic','JSON',False,[],{}):
        with pytest.raises(ValueError,match='transport'):
            native.run_probe(tmp_path/'unused',request_transport=no_transport,transport=invalid)
        with pytest.raises(ValueError,match='transport'):
            native.NativeModel(tmp_path,request_transport=no_transport,transport=invalid)
    assert not (tmp_path/'unused').exists()


def test_cli_explicit_json_transport_preserves_native_default(tmp_path,monkeypatch):
    called = []
    def run(*args,**kwargs):
        called.append(kwargs)
        return {'passed':True,'phases':[]}
    monkeypatch.setattr(native,'run_probe',run)
    base = ['browser_memory_native','--output',str(tmp_path/'unused')]
    monkeypatch.setattr(sys,'argv',base)
    assert native.main()==0 and called[-1]['transport']=='native'
    monkeypatch.setattr(sys,'argv',base+['--json-tools'])
    assert native.main()==0 and called[-1]['transport']=='json'
