"""Real HTTP fixture checks and stubbed orchestration; no model/Chromium run."""
from copy import deepcopy
from http.cookiejar import CookieJar
from pathlib import Path
from types import SimpleNamespace
import html
import json
import re
import tempfile
from urllib.error import HTTPError
from urllib.parse import urlencode, quote, quote_plus
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler, Request

import pytest

from experiments import browser_login_probe as probe
from ledger.browser import BrowserAgent, LocalOllama, function_tool
from ledger.browser_credentials import SessionCredentials

USER='  private+user@example.test  '
PASSWORD='  exact "quote" \\ slash & p\u00e4ss  '


def client():
    cookies=CookieJar()
    return build_opener(ProxyHandler({}),HTTPCookieProcessor(cookies)),cookies


def post(opener,url,user,password):
    data=urlencode({'username':user,'password':password}).encode()
    return opener.open(Request(url,data=data,headers={'Content-Type':'application/x-www-form-urlencoded'}),timeout=5)


def test_private_fixture_exact_login_cookie_protected_read_and_new_session():
    with probe.serve_fixture(USER,PASSWORD) as site:
        opener,cookies=client()
        with opener.open(site.login_url) as response:page=response.read().decode()
        assert USER not in page and PASSWORD not in page and site.record_code not in page
        assert 'method="post"' in page and 'type="password"' in page
        with post(opener,site.login_url,USER,PASSWORD) as response:
            assert response.geturl()==site.origin+'/account'
            assert site.record_code in response.read().decode()
        assert len(cookies)==1 and 'HttpOnly' in next(iter(cookies))._rest
        new,_=client()
        with new.open(site.origin+'/account') as response:
            assert response.geturl()==site.login_url and site.record_code not in response.read().decode()
        state=site.state()
        assert state['successful_logins']==1 and state['failed_logins']==0
        assert state['protected_reads']==1 and state['unauthorized_reads']==1
        assert state['attempts']==[{'username_matches':True,'password_matches':True,'accepted':True}]
        assert all(secret not in json.dumps(state) for secret in (USER,PASSWORD))


@pytest.mark.parametrize('user,password',[(USER,'wrong'),(USER.strip(),PASSWORD),(USER,PASSWORD.strip())])
def test_wrong_or_trimmed_credentials_do_not_authenticate_or_echo_values(user,password):
    with probe.serve_fixture(USER,PASSWORD) as site:
        opener,cookies=client()
        with pytest.raises(HTTPError) as error:post(opener,site.login_url,user,password)
        assert error.value.code==401
        body=error.value.read().decode()
        assert 'Invalid credentials.' in body and site.record_code not in body
        assert USER not in body and PASSWORD not in body and len(cookies)==0
        state=site.state()
        assert not state['authenticated'] and state['failed_logins']==1 and state['sessions_created']==0


def test_independent_secret_scan_covers_literal_json_url_and_html_forms(tmp_path):
    journal=probe.Journal(tmp_path,lambda x:x,(PASSWORD,))
    variants=[variant for value in (PASSWORD,PASSWORD.strip()) for variant in
              (value,json.dumps(value)[1:-1],quote(value,safe=''),quote_plus(value,safe=''),html.escape(value,quote=True))]
    for value in variants:assert journal.contains_secret(value)
    assert not journal.contains_secret({'alias':'login','origin':'http://127.0.0.1:1234'})
    (tmp_path/'artifact.json').write_text(json.dumps({'value':PASSWORD}),encoding='utf-8')
    assert journal.scan(tmp_path)==['artifact.json']


@pytest.mark.parametrize('supplied',[' \t ',' \t\u200b\ufeff\u00ad '])
def test_whitespace_only_credentials_do_not_add_empty_secret_variants(tmp_path,supplied):
    assert '' not in probe.secret_variants((supplied,))
    journal=probe.Journal(tmp_path,lambda x:x,(supplied,))
    assert not journal.contains_secret('Public record')


@pytest.mark.parametrize('supplied',[
    '  private\t snapshot  "password" &\r\n caf\u00e9  ',
    '  private\u200b\t snap\u00adshot  "password" &\ufeff\r\n caf\u00e9  ',
])
def test_independent_scan_covers_accessibility_collapsed_whitespace(tmp_path,supplied):
    displayed='private snapshot "password" & caf\u00e9'
    journal=probe.Journal(tmp_path,lambda x:x,(supplied,))
    variants=(displayed,json.dumps(displayed)[1:-1],quote(displayed,safe=''),
              quote_plus(displayed,safe=''),html.escape(displayed,quote=True))
    for value in variants:
        assert journal.contains_secret(value)
        assert not journal.contains_secret(journal.clean(value))


