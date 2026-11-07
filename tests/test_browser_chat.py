"""Local route/controller checks; actor stubs are not model acceptance evidence."""
from contextlib import contextmanager
from copy import deepcopy
import json
import re
from types import SimpleNamespace

import pytest

from ledger import browser as runtime
from ledger.browser_credentials import SessionCredentials
from ledger.browser_chat import BrowserChat, BrowserRoutingError, BrowserRoutingUnavailable


def decision(intent='browser', task='', needs_login=False):
    return {'message': {'content': json.dumps(dict(intent=intent, task=task, needs_login=needs_login))}}


class Models:
    def __init__(self, routes=(), actor=None):
        self.routes=list(routes);self.actor=actor;self.instances=[];self.requests=[];self.chats=[]
    def __call__(self, *, thinking=None):
        owner=self
        class Model:
            model='local-test';vision=False;json_tools=False
            def preflight(self):return {'local':True}
            def generation_options(self):return {'num_ctx':32768,'num_predict':8192}
            def request(self,path,payload=None):
                owner.requests.append((path,deepcopy(payload)))
                return owner.routes.pop(0)
            def chat(self,messages,tools):
                owner.chats.append((deepcopy(messages),deepcopy(tools)))
                return owner.actor(messages,tools) if owner.actor else {'content':'Browser result.'}
        instance=Model();instance.thinking=thinking;self.instances.append(instance);return instance


class Browsers:
    def __init__(self):self.instances=[];self.observed='https://observed.example/login'
    def __call__(self,output,*,headless=False,logins=None):
        owner=self
        class Browser:
            def __init__(self):
                self.logins=deepcopy(logins);self.closed=False;self.output=output
                self.tools=[runtime.function_tool('browser_snapshot','Read page',{},[])]
                self.tools += runtime.LOGIN_TOOLS if self.logins else runtime.IMAGE_TOOLS
                self.server=SimpleNamespace(call_result=lambda *a,**kw:{'content':[{'type':'text',
                    'text':'### Result\n'+json.dumps(owner.observed)}]})
            def call(self,name,args):return {'text':'PRIVATE PAGE CONTENT; https://untrusted.example/login'}
            def redact(self,text):return self.logins.redact(text) if self.logins else text
            def close(self):
                self.closed=True
                if self.logins:self.logins.clear()
        browser=Browser();self.instances.append(browser);return browser


def provider(calls):
    def prompt(origins):
        calls.append(origins)
        values=SessionCredentials();values.add('login',origins[0],' private-user ',' private-password ')
        return values
    return prompt


def test_lazy_construction_and_strict_local_three_way_route(tmp_path):
    models=Models([decision('chat'),decision('change','Fix browser.py'),decision('browser','DO NOT REWRITE')])
    browsers=Browsers();controller=BrowserChat(tmp_path,model_factory=models,browser_factory=browsers)
    assert not models.instances and not browsers.instances and not controller.active
    assert controller.route('What is a browser?')==('chat','')
    assert controller.route('Fix the browser.py login bug')==('change','Fix browser.py')
    original='Find public planet photographs in the browser.'
    assert controller.route(original)==('browser',original)
    assert [m.thinking for m in models.instances]==[False]
    for path,payload in models.requests:
        assert path=='/api/chat' and payload['think'] is False
        assert payload['format']['additionalProperties'] is False
        assert set(payload['format']['properties'])=={'intent','task','needs_login'}
        assert payload['stream'] is False and payload['truncate'] is False
    assert not browsers.instances


@pytest.mark.parametrize('reply',[
    {'message':{'content':'not JSON'}},
    {'message':{'content':'{"intent":"browser","intent":"chat","task":"","needs_login":false}'}},
    decision('unknown'),decision('chat',needs_login=True),
    {'message':{'content':'{"intent":"browser","task":"","needs_login":false,"url":"https://evil.test"}'}},
    {**decision(),'done_reason':'length'},
])
def test_malformed_route_never_starts_browser(tmp_path,reply):
    browsers=Browsers();controller=BrowserChat(tmp_path,model_factory=Models([reply]),browser_factory=browsers)
    with pytest.raises(BrowserRoutingError):controller.route('Open a website')
    assert not browsers.instances and not controller.active


def test_local_unavailability_is_distinct_and_never_uses_remote_backend(tmp_path):
    def unavailable(**kwargs):raise ConnectionError('offline')
    controller=BrowserChat(tmp_path,model_factory=unavailable)
    with pytest.raises(BrowserRoutingUnavailable):controller.route('hello')


