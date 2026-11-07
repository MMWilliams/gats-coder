"""Fake local HTTP only: operator evidence must not become actor feedback."""
from contextlib import contextmanager
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import re
import threading
import time
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import quote

import pytest

from ledger import browser as runtime
from ledger.browser import BrowserAgent, LocalOllama, function_tool
from ledger.browser_credentials import SessionCredentials
from experiments import browser_directory_greetings_probe as directory_probe
from experiments import browser_chat_probe as chat_probe
from experiments import browser_login_probe as login_probe
from experiments.browser_login_probe import Journal


@contextmanager
def local_http(responses):
    calls=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            calls.append({'path':self.path,'payload':payload})
            status,body=responses[min(len(calls)-1,len(responses)-1)]
            raw=body.encode('utf-8') if isinstance(body,str) else body
            self.send_response(status)
            self.send_header('Content-Type','application/json; charset=utf-8')
            self.send_header('Content-Length',str(len(raw)))
            self.end_headers()
            try: self.wfile.write(raw)
            except (BrokenPipeError,ConnectionResetError): pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try: yield f'http://127.0.0.1:{server.server_port}',calls
    finally: server.shutdown();server.server_close();thread.join(timeout=3)


def audit(tmp_path):
    private=SessionCredentials()
    username='private-user@example.test';password='  Päss-PRIVATE-&+"  '
    private.add('private','https://example.test',username,password)
    return Journal(tmp_path,private.redactor(),(username,password)),username,password


@pytest.mark.parametrize('status',[400,500])
def test_real_http_body_is_bounded_redacted_operator_only(tmp_path,status,capsys):
    journal,username,password=audit(tmp_path)
    body=('operator Διάγνωση ✓ '+username+' '+password+' '+quote(password,safe='')+' '+html.escape(password)
          +' '+json.dumps(password,ensure_ascii=True)[1:-1]+' '+('z'*10000))
    with local_http([(status,body)]) as (origin,calls):
        model=directory_probe.LoggedModel(journal,time.monotonic()+10,base_url=origin,thinking=True)
        with pytest.raises(RuntimeError) as caught: model.request('/api/chat',{'messages':[{'role':'user','content':'public request'}]})
    assert type(caught.value) is RuntimeError
    assert str(caught.value)==f'Local Ollama returned HTTP {status} for /api/chat'
    assert isinstance(caught.value.__cause__,HTTPError) and caught.value.__cause__.code==status
    event=json.loads((tmp_path/'model-calls.jsonl').read_text(encoding='utf-8'))
    diagnostic=event['http_error_diagnostic']
    assert diagnostic['scope']=='operator_only' and diagnostic['status']==status
    assert diagnostic['truncated'] and diagnostic['body_limit_bytes']==4096
    assert diagnostic['captured_bytes']==4097
    assert len(diagnostic['body_utf8'].encode('utf-8'))<=4096
    assert 'operator Διάγνωση ✓' in diagnostic['body_utf8']
    assert len(calls)==1 and 'http_error_diagnostic' not in json.dumps(calls)
    assert not journal.contains_secret(model.events) and not journal.contains_secret(event)
    assert 'operator Διάγνωση' not in str(caught.value) and capsys.readouterr().out==''