@pytest.mark.parametrize('preserved',['\u0085','\u001c','\u001d','\u001e','\u001f'])
def test_snapshot_scan_preserves_non_ecmascript_controls_at_edges_and_inside(tmp_path,preserved):
    supplied=preserved+'  private'+preserved+'  "password" &  '+preserved
    displayed=preserved+' private'+preserved+' "password" & '+preserved
    journal=probe.Journal(tmp_path,lambda x:x,(supplied,))
    for value in (displayed,json.dumps(displayed)[1:-1],quote(displayed,safe=''),
                  quote_plus(displayed,safe=''),html.escape(displayed,quote=True)):
        assert journal.contains_secret(value)
        assert not journal.contains_secret(journal.clean(value))


def test_journal_uses_redactor_but_reports_exposure_independently(tmp_path):
    journal=probe.Journal(tmp_path,lambda text:text.replace('short','[REDACTED]'),('short',))
    original={'result':'echo short'};before=deepcopy(original)
    journal.write('result.json',original)
    assert original==before and journal.exposures==[{'sink':'result.json'}]
    assert 'short' not in (tmp_path/'result.json').read_text()
    assert journal.scan(tmp_path)==[]


def test_journal_still_redacts_after_production_credentials_are_cleared(tmp_path):
    logins=SessionCredentials();logins.add('login','http://127.0.0.1:1234',USER,PASSWORD)
    journal=probe.Journal(tmp_path,logins.redact,(USER,PASSWORD))
    logins.clear()
    original={'error':PASSWORD,'answer':quote(USER,safe='')};before=deepcopy(original)
    journal.write('after-close.json',original)
    assert original==before and journal.exposures==[{'sink':'after-close.json'}]
    assert not journal.contains_secret((tmp_path/'after-close.json').read_text(encoding='utf-8'))
    assert not journal.contains_secret(journal.clean(original))


@pytest.mark.parametrize('explicit_redactor',[True,False])
def test_browser_adapter_preserves_production_private_output_guard(tmp_path,explicit_redactor):
    logins=SessionCredentials();logins.add('login','http://127.0.0.1:1234',USER,PASSWORD)
    backend=SimpleNamespace(logins=logins,tools=[],call=lambda *args:pytest.fail('Private output dispatched'))
    if explicit_redactor:backend.redact=logins.redact
    journal=probe.Journal(tmp_path,logins.redact,(USER,PASSWORD))
    adapter=probe.LoggedBrowser(backend,journal,probe.time.monotonic()+30)
    assert adapter.logins is logins and adapter.redact(PASSWORD)!=PASSWORD
    model=SimpleNamespace(chat=lambda *args:{'content':PASSWORD})
    with pytest.raises(RuntimeError,match='private credential'):
        BrowserAgent(model,adapter).ask('Use the provided alias login.')


def test_setup_error_is_audited_before_pass_and_redacted_in_final_artifacts(tmp_path,monkeypatch):
    held=[]
    def new_credentials():
        instance=SessionCredentials();held.append(instance);return instance
    def browser_failure(*args,logins,**kwargs):
        _,password=logins.resolve('login','password')
        logins.clear()
        raise RuntimeError('Setup failed with '+password)
    monkeypatch.setattr(probe,'credentials',new_credentials)
    monkeypatch.setattr(probe,'Browser',browser_failure)
    monkeypatch.setattr(probe.LoggedModel,'preflight',lambda self:{'status':'stub'})
    monkeypatch.setattr(probe,'fingerprints',lambda:{'fixture':'frozen'})
    result=probe.run_probe(tmp_path/'new')
    assert not result['passed'] and result['stop_reason']=='error'
    assert {'sink':'actor-result.json'} in result['secret_exposures']
    assert '[REDACTED]' in result['error']
    assert result['persisted_secret_files']==[] and not held[0]


def test_model_request_secret_is_blocked_not_repaired_or_sent(tmp_path,monkeypatch):
    monkeypatch.setattr(LocalOllama,'request',lambda *args:pytest.fail('Secret must not reach provider'))
    journal=probe.Journal(tmp_path,lambda x:x.replace(USER,'[REDACTED]'),(USER,))
    model=probe.LoggedModel(journal,probe.time.monotonic()+30)
    payload={'messages':[{'role':'user','content':USER}]};before=deepcopy(payload)
    with pytest.raises(RuntimeError,match='not sent'):model.request('/api/chat',payload)
    assert payload==before and journal.exposures
    event=json.loads((tmp_path/'model-calls.jsonl').read_text())
    assert event['blocked_before_provider'] is True and USER not in json.dumps(event)


