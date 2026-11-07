"""CPU-only orchestration checks; no external model, browser or download."""
from copy import deepcopy
import json
import tempfile
from pathlib import Path

import pytest

from experiments import browser_image_probe as probe
from ledger.browser import LocalOllama, function_tool


TOOLS = [function_tool('browser_click', 'Existing primitive.', {'target':{'type':'string'}}, ['target']),
         function_tool('browser_network_requests', 'Existing observer.',
                       {'static':{'type':'boolean'}, 'all':{'type':'boolean'}}, [])]


def load(path): return json.loads(path.read_text(encoding='utf-8'))


@pytest.fixture
def fake_runtime(monkeypatch):
    instances, requests, calls, response_counts = [], [], [], {}
    class FakeBrowser:
        def __init__(self, output, headless):
            self.output=output; self.tools=deepcopy(TOOLS); self.server=None
            self.temp=tempfile.TemporaryDirectory(); self.scratch=Path(self.temp.name)
            self.closed=False; instances.append(self)
        def call(self, name, args):
            calls.append((len(instances),name,deepcopy(args)))
            if name=='browser_click':
                (self.output/'actor-chosen.png').write_bytes(b'\x89PNG\r\n\x1a\nfixture-not-real-image')
                (self.scratch/'temporary.jpg').write_bytes(b'\xff\xd8\xfftemporary-only')
                return {'text':'Actor action result.'}
            assert name=='browser_network_requests'
            return {'text':'OBSERVER ONLY: not actor feedback'}
        def close(self): self.closed=True; self.temp.cleanup()
    def request(self,path,payload=None):
        requests.append((self,path,deepcopy(payload)))
        if path=='/api/show': return {'details':{'format':'gguf'},'capabilities':['tools','thinking']}
        count=response_counts.get(self,0);response_counts[self]=count+1
        if 'Start at https://' in payload['messages'][1]['content'] and count==0:
            return {'message':{'role':'assistant','content':'','tool_calls':[
                {'function':{'name':'browser_click','arguments':{'target':'observed-target'}}}]}}
        return {'message':{'role':'assistant','content':'Model final or honest limitation.'}}
    monkeypatch.setattr(probe,'Browser',FakeBrowser)
    monkeypatch.setattr(LocalOllama,'request',request)
    return instances,requests,calls


def test_actual_agent_gets_one_prompt_unchanged_tools_and_no_observer_feedback(tmp_path,fake_runtime):
    instances,requests,calls=fake_runtime; output=tmp_path/'new'
    result=probe.run_phase('acquire',output)
    chat=[payload for _,path,payload in requests if path=='/api/chat']
    assert len(chat)==2 and all(p['tools']==TOOLS for p in chat)
    assert len([m for m in chat[1]['messages'] if m['role']=='user'])==1
    assert all('OBSERVER ONLY' not in json.dumps(p) for p in chat)
    assert calls==[(1,'browser_click',{'target':'observed-target'}),
                  (1,'browser_network_requests',{'static':True,'all':True})]
    assert result['stop_reason']=='model_final' and result['task_pass'] is None
    assert result['source_unchanged'] and result['bytes_copied_by_collector']==0
    assert instances[0].closed and not instances[0].scratch.exists()
    assert load(output/'acquire/tools.json')==TOOLS
    assert len(load(output/'acquire/transcript.json'))==5


def test_retrieval_constructs_fresh_instances_without_acquisition_history(tmp_path,fake_runtime):
    instances,requests,calls=fake_runtime;output=tmp_path/'new'
    probe.run_phase('acquire',output)
    before=(output/'library/actor-chosen.png').read_bytes()
    probe.run_phase('retrieve',output)
    assert len(instances)==2 and instances[0] is not instances[1]
    assert len({id(client) for client,_,_ in requests})==2
    retrieve=[payload for _,path,payload in requests if path=='/api/chat'][-1]
    assert [m['role'] for m in retrieve['messages']]==['system','user']
    prompt=retrieve['messages'][1]['content']
    assert all(x not in prompt for x in ('actor-chosen.png','commons.wikimedia.org','Earth','Mars','Saturn'))
    assert all(x in prompt for x in ('blue home planet','red planet','ringed planet'))
    assert (output/'library/actor-chosen.png').read_bytes()==before
    assert load(output/'retrieve/manifest.json')['additional_actor_tools']==[]