@pytest.mark.parametrize('mode',['raw','json_escaped','url_escaped','url_lower_hex','html_escaped','multibyte'])
def test_capture_boundary_does_not_emit_a_partial_known_credential(tmp_path,mode):
    secret=('秘密-BOUNDARY-PRIVATE' if mode=='multibyte' else
            '&"PRIVATE-BOUNDARY-SECRET' if mode=='html_escaped' else
            'Näme-PRIVATE-BOUNDARY-&+"' if mode in ('url_escaped','url_lower_hex','json_escaped') else
            'PRIVATE-BOUNDARY-SECRET')
    private=SessionCredentials();private.add('edge','https://example.test','boundary-user',secret)
    journal=Journal(tmp_path,private.redactor(),('boundary-user',secret))
    rendered=(json.dumps(secret,ensure_ascii=True)[1:-1] if mode=='json_escaped' else
              quote(secret,safe='') if mode in ('url_escaped','url_lower_hex') else
              html.escape(secret,quote=True) if mode=='html_escaped' else secret)
    if mode=='url_lower_hex': rendered=re.sub(r'%[0-9A-Fa-f]{2}',lambda m:m.group().lower(),rendered)
    # 4091 leaves a five-byte tail, cutting through both an encoded secret and
    # the second Chinese character for the multibyte case.
    prefix='safe '+('x'*(4091-5))
    body=prefix.encode('utf-8')+rendered.encode('utf-8')+b' tail'
    with local_http([(400,body)]) as (origin,_):
        model=directory_probe.LoggedModel(journal,time.monotonic()+10,base_url=origin,thinking=True)
        with pytest.raises(RuntimeError): model.request('/api/chat',{})
    diagnostic=model.events[0]['http_error_diagnostic']
    assert diagnostic['truncated'] and 'PRIVATE' not in diagnostic['body_utf8']
    assert diagnostic['body_utf8']==prefix
    assert 'PRIVATE' not in (tmp_path/'model-calls.jsonl').read_text(encoding='utf-8')


def test_native500_then_json400_details_never_enter_actor_history(tmp_path,capsys):
    journal,_,password=audit(tmp_path)
    native='native operator cause: invalid tool call arguments '+password
    structured='json operator cause: context fixture '+password
    tools=[function_tool('observe','Read public state',{},[])]
    with local_http([(500,native),(400,structured)]) as (origin,calls):
        model=directory_probe.LoggedModel(journal,time.monotonic()+10,base_url=origin,thinking=True)
        backend=SimpleNamespace(tools=tools,call=lambda *args:pytest.fail('HTTP failure must not dispatch'))
        agent=BrowserAgent(model,backend)
        with pytest.raises(RuntimeError,match='HTTP 400') as caught: agent.ask('Public task only')
    assert len(calls)==2 and 'tools' in calls[0]['payload'] and 'format' in calls[1]['payload']
    assert [event['http_error_diagnostic']['status'] for event in model.events]==[500,400]
    assert 'native operator cause' in model.events[0]['http_error_diagnostic']['body_utf8']
    assert 'json operator cause' in model.events[1]['http_error_diagnostic']['body_utf8']
    assert not journal.contains_secret(model.events)
    for normal in (agent.messages,calls,str(caught.value),capsys.readouterr().out):
        text=json.dumps(normal)
        assert 'native operator cause' not in text and 'json operator cause' not in text and password not in text


def test_capture_and_operator_extraction_preserve_chained_reader_exact_bytes():
    body=('prefix ✓ '+('x'*7000)+' invalid tool call arguments '+('y'*9000)).encode('utf-8')
    with local_http([(500,body)]) as (origin,_):
        client=LocalOllama(base_url=origin)
        with pytest.raises(RuntimeError) as caught: client.request('/api/chat',{})
        first=runtime.operator_http_diagnostic(caught.value,redact=lambda text:text,protected_values=())
        second=runtime.operator_http_diagnostic(caught.value,redact=lambda text:text,protected_values=())
        cause=caught.value.__cause__
        actual=cause.read(0)+cause.read(3)+cause.read(9997)+cause.read()
    assert first==second and actual==body
    assert first['truncated'] and len(first['body_utf8'].encode('utf-8'))<=4096


def test_native_fallback_marker_beyond_capture_prefix_still_works():
    body='x'*7000+' invalid tool call arguments'
    success=json.dumps({'message':{'content':json.dumps({'answer':'Observed completion'})}})
    with local_http([(500,body),(200,success)]) as (origin,calls):
        client=LocalOllama(base_url=origin)
        assert client.chat([{'role':'user','content':'public'}],[function_tool('observe','public',{},[])])['content']=='Observed completion'
    assert len(calls)==2 and client.json_tools


def test_operator_extraction_without_mask_policy_fails_closed():
    with local_http([(400,'PRIVATE-BODY-MUST-STAY-HIDDEN')]) as (origin,_):
        with pytest.raises(RuntimeError) as caught: LocalOllama(base_url=origin).request('/api/chat',{})
        diagnostic=runtime.operator_http_diagnostic(caught.value)
    assert diagnostic['status']==400 and 'body_utf8' not in diagnostic
    assert 'PRIVATE-BODY' not in json.dumps(diagnostic)