def test_actual_agent_orchestration_checks_only_after_stop_and_never_provides_credentials(tmp_path,monkeypatch):
    requests=[];events=[];instances=[];held=[]
    class Credentials:
        def add(self,alias,origin,username,password):self.entry=(alias,origin,username,password);held.append(self)
        def listing(self):return [{'alias':self.entry[0],'origin':self.entry[1]}]
        def redact(self,text):
            for value in sorted(probe.secret_variants(self.entry[2:]),key=len,reverse=True):text=text.replace(value,'[REDACTED]')
            return text
    tools=[function_tool('browser_navigate','Navigate',{'url':{'type':'string'}},['url']),
           function_tool('browser_credentials','Aliases',{},[]),
           function_tool('browser_fill_credentials','Fill provided values',{'alias':{'type':'string'},
               'username_target':{'type':'string'},'password_target':{'type':'string'}},['alias','username_target','password_target']),
           function_tool('browser_click','Click',{'target':{'type':'string'}},['target'])]
    class Browser:
        def __init__(self,output,headless,logins):
            self.logins=logins;self.tools=tools;self.server=None;self.opener,_=client();self.filled=False
            self.temp=tempfile.TemporaryDirectory();self.scratch=Path(self.temp.name);instances.append(self)
        def call(self,name,args):
            events.append('tool:'+name)
            if name=='browser_navigate':
                with self.opener.open(args['url']) as response:return {'text':response.read().decode()}
            if name=='browser_credentials':return {'text':json.dumps(self.logins.listing())}
            if name=='browser_fill_credentials':self.filled=True;return {'text':'Credentials filled; submission is still required.'}
            assert name=='browser_click' and self.filled
            _,origin,user,password=self.logins.entry
            with post(self.opener,origin+'/login',user,password) as response:return {'text':response.read().decode()}
        def close(self):events.append('browser_closed');self.temp.cleanup()
    def request(self,path,payload=None):
        requests.append((path,deepcopy(payload)))
        if path=='/api/show':return {'details':{'format':'gguf'},'capabilities':['tools']}
        count=sum(p=='/api/chat' for p,_ in requests)
        if count==5:
            code=re.search(r'ACCOUNT-[0-9A-F]+',payload['messages'][-1]['content']).group()
            events.append('model_final');return {'message':{'content':'Signed in. Protected record '+code}}
        name,args=[('browser_navigate',{'url':re.search(r'http://[^ ]+',payload['messages'][1]['content']).group().rstrip('.')}),
                   ('browser_credentials',{}),('browser_fill_credentials',{'alias':'login','username_target':'#account-name','password_target':'#account-password'}),
                   ('browser_click',{'target':'button[type=submit]'})][count-1]
        return {'message':{'content':'','tool_calls':[{'function':{'name':name,'arguments':args}}]}}
    fixture=probe.serve_fixture
    from contextlib import contextmanager
    @contextmanager
    def observed_fixture(*args):
        with fixture(*args) as site:
            state=site.state
            def audited_state():events.append('independent_check');return state()
            site.state=audited_state
            yield site
    monkeypatch.setattr(probe,'credentials',Credentials);monkeypatch.setattr(probe,'Browser',Browser)
    monkeypatch.setattr(probe,'serve_fixture',observed_fixture);monkeypatch.setattr(LocalOllama,'request',request)
    monkeypatch.setattr(probe,'fingerprints',lambda:{'fixture':'frozen'})
    output=tmp_path/'new';result=probe.run_probe(output)
    assert result['passed'] and result['stop_reason']=='model_final' and result['server_state']['successful_logins']==1
    assert events.index('model_final')<events.index('browser_closed')<events.index('independent_check')
    assert len(instances)==1 and not instances[0].scratch.exists()
    chats=[p for path,p in requests if path=='/api/chat']
    assert len(chats)==5 and all(p['tools']==tools for p in chats)
    assert all(len([m for m in p['messages'] if m['role']=='user'])==1 for p in chats)
    for secret in held[0].entry[2:]:assert secret not in json.dumps(requests,ensure_ascii=False)
    assert result['secret_exposures']==[] and result['persisted_secret_files']==[]
    assert not json.loads((output/'manifest.json').read_text())['completion_callback']


def test_existing_output_fails_before_fixture_or_provider(tmp_path,monkeypatch):
    monkeypatch.setattr(probe,'serve_fixture',lambda *a:pytest.fail('No new fixture'))
    with pytest.raises(FileExistsError):probe.run_probe(tmp_path)