def test_inventory_does_not_promote_scratch_or_mutate_files(tmp_path,fake_runtime):
    output=tmp_path/'new';probe.run_phase('acquire',output)
    before=load(output/'acquire/library-before-close.json');after=load(output/'acquire/library-after-close.json')
    assert before==after and [x['path'] for x in after]==['actor-chosen.png']
    scratch=load(output/'acquire/scratch-inventory.json')
    assert [x['path'] for x in scratch]==['temporary.jpg']
    assert set(after[0])=={'path','size','sha256','magic_hex'}
    assert after[0]['magic_hex'].startswith('89504e470d0a1a0a')
    assert not (output/'library/temporary.jpg').exists()


@pytest.mark.parametrize('phase',['acquire','retrieve'])
def test_existing_phase_artifacts_not_overwritten(tmp_path,fake_runtime,phase):
    output=tmp_path/'new';probe.run_phase('acquire',output)
    if phase=='retrieve':probe.run_phase('retrieve',output)
    before=(output/phase/'result.json').read_bytes()
    with pytest.raises(FileExistsError):probe.run_phase(phase,output)
    assert (output/phase/'result.json').read_bytes()==before


def test_retrieval_requires_completed_acquisition(tmp_path,fake_runtime):
    with pytest.raises(ValueError,match='Completed acquisition'):
        probe.run_phase('retrieve',tmp_path/'absent')
    assert fake_runtime[0]==[] and fake_runtime[1]==[]


def test_http_logging_records_exact_payload_response_without_mutation(tmp_path,monkeypatch):
    payload={'messages':[{'role':'user','content':'Exact Unicode: Caf\u00e9'}]}
    before=deepcopy(payload);response={'message':{'content':'ok','thinking':'Own state'}}
    monkeypatch.setattr(LocalOllama,'request',lambda *a:deepcopy(response))
    model=probe.LoggedModel(tmp_path/'calls.jsonl',probe.time.monotonic()+30)
    assert model.request('/api/chat',payload)==response and payload==before
    event=json.loads((tmp_path/'calls.jsonl').read_text(encoding='utf-8'))
    assert event['payload']==payload and event['response']==response


def test_deadline_stops_before_provider_or_browser_dispatch(tmp_path,monkeypatch):
    monkeypatch.setattr(LocalOllama,'request',lambda *a:pytest.fail('Provider must not run'))
    model=probe.LoggedModel(tmp_path/'calls.jsonl',probe.time.monotonic()-1)
    with pytest.raises(TimeoutError):model.request('/api/chat',{})
    browser=type('B',(),{'tools':TOOLS,'call':lambda *a:pytest.fail('Browser must not run')})()
    proxy=probe.LoggedBrowser(browser,tmp_path/'tools.jsonl',probe.time.monotonic()-1)
    assert proxy.tools is browser.tools
    with pytest.raises(TimeoutError):proxy.call('browser_click',{'target':'x'})
    assert not (tmp_path/'calls.jsonl').exists() and not (tmp_path/'tools.jsonl').exists()


IMAGE_TOOLS = [function_tool('image_save','Production save.',{},[]),
               function_tool('image_search','Production local search.',{'query':{'type':'string'}},[]),
               function_tool('image_open','Production local reopen.',{'asset_id':{'type':'integer','minimum':1}},['asset_id'])]


@pytest.fixture
def image_runtime(fake_runtime,monkeypatch):
    base=probe.Browser
    class ImageBrowser(base):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.tools.extend(deepcopy(IMAGE_TOOLS))
    monkeypatch.setattr(probe,'Browser',ImageBrowser)
    return fake_runtime


def test_image_library_acquisition_retains_full_production_tools_and_original_prompt(tmp_path,image_runtime):
    _,requests,_=image_runtime;output=tmp_path/'new'
    result=probe.run_phase('acquire',output,image_library=True)
    chat=[p for _,path,p in requests if path=='/api/chat']
    assert result['stop_reason']=='model_final'
    assert all(p['tools']==[*TOOLS,*IMAGE_TOOLS] for p in chat)
    assert chat[0]['messages'][1]['content']==probe.prompt_for('acquire',(output/'library').resolve())
    manifest=load(output/'acquire/manifest.json')
    assert manifest['image_library'] is True and manifest['capability_profile']=='browser_and_image_library'