def test_redaction_failure_keeps_original_exception_and_no_body():
    def fail(_): raise ValueError('PRIVATE-REDACTOR-ERROR')
    with local_http([(400,'PRIVATE-ORIGINAL-BODY')]) as (origin,_):
        with pytest.raises(RuntimeError) as caught: LocalOllama(base_url=origin).request('/api/chat',{})
        diagnostic=runtime.operator_http_diagnostic(caught.value,redact=fail,protected_values=())
        assert caught.value.__cause__.read()==b'PRIVATE-ORIGINAL-BODY'
    assert diagnostic['status']==400 and 'body_utf8' not in diagnostic
    assert 'PRIVATE' not in json.dumps(diagnostic)


def test_uncaptured_legacy_http_error_stream_is_not_consumed():
    stream=io.BytesIO(b'invalid tool call arguments')
    cause=HTTPError('http://127.0.0.1:11434/api/chat',500,'error',{},stream)
    try: raise RuntimeError('Legacy public error') from cause
    except RuntimeError as error:
        diagnostic=runtime.operator_http_diagnostic(error,redact=lambda text:text,protected_values=())
    assert diagnostic['status']==500 and 'body_utf8' not in diagnostic and stream.tell()==0
    assert cause.read()==b'invalid tool call arguments'


@pytest.mark.parametrize('kind',['directory','chat','login'])
def test_generic_logged_wrappers_record_only_clean_operator_detail(tmp_path,kind):
    journal,_,password=audit(tmp_path)
    with local_http([(400,'operator marker '+password)]) as (origin,calls):
        if kind=='login':
            model=login_probe.LoggedModel(journal,time.monotonic()+10)
            model.base_url=origin
        else:
            cls=directory_probe.LoggedModel if kind=='directory' else chat_probe.LoggedModel
            model=cls(journal,time.monotonic()+10,base_url=origin,thinking=True)
        with pytest.raises(RuntimeError,match='HTTP 400'): model.request('/api/chat',{})
    event=json.loads((tmp_path/'model-calls.jsonl').read_text(encoding='utf-8'))
    assert 'operator marker' in event['http_error_diagnostic']['body_utf8']
    assert not journal.contains_secret(event) and len(calls)==1
    assert not journal.contains_secret(getattr(model,'events',[]))


def test_capture_read_failure_preserves_legacy_error_without_private_exception_text():
    reads=[]
    class Broken(io.BytesIO):
        def read(self,size=-1):
            reads.append(size)
            raise OSError('PRIVATE-READ-ERROR')
    stream=Broken(b'private')
    cause=HTTPError('http://127.0.0.1:11434/api/chat',400,'error',{},stream)
    def fail(*args,**kwargs): raise cause
    client=LocalOllama();client.opener=SimpleNamespace(open=fail)
    with pytest.raises(RuntimeError) as caught: client.request('/api/chat',{})
    diagnostic=runtime.operator_http_diagnostic(caught.value,redact=lambda text:text,protected_values=())
    assert type(caught.value) is RuntimeError and caught.value.__cause__ is cause
    assert str(caught.value)=='Local Ollama returned HTTP 400 for /api/chat'
    assert diagnostic['body_omitted']=='capture_failed' and diagnostic['read_error']=='OSError'
    assert reads==[4097] and 'PRIVATE' not in json.dumps(diagnostic)
    cause.close()


def test_incomplete_redaction_or_nonhttp_exception_has_no_body():
    with local_http([(400,'public PRIVATE-VALUE tail')]) as (origin,_):
        with pytest.raises(RuntimeError) as caught: LocalOllama(base_url=origin).request('/api/chat',{})
        diagnostic=runtime.operator_http_diagnostic(caught.value,redact=lambda text:text,
                                                   protected_values=('PRIVATE-VALUE',))
    assert diagnostic['body_omitted']=='redaction_failed' and 'body_utf8' not in diagnostic
    assert 'PRIVATE' not in json.dumps(diagnostic)
    assert runtime.operator_http_diagnostic(ValueError('not HTTP'),redact=lambda text:text) is None