def test_same_browser_and_agent_survive_followups_without_page_content_in_router(tmp_path):
    def actor(messages,tools):
        return ({'content':'Observed account.'} if messages[-1]['role']=='tool' else
                {'content':'','tool_calls':[{'function':{'name':'browser_snapshot','arguments':{}}}]})
    models=Models([decision(),decision()],actor);browsers=Browsers()
    controller=BrowserChat(tmp_path,model_factory=models,browser_factory=browsers)
    controller.route('Open the account page');assert controller.ask('Open the account page')=='Observed account.'
    controller.route('Read it again');controller.ask('Read it again')
    assert len(browsers.instances)==1 and [m.thinking for m in models.instances]==[False,None]
    assert len([m for m in models.chats[-1][0] if m['role']=='user'])==2
    router=json.dumps(models.requests)
    assert 'Open the account page' in router and 'PRIVATE PAGE CONTENT' not in router
    assert 'untrusted.example' not in router
    assert controller.active and controller.lastrequest=='Read it again'
    controller.clear()
    assert browsers.instances[0].closed and not controller.active and controller.lastrequest==''


def test_missing_login_site_waits_then_uses_only_original_user_url(tmp_path):
    calls=[];models=Models([decision(needs_login=True),decision(task='https://evil.example/')]);browsers=Browsers()
    controller=BrowserChat(tmp_path,model_factory=models,browser_factory=browsers,prompt_credentials=provider(calls))
    controller.route('Sign in and read my account record')
    assert 'site' in controller.ask('Sign in and read my account record').lower()
    assert not calls and not browsers.instances and not models.chats
    supplied='https://accounts.example/login'
    controller.route(supplied);controller.ask(supplied)
    assert calls==[['https://accounts.example']]
    assert 'Sign in and read my account record' in models.chats[0][0][-1]['content']
    assert 'evil.example' not in models.chats[0][0][-1]['content']


def test_login_reuses_same_origin_but_recreates_for_new_origin_and_clear_keeps_masks(tmp_path):
    calls=[];models=Models([decision(needs_login=True)]*3);browsers=Browsers()
    controller=BrowserChat(tmp_path,model_factory=models,browser_factory=browsers,prompt_credentials=provider(calls))
    for text in ('Sign into https://one.example/login','Sign into https://one.example/account',
                 'Sign into https://two.example/login'):
        controller.route(text);controller.ask(text)
    assert calls==[['https://one.example'],['https://two.example']]
    assert len(browsers.instances)==2 and browsers.instances[0].closed
    assert not browsers.instances[0].logins
    controller.clear()
    assert all(b.closed and not b.logins for b in browsers.instances)
    assert controller.redact('private-user / private-password')=='[REDACTED] / [REDACTED]'
    assert not controller.active


def test_active_page_origin_is_observed_not_extracted_from_page_content(tmp_path):
    calls=[];models=Models([decision(),decision(needs_login=True)]);browsers=Browsers()
    controller=BrowserChat(tmp_path,model_factory=models,browser_factory=browsers,prompt_credentials=provider(calls))
    controller.route('Browse the site');controller.ask('Browse the site')
    controller.route('Sign in here');controller.ask('Sign in here')
    assert calls==[['https://observed.example']]
    assert len(browsers.instances)==2 and browsers.instances[0].closed
    assert not browsers.instances[1].logins is browsers.instances[0].logins
    fresh= models.chats[-1][0]
    assert len([m for m in fresh if m['role']=='user'])==1
    assert not any(m['role']=='tool' for m in fresh)
    assert 'Sign in here' in fresh[-1]['content']
    assert browsers.observed in fresh[-1]['content']
    assert 'untrusted.example' not in fresh[-1]['content']


@pytest.mark.parametrize('text',[
    'Sign into http://remote.example/login',
    'Sign into https://user:password@example.com/login',
    'Sign into https://first.example/ or https://second.example/',
])
def test_ambiguous_or_unsafe_user_site_never_prompts_or_starts_browser(tmp_path,text):
    calls=[];browsers=Browsers();controller=BrowserChat(tmp_path,model_factory=Models([decision(needs_login=True)]),
        browser_factory=browsers,prompt_credentials=provider(calls))
    controller.route(text)
    result=controller.ask(text)
    assert 'site' in result.lower() or 'origin' in result.lower()
    assert not calls and not browsers.instances


def test_actor_error_cleans_browser_before_reraising_sanitized_error(tmp_path):
    calls=[];browsers=Browsers()
    def fail(*args):raise RuntimeError('failed private-password')
    controller=BrowserChat(tmp_path,model_factory=Models([decision(needs_login=True)],fail),
        browser_factory=browsers,prompt_credentials=provider(calls))
    text='Sign into https://one.example/login';controller.route(text)
    with pytest.raises(RuntimeError,match='failed') as error:controller.ask(text)
    assert 'private-password' not in str(error.value)
    assert browsers.instances[0].closed and not controller.active