def test_image_library_retrieval_is_fresh_and_only_exposes_local_search_open(tmp_path,image_runtime):
    instances,requests,calls=image_runtime;output=tmp_path/'new'
    probe.run_phase('acquire',output,image_library=True)
    probe.run_phase('retrieve',output,image_library=True)
    chat=[p for _,path,p in requests if path=='/api/chat'][-1]
    assert {t['function']['name'] for t in chat['tools']}=={'image_search','image_open'}
    assert chat['tools']==IMAGE_TOOLS[1:]
    assert [m['role'] for m in chat['messages']]==['system','user']
    assert chat['messages'][1]['content']==probe.prompt_for('retrieve',(output/'library').resolve())
    assert 'actor-chosen.png' not in json.dumps(chat) and 'observed-target' not in json.dumps(chat)
    assert len(instances)==2 and instances[0] is not instances[1]
    assert len({id(client) for client,_,_ in requests})==2
    manifest=load(output/'retrieve/manifest.json')
    assert manifest['capability_profile']=='local_image_search_and_open_only'
    assert load(output/'retrieve/tools.json')==IMAGE_TOOLS[1:]
    assert calls[-1][1]=='browser_network_requests'  # Post-stop observer, absent from actor tools.


@pytest.mark.parametrize('name',['browser_click','image_save','invented_tool'])
def test_offline_profile_rejects_undeclared_dispatch_before_backend(tmp_path,name):
    backend=type('B',(),{'tools':[*TOOLS,*IMAGE_TOOLS],
                        'call':lambda *a:pytest.fail('Forbidden dispatch reached backend')})()
    proxy=probe.LoggedBrowser(backend,tmp_path/'tools.jsonl',probe.time.monotonic()+30,
                              allowed_tools={'image_search','image_open'})
    with pytest.raises(ValueError,match='profile'):
        proxy.call(name,{})
    event=json.loads((tmp_path/'tools.jsonl').read_text(encoding='utf-8'))
    assert event['name']==name and 'error' in event


def test_local_profile_delegates_model_chosen_search_open_arguments_unchanged(tmp_path):
    seen=[]
    backend=type('B',(),{'tools':[*TOOLS,*IMAGE_TOOLS],
        'call':lambda self,name,args:(seen.append((name,deepcopy(args))) or {'text':'Observed asset metadata'})})()
    proxy=probe.LoggedBrowser(backend,tmp_path/'tools.jsonl',probe.time.monotonic()+30,
                              allowed_tools={'image_search','image_open'})
    assert proxy.call('image_search',{'query':'model selected query'})['text']=='Observed asset metadata'
    proxy.call('image_open',{'asset_id':7})
    assert seen==[('image_search',{'query':'model selected query'}),
                  ('image_open',{'asset_id':7})]


def test_image_metadata_logging_preserves_actor_bytes_and_source_objects(tmp_path,monkeypatch):
    import base64
    image=base64.b64encode(b'exact fixture image bytes').decode('ascii')
    result={'text':'Original metadata','images':[image]};before=deepcopy(result)
    backend=type('B',(),{'tools':IMAGE_TOOLS,'call':lambda *a:result})()
    proxy=probe.LoggedBrowser(backend,tmp_path/'tools.jsonl',probe.time.monotonic()+30,image_metadata=True)
    assert proxy.call('image_open',{'asset_id':7}) is result and result==before
    event=load(tmp_path/'tools.jsonl')
    assert image not in json.dumps(event) and event['result']['images'][0]['base64_characters']==len(image)
    payload={'messages':[{'role':'tool','content':'Local image','images':[image]}]};original=deepcopy(payload);sent=[]
    monkeypatch.setattr(LocalOllama,'request',lambda self,path,value:(sent.append(deepcopy(value)) or {'message':{'content':'done'}}))
    model=probe.LoggedModel(tmp_path/'model.jsonl',probe.time.monotonic()+30,image_metadata=True)
    model.request('/api/chat',payload)
    assert sent==[original] and payload==original and image not in (tmp_path/'model.jsonl').read_text()


def test_cli_declares_optional_image_library_flag(monkeypatch,tmp_path,capsys):
    calls=[]
    monkeypatch.setattr(probe,'run_phase',lambda phase,output,**kw:(calls.append((phase,output,kw)) or {
        'phase':phase,'stop_reason':'model_final','source_unchanged':True,'task_pass':None}))
    monkeypatch.setattr('sys.argv',['probe','--phase','retrieve','--output',str(tmp_path),'--image-library'])
    probe.main()
    assert calls==[('retrieve',tmp_path,{'image_library':True})]


