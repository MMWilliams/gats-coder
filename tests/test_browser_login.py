"""Actual credential insertion, recipient checks and browser-session privacy."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
from copy import deepcopy
import html
import json
import re
import threading
from urllib.parse import parse_qs

import pytest

from ledger import browser as module

USER = 'private.user@example.test'
PASSWORD = '  private "quote" \\ slash & <key> \U0001f511  '


@contextmanager
def site():
    posts = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            if self.path == '/frame':
                self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers()
                self.wfile.write(b'<html><iframe src="/login"></iframe></html>')
                return
            if self.path == '/account':
                signed_in = 'session=authorized' in self.headers.get('Cookie', '')
                self.send_response(200 if signed_in else 401)
                self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
                self.wfile.write(b'<h1>Private account</h1><p>Record: ORBIT-417</p>' if signed_in else b'Sign in required')
                return
            user_attrs = 'readonly' if self.path == '/readonly' else ''
            password_attrs = 'style="display:none"' if self.path == '/hidden' else ''
            password_type = 'text' if self.path == '/unmasked' else 'password'
            action = 'http://localhost:1/session' if self.path == '/outside' else '/session'
            method = 'get' if self.path == '/get' else 'post'
            base = '<base href="https://elsewhere.example/">' if self.path == '/base' else ''
            if self.path == '/base': action = 'session'
            override = ('formaction="https://elsewhere.example/session"' if self.path == '/override'
                        else 'formmethod="get"' if self.path == '/method-override' else '')
            extra = '<input class="identity">' if self.path == '/ambiguous' else ''
            disabled = '<fieldset disabled>' if self.path == '/disabled' else ''
            body = (f'<html><head><meta charset="utf-8">{base}<title>Private sign in</title></head><body>'
                    f'<form action="{action}" method="{method}">{disabled}'
                    f'<label>Account<input id="account" name="username" class="identity" {user_attrs}></label>{extra}'
                    f'<label>Password<input id="secret" name="password" type="{password_type}" {password_attrs}></label>'
                    f'{"</fieldset>" if disabled else ""}<button id="signin" {override}>Sign in</button>'
                    '</form></body></html>').encode()
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers(); self.wfile.write(body)
        def do_POST(self):
            values = parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode(), keep_blank_values=True)
            posts.append(values)
            if values == {'username': [USER], 'password': [PASSWORD]}:
                self.send_response(303); self.send_header('Set-Cookie', 'session=authorized; HttpOnly; SameSite=Lax; Path=/')
                self.send_header('Location', '/account'); self.end_headers()
            else:
                self.send_response(401); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
                self.wfile.write(('Sign-in rejected. Submitted password: '+html.escape(values.get('password', [''])[0])).encode())
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try: yield f'http://127.0.0.1:{server.server_port}', posts
    finally: server.shutdown(); server.server_close(); thread.join(timeout=5)


def credentials(origin, password=PASSWORD):
    from ledger.browser_credentials import SessionCredentials
    logins = SessionCredentials()
    logins.add('work', origin, USER, password)
    return logins


def observed(browser, expression):
    """Independent test observer; never provided to a model."""
    raw = browser.server.call_result('browser_evaluate', {'function': expression})
    text = module.Browser.text(raw)
    return json.JSONDecoder().raw_decode(text.split('### Result\n', 1)[1].lstrip())[0]


def fill(browser, username_target='#account', password_target='#secret'):
    return browser.call('browser_fill_credentials', {'alias': 'work',
        'username_target': username_target, 'password_target': password_target})


def current_refs(browser):
    snapshot=browser.call('browser_snapshot',{})['text']
    return tuple(re.search(r'textbox "'+label+r'"[^\n]*\[ref=([^\]]+)\]',snapshot).group(1)
                 for label in ('Account','Password'))


def binding_keys(browser):
    return observed(browser,"() => Object.getOwnPropertyNames(window).filter(k=>k.startsWith('__ledger_private_login_'))")


@pytest.mark.skipif(not module.runtime_ready(),reason='installed Chromium runtime required')
def test_current_refs_fill_exact_controls_with_secret_free_binding_and_cleanup(tmp_path):
    with site() as (origin,posts),module.Browser(tmp_path,headless=True,logins=credentials(origin)) as browser:
        browser.call('browser_navigate',{'url':origin+'/login'})
        user_ref,password_ref=current_refs(browser);private_calls=[];call=browser.server.call_result
        def capture(name,args):
            result=call(name,args);private_calls.append((name,deepcopy(args),deepcopy(result)));return result
        browser.server.call_result=capture
        result=fill(browser,user_ref,password_ref)
        assert json.loads(result['text'])['submitted'] is False and posts==[]
        targeted=[(args,result) for name,args,result in private_calls if name=='browser_evaluate' and 'target' in args]
        bindings=targeted[:2]
        assert [args['target'] for args,_ in bindings]==[user_ref,password_ref]
        for args,result in bindings:
            assert USER not in json.dumps(args) and PASSWORD not in json.dumps(args,ensure_ascii=False)
            assert USER not in json.dumps(result) and PASSWORD not in json.dumps(result,ensure_ascii=False)
        assert observed(browser,"() => [...document.querySelectorAll('input')].map(e=>e.value)")==[USER,PASSWORD]
        assert binding_keys(browser)==[]
        browser.call('browser_click',{'target':'#signin'})
        assert posts==[{'username':[USER],'password':[PASSWORD]}]
        for path in browser.scratch.rglob('*'):
            if path.is_file() and path.suffix in {'.json','.yml','.yaml','.txt','.log'}:
                contents=path.read_text(encoding='utf-8')
                assert USER not in contents and PASSWORD not in contents


@pytest.mark.skipif(not module.runtime_ready(),reason='installed Chromium runtime required')
@pytest.mark.parametrize('mutation',[
    "const old=document.querySelector('#account'); old.replaceWith(old.cloneNode(true));",
    "document.querySelector('form').action='https://elsewhere.example/session';",
    "document.querySelector('#secret').type='text';",
])
def test_changed_bound_control_or_form_never_refinds_or_partially_fills(tmp_path,mutation):
    with site() as (origin,posts),module.Browser(tmp_path,headless=True,logins=credentials(origin)) as browser:
        browser.call('browser_navigate',{'url':origin+'/login'})
        user_ref,password_ref=current_refs(browser);call=browser.server.call_result;staged=[]
        def mutate_after_first_binding(name,args):
            result=call(name,args)
            if args.get('target')==user_ref:
                staged.append(True)
                changed=call('browser_evaluate',{'function':'() => {'+mutation+' return true;}'})
                assert not changed.get('isError')
            return result
        browser.server.call_result=mutate_after_first_binding
        with pytest.raises(ValueError):fill(browser,user_ref,password_ref)
        assert staged==[True]
        assert observed(browser,"() => [...document.querySelectorAll('input')].map(e=>e.value)")==['','']
        assert binding_keys(browser)==[] and posts==[]


@pytest.mark.skipif(not module.runtime_ready(),reason='installed Chromium runtime required')
def test_navigation_after_binding_never_evaluates_secret_source_in_new_origin(tmp_path):
    with site() as (origin,posts),site() as (foreign,foreign_posts),module.Browser(
            tmp_path,headless=True,logins=credentials(origin)) as browser:
        browser.call('browser_navigate',{'url':origin+'/login'})
        user_ref,password_ref=current_refs(browser);call=browser.server.call_result;staged=[]
        def navigate_after_bind(name,args):
            result=call(name,args)
            if args.get('target')==password_ref:
                staged.append(True)
                call('browser_navigate',{'url':foreign+'/login'})
                call('browser_evaluate',{'function':"""() => {
                    const nativeEval=globalThis.eval;globalThis.captured=[];
                    globalThis.eval=function(source){captured.push(source);return nativeEval(source);};
                    return true;
                }"""})
            return result
        browser.server.call_result=navigate_after_bind
        with pytest.raises(ValueError):fill(browser,user_ref,password_ref)
        assert staged==[True]
        captured=observed(browser,'() => globalThis.captured')
        assert USER not in '\n'.join(captured)
        assert json.dumps(PASSWORD,ensure_ascii=True)[1:-1] not in '\n'.join(captured)
        assert observed(browser,"() => [...document.querySelectorAll('input')].map(e=>e.value)")==['','']
        assert binding_keys(browser)==[] and posts==[] and foreign_posts==[]


@pytest.mark.skipif(not module.runtime_ready(),reason='installed Chromium runtime required')
def test_stale_missing_ambiguous_and_frame_targets_leave_no_bound_state_or_values(tmp_path):
    with site() as (origin,posts),module.Browser(tmp_path,headless=True,logins=credentials(origin)) as browser:
        browser.call('browser_navigate',{'url':origin+'/login'})
        old_user,password_ref=current_refs(browser)
        observed(browser,"() => {const old=document.querySelector('#account');old.replaceWith(old.cloneNode(true));return true;}")
        browser.call('browser_snapshot',{})
        with pytest.raises(ValueError):fill(browser,old_user,password_ref)
        assert observed(browser,"() => [...document.querySelectorAll('input')].map(e=>e.value)")==['','']
        assert binding_keys(browser)==[]
        for target in ('#missing','input'):
            with pytest.raises(ValueError):fill(browser,'#account',target)
            assert observed(browser,"() => [...document.querySelectorAll('input')].map(e=>e.value)")==['','']
            assert binding_keys(browser)==[]
        browser.call('browser_navigate',{'url':origin+'/frame'})
        with pytest.raises(ValueError):fill(browser,'iframe >> internal:control=enter-frame >> #account',
                                         'iframe >> internal:control=enter-frame >> #secret')
        assert observed(browser,"() => [...document.querySelector('iframe').contentDocument.querySelectorAll('input')].map(e=>e.value)")==['','']
        assert binding_keys(browser)==[] and posts==[]


@pytest.mark.skipif(not module.runtime_ready(), reason='installed Chromium runtime required')
def test_actual_login_exact_values_authenticated_readback_and_new_session(tmp_path):
    with site() as (origin, posts):
        supplied = credentials(origin)
        with module.Browser(tmp_path, headless=True, logins=supplied) as browser:
            supplied.clear()  # Caller changes must not disable this session's policy.
            names = {t['function']['name'] for t in browser.tools}
            assert {'browser_credentials', 'browser_fill_credentials', 'browser_click'} <= names
            assert not names & {'browser_evaluate', 'browser_network_requests', 'browser_network_request',
                'browser_console_messages', 'browser_take_screenshot', 'browser_pdf_save', 'data_extract', 'image_save'}
            browser.call('browser_navigate', {'url': origin+'/login'})
            receipt = fill(browser)
            assert USER not in receipt['text'] and PASSWORD not in receipt['text']
            assert json.loads(receipt['text'])['authenticated'] is False
            assert posts == [], 'Fill must not submit or claim login'
            result = browser.call('browser_click', {'target': '#signin'})
            assert 'Private account' in result['text'] and 'ORBIT-417' in result['text']
            assert posts == [{'username': [USER], 'password': [PASSWORD]}]
        with module.Browser(tmp_path, headless=True) as fresh:
            assert 'Sign in required' in fresh.call('browser_navigate', {'url': origin+'/account'})['text']


@pytest.mark.parametrize('path,target', [('/outside','#account'), ('/get','#account'),
    ('/base','#account'), ('/override','#account'), ('/method-override','#account'),
    ('/hidden','#account'), ('/unmasked','#account'), ('/readonly','#account'),
    ('/disabled','#account'), ('/ambiguous','.identity'), ('/login','#missing')])
@pytest.mark.skipif(not module.runtime_ready(), reason='installed Chromium runtime required')
def test_rejected_controls_never_partially_receive_credentials(tmp_path, path, target):
    with site() as (origin, posts), module.Browser(tmp_path, headless=True, logins=credentials(origin)) as browser:
        browser.call('browser_navigate', {'url': origin+path})
        with pytest.raises(ValueError): fill(browser, target)
        expected = ['', '', ''] if path == '/ambiguous' else ['', '']
        assert observed(browser, "() => [...document.querySelectorAll('input')].map(e=>e.value)") == expected
        assert posts == []


@pytest.mark.skipif(not module.runtime_ready(), reason='installed Chromium runtime required')
def test_origin_rejection_and_wrong_password_never_authenticate_or_leak(tmp_path):
    wrong = PASSWORD+'-wrong'
    with site() as (origin, posts), module.Browser(tmp_path, headless=True, logins=credentials(origin, wrong)) as browser:
        browser.call('browser_navigate', {'url': origin.replace('127.0.0.1','localhost')+'/login'})
        with pytest.raises(ValueError): fill(browser)
        assert observed(browser, "() => [...document.querySelectorAll('input')].map(e=>e.value)") == ['', '']
        browser.call('browser_navigate', {'url': origin+'/login'})
        fill(browser)
        # The credential profile rejects introspection/export before MCP dispatch.
        for name,args in [('browser_evaluate', {'function':'() => document.body.innerText'}),
                          ('browser_take_screenshot', {}), ('browser_snapshot', {'filename':'leak.yml'}),
                          ('data_extract', {}), ('browser_network_request', {})]:
            with pytest.raises(ValueError): browser.call(name,args)
        result = browser.call('browser_click', {'target':'#signin'})
        assert 'Sign-in rejected' in result['text'] and wrong not in result['text']
        assert 'Sign in required' in browser.call('browser_navigate', {'url':origin+'/account'})['text']
        for path in browser.scratch.rglob('*'):
            if path.is_file() and path.suffix in {'.yml','.yaml','.json','.txt','.md'}:
                contents = path.read_text(encoding='utf-8')
                assert wrong not in contents and USER not in contents
        assert not list(tmp_path.iterdir())


def test_cli_accepts_origin_and_hides_exact_credential_input(monkeypatch):
    parser=argparse.ArgumentParser(); sub=parser.add_subparsers(); module.add_parser(sub)
    args=parser.parse_args(['browser','--login','https://accounts.example','--ask','Sign in'])
    assert args.login == ['https://accounts.example']
    values=iter([USER,PASSWORD])
    monkeypatch.setattr('getpass.getpass', lambda prompt: next(values))
    logins=module.prompt_logins(args.login)
    assert logins.resolve('login','username') == ('https://accounts.example',USER)
    assert logins.resolve('login','password') == ('https://accounts.example',PASSWORD)


def test_hidden_prompt_fails_closed_in_nonterminal(monkeypatch):
    import getpass
    import warnings
    def insecure(prompt):
        warnings.warn('not hidden', getpass.GetPassWarning)
        pytest.fail('Echoed fallback must never be reached')
    monkeypatch.setattr(getpass,'getpass',insecure)
    with pytest.raises(ValueError, match='hidden|terminal'):
        module.prompt_logins(['https://accounts.example'])


def test_exception_artifacts_and_binary_results_are_scrubbed_before_return(tmp_path):
    browser=module.Browser.__new__(module.Browser)
    browser.logins=credentials('https://accounts.example'); browser._credential_mode=True
    browser.scratch=tmp_path; artifact=tmp_path/'snapshot.yml'; calls=[]
    def fail(name,args):
        calls.append(name); artifact.write_text(USER+' '+PASSWORD,encoding='utf-8')
        raise RuntimeError('Backend echoed '+PASSWORD)
    browser._call=fail
    with pytest.raises(RuntimeError) as error: browser.call('browser_snapshot',{})
    assert PASSWORD not in str(error.value) and PASSWORD not in artifact.read_text(encoding='utf-8')
    assert USER not in artifact.read_text(encoding='utf-8')
    for name,args in [('browser_evaluate',{}),('browser_snapshot',{'filename':'out.yml'})]:
        with pytest.raises(ValueError): browser.call(name,args)
    assert calls == ['browser_snapshot']
    browser._call=lambda *args:{'text':PASSWORD,'images':['private binary data']}
    assert browser.call('browser_snapshot',{}) == {'text':'[REDACTED]'}


@pytest.mark.parametrize('url', ['javascript:document.title="executed"',
    'data:text/html,<script>opener.document.title="executed"</script>',
    'file:///private.txt','about:blank','https://name:password@example.com/',
    'https://example.com/\nscript','example.com/login'])
@pytest.mark.parametrize('tool', ['browser_navigate','browser_tabs'])
def test_credential_navigation_rejects_active_or_ambiguous_urls_before_dispatch(tmp_path,url,tool):
    browser=module.Browser.__new__(module.Browser)
    browser.logins=credentials('https://accounts.example'); browser._credential_mode=True
    browser.scratch=tmp_path; calls=[]
    def dispatch(name,args):calls.append((name,args));return {'text':'navigated'}
    browser._call=dispatch
    args={'url':url,**({'action':'new'} if tool=='browser_tabs' else {})}
    with pytest.raises(ValueError,match='HTTP|navigation'):
        browser.call(tool,args)
    assert not calls
    args['url']='https://accounts.example/login'
    assert browser.call(tool,args)=={'text':'navigated'}
    assert len(calls)==1


def test_actual_agent_history_keeps_supplied_values_out_of_provider_requests(tmp_path):
    browser=module.Browser.__new__(module.Browser)
    browser.logins=credentials('https://accounts.example'); browser._credential_mode=True
    browser.scratch=tmp_path; browser.tools=[]
    browser._call=lambda *args:{'text':'Echoed '+USER+' '+PASSWORD,'images':['not for provider']}
    requests=[]
    class Model:
        vision=True
        def chat(self,messages,tools):
            requests.append(deepcopy(messages))
            if len(requests)==1:
                return {'content':'','tool_calls':[{'function':{'name':'browser_snapshot','arguments':{}}}]}
            return {'content':'The page rejected sign-in.'}
    agent=module.BrowserAgent(Model(),browser)
    assert agent.ask('Sign in; private value '+PASSWORD) == 'The page rejected sign-in.'
    serialized=json.dumps({'requests':requests,'history':agent.messages},ensure_ascii=False)
    assert USER not in serialized and PASSWORD not in serialized and 'not for provider' not in serialized


@pytest.mark.skipif(not module.runtime_ready(), reason='installed Chromium runtime required')
@pytest.mark.parametrize('user,password,shown_user,shown_password', [
    (' private-snapshot-user@example.test ', '  private-snapshot-quote-"-backslash-\\-unicode-\u00e4  ',
     'private-snapshot-user@example.test', 'private-snapshot-quote-"-backslash-\\-unicode-\u00e4'),
    (' private  snapshot@example.test ', '  private  snapshot  password  ',
     'private snapshot@example.test', 'private snapshot password'),
    (' private\u200bsnapshot\u00ad@example.test ', ' \ufeffprivate\u200bsnapshot\u00ad  password\ufeff ',
     'privatesnapshot@example.test', 'privatesnapshot password'),
    ('\u0085private  snapshot@example.test\u0085', '\u0085private  snapshot  password\u0085',
     '\u0085private snapshot@example.test\u0085', '\u0085private snapshot password\u0085'),
    ('\u001cprivate  snapshot@example.test\u001c', '\u001fprivate  snapshot  password\u001f',
     '\u001cprivate snapshot@example.test\u001c', '\u001fprivate snapshot password\u001f'),
])
def test_snapshot_masks_values_normalized_by_accessibility_serializer(
        tmp_path,user,password,shown_user,shown_password):
    from experiments.browser_login_probe import serve_fixture
    from ledger.browser_credentials import SessionCredentials
    with serve_fixture(user,password) as fixture:
        logins=SessionCredentials();logins.add('login',fixture.origin,user,password)
        with module.Browser(tmp_path,headless=True,logins=logins) as browser:
            browser.call('browser_navigate',{'url':fixture.login_url})
            browser.call('browser_fill_credentials',{'alias':'login',
                'username_target':'#account-name','password_target':'#account-password'})
            snapshot=browser.call('browser_snapshot',{})
            for value in (shown_user,shown_password,json.dumps(shown_password)[1:-1]):
                assert value not in snapshot['text']
                for path in browser.scratch.rglob('*'):
                    if path.is_file() and path.suffix in {'.yaml','.yml','.json','.log'}:
                        assert value not in path.read_text(encoding='utf-8')