def test_private_url_observation_scrubs_artifacts_and_cleans_up_on_error(tmp_path):
    calls=[];browsers=Browsers();models=Models([decision(needs_login=True)]*2)
    controller=BrowserChat(tmp_path,model_factory=models,browser_factory=browsers,prompt_credentials=provider(calls))
    text='Sign into https://one.example/login';controller.route(text);controller.ask(text)
    active=browsers.instances[0];scrubbed=[]
    active._scrub_login_artifacts=lambda:scrubbed.append(True)
    def fail(*args):raise RuntimeError('metadata failed private-password')
    active.server.call_result=fail
    controller.route('Sign in here')
    with pytest.raises(RuntimeError,match='metadata failed') as error:controller.ask('Sign in here')
    assert 'private-password' not in str(error.value)
    assert scrubbed==[True] and active.closed and not controller.active


@pytest.mark.parametrize('error',[EOFError,KeyboardInterrupt])
def test_cancelled_credential_prompt_closes_existing_browser(tmp_path,error):
    models=Models([decision(),decision(needs_login=True)]);browsers=Browsers()
    def cancelled(origins):raise error()
    controller=BrowserChat(tmp_path,model_factory=models,browser_factory=browsers,prompt_credentials=cancelled)
    controller.route('Browse the site');controller.ask('Browse the site')
    controller.route('Sign into https://one.example/login')
    with pytest.raises(KeyboardInterrupt if error is KeyboardInterrupt else RuntimeError):
        controller.ask('Sign into https://one.example/login')
    assert browsers.instances[0].closed and not controller.active


@pytest.mark.parametrize('text,expected',[
    ('Download images from the web',True),('Sign in to my account',True),
    ('Play chess in the browser',True),('Scrape https://example.com',True),
    ('Fix the login bug in browser.py',False),('What is a browser?',False),
])
def test_unavailability_guard_is_conservative_not_the_normal_router(text,expected):
    assert BrowserChat.looks_like_browser_request(text) is expected


@pytest.mark.skipif(not runtime.runtime_ready(),reason='installed Chromium runtime required')
@pytest.mark.parametrize('late_auth',[False,True])
def test_real_chromium_controller_hidden_input_and_persistent_private_login(tmp_path,monkeypatch,late_auth):
    from experiments.browser_login_probe import serve_fixture
    from ledger import tui
    username='  private+controller@example.test  ';password='  exact controller "password" & caf\u00e9  '
    inputs=iter([username,password]);prompts=[];paused=[]
    def hidden(prompt):
        assert paused and paused[-1]=='entered'
        prompts.append(prompt);return next(inputs)
    @contextmanager
    def pause():
        paused.append('entered')
        try:yield
        finally:paused.append('exited')
    monkeypatch.setattr('getpass.getpass',hidden);monkeypatch.setattr(tui,'paused',pause)
    with serve_fixture(username,password) as site:
        steps=iter([('browser_navigate',{'url':site.login_url}),
                    ('browser_fill_credentials',{'alias':'login','username_target':'#account-name','password_target':'#account-password'}),
                    ('browser_click',{'target':'button[type=submit]'}),None,('browser_snapshot',{}),None])
        def actor(messages,tools):
            names={t['function']['name'] for t in tools}
            if 'browser_fill_credentials' not in names:
                assert late_auth
                if messages[-1]['role']=='user':
                    return {'content':'','tool_calls':[{'function':{'name':'browser_navigate','arguments':{'url':site.login_url}}}]}
                return {'content':'Login page opened.'}
            assert not names&{'browser_evaluate','image_save','data_extract'}
            if late_auth and len(messages)==2:
                assert 'Sign in here' in messages[-1]['content']
                assert site.login_url in messages[-1]['content']
            step=next(steps)
            if step:return {'content':'','tool_calls':[{'function':{'name':step[0],'arguments':step[1]}}]}
            code=re.search(r'ACCOUNT-[0-9A-F]+',messages[-1]['content']).group()
            return {'content':'Signed in; record '+code}
        models=Models(([decision()] if late_auth else [])+[decision(needs_login=True),decision()],actor)
        controller=BrowserChat(tmp_path,model_factory=models,headless=True,output=tmp_path/'files')
        try:
            task='Sign into '+site.login_url+' and report the protected record.'
            if late_auth:
                initial='Open '+site.login_url
                controller.route(initial);assert controller.ask(initial)=='Login page opened.'
                task='Sign in here and report the protected record.'
            controller.route(task);assert site.record_code in controller.ask(task)
            controller.route('Read that record again');assert site.record_code in controller.ask('Read that record again')
            assert len(prompts)==2
            assert username not in json.dumps(models.chats,ensure_ascii=False)
            assert password not in json.dumps(models.chats,ensure_ascii=False)
            assert site.state()['successful_logins']==1 and site.state()['protected_reads']>=1
        finally:controller.close()