def test_acquisition_starter_default_is_exact_and_custom_changes_only_url(tmp_path):
    old=('Start at https://commons.wikimedia.org/wiki/Main_Page. Find three distinct '
         'photographs: Earth, Mars and Saturn. Download the actual source image files, '
         'not screenshots. Choose a descriptive filename for each yourself and save '
         f'them in {tmp_path}. Save a local source index so you can identify and retrieve '
         'them later. Verify what was actually saved and report the result. Use only '
         'the available tools; if a required capability is unavailable, report it honestly.')
    assert probe.prompt_for('acquire',tmp_path)==old
    nasa='https://science.nasa.gov/solar-system/planets/'
    assert probe.prompt_for('acquire',tmp_path,start_url=nasa)==old.replace(
        'https://commons.wikimedia.org/wiki/Main_Page',nasa)


def test_starter_is_acquisition_only_and_declared_in_manifest(tmp_path,fake_runtime):
    nasa='https://science.nasa.gov/solar-system/planets/';output=tmp_path/'new'
    probe.run_phase('acquire',output,start_url=nasa)
    manifest=load(output/'acquire/manifest.json')
    assert manifest['start_url']==nasa and manifest['prompt']==probe.prompt_for('acquire',output/'library',start_url=nasa)
    with pytest.raises(ValueError,match='acquisition'):
        probe.run_phase('retrieve',output,start_url=nasa)
    assert not (output/'retrieve').exists()
    probe.run_phase('retrieve',output)
    retrieval=load(output/'retrieve/manifest.json')
    assert retrieval['start_url'] is None and nasa not in retrieval['prompt']
    assert retrieval['prompt']==probe.prompt_for('retrieve',output/'library')


def test_cli_passes_explicit_acquisition_starter(monkeypatch,tmp_path,capsys):
    calls=[];nasa='https://science.nasa.gov/solar-system/planets/'
    monkeypatch.setattr(probe,'run_phase',lambda phase,output,**kw:(calls.append((phase,output,kw)) or {
        'phase':phase,'stop_reason':'model_final','source_unchanged':True,'task_pass':None}))
    monkeypatch.setattr('sys.argv',['probe','--phase','acquire','--output',str(tmp_path),'--image-library','--start-url',nasa])
    probe.main()
    assert calls==[('acquire',tmp_path,{'image_library':True,'start_url':nasa})]


@pytest.mark.parametrize('status,body',[(400,b'Invalid request detail'),(429,b'x'*20000)],ids=['400-short','429-bounded'])
def test_non500_http_error_body_is_bounded_and_original_exception_survives(tmp_path,monkeypatch,status,body):
    from io import BytesIO
    from urllib.error import HTTPError
    stream=BytesIO(body);cause=HTTPError('http://127.0.0.1:11434/api/chat',status,'test',{},stream)
    original=RuntimeError('Local HTTP failure');calls=[]
    def request(*args):
        calls.append(True)
        raise original from cause
    monkeypatch.setattr(LocalOllama,'request',request)
    client=probe.LoggedModel(tmp_path/'calls.jsonl',probe.time.monotonic()+30)
    with pytest.raises(RuntimeError) as caught:client.request('/api/chat',{'messages':[]})
    assert caught.value is original and caught.value.__cause__ is cause and len(calls)==1
    event=load(tmp_path/'calls.jsonl')
    assert event['http_status']==status and event['http_error_body']==body[:16384].decode()
    assert stream.tell()==min(len(body),16384)


def test_http500_error_body_remains_available_for_existing_fallback(tmp_path,monkeypatch):
    from io import BytesIO
    from urllib.error import HTTPError
    body=b'invalid tool call arguments: native parser detail';stream=BytesIO(body)
    cause=HTTPError('http://127.0.0.1:11434/api/chat',500,'test',{},stream)
    original=RuntimeError('Local HTTP failure')
    def request(*args):raise original from cause
    monkeypatch.setattr(LocalOllama,'request',request)
    client=probe.LoggedModel(tmp_path/'calls.jsonl',probe.time.monotonic()+30)
    with pytest.raises(RuntimeError) as caught:client.request('/api/chat',{'messages':[]})
    assert caught.value is original and caught.value.__cause__ is cause
    assert stream.tell()==0 and cause.read()==body
    event=load(tmp_path/'calls.jsonl')
    assert event['http_status']==500 and 'http_error_body' not in event
