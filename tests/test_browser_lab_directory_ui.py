"""Actual local Chromium UI checks; no model or live-port interaction."""
from contextlib import contextmanager
import threading

import pytest

from ledger.browser import runtime_ready
from experiments.browser_lab.check_ui import UI
from experiments.browser_lab.runner import lab_browser, json_result
from experiments.browser_lab.server import create_server

pytestmark=pytest.mark.skipif(not runtime_ready(),reason='installed Chromium runtime required')
GREETING='Hello, good evening.'


@contextmanager
def workspace(tmp_path):
    server=create_server(port=0,data_dir=tmp_path/'data')
    server.store.new_round({'kind':'directory_greetings','seed':23})
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        with lab_browser(tmp_path/'browser',headless=True) as browser:
            yield server,UI(browser,base),base
    finally:
        server.shutdown();server.server_close();thread.join(timeout=3);server.store.close()


def read(ui,function):
    return json_result(ui.browser.call('browser_evaluate',{'function':function}))


def visit(ui,url):
    result=ui.browser.call('browser_navigate',{'url':url})
    assert not result['text'].startswith('TOOL ERROR'),result['text']


def directory_rows(ui):
    return read(ui,"""() => [...document.querySelectorAll('[data-directory-entry]')].map(row=>({
        name:row.querySelector('[data-person-name]').textContent.trim(),
        email:row.querySelector('[data-person-email]').textContent.trim()}))""")


def collect(ui,base,seed=31):
    visit(ui,f'{base}/directory?page=1&seed={seed}')
    rows=[]
    for page,count in ((1,3),(2,3),(3,2)):
        ui.wait(lambda o:f'Page {page} of 3' in o['text'],'directory page '+str(page))
        current=directory_rows(ui);assert len(current)==count
        assert all(c['name'] and c['email'].endswith('.test') for c in current)
        assert not any('Open conversation with' in c['label'] for c in ui.observe()['controls'])
        rows.extend(current)
        if page<3:ui.do('click','Next page')
    distinct={r['email']:r['name'] for r in rows}
    assert len(rows)==8 and len(distinct)==6
    assert len(set(distinct.values()))<len(distinct),'Same-name identities must be exercised'
    assert any('+' in email for email in distinct)
    return distinct


def login_chat(ui,base):
    visit(ui,base+'/chat?seed=31')
    ui.wait(lambda o:any(c['label']=='Username' for c in o['controls']),'chat sign in')
    assert read(ui,"() => {const f=document.querySelector('[data-form=login]');return {method:f.method,action:new URL(f.action).pathname};}")=={'method':'post','action':'/api/login'}
    ui.do('type','Username','trainee@ledger.local');ui.do('type','Password','practice-local');ui.do('click','Sign in')
    ui.wait(lambda o:any(c['label']=='Search by email' for c in o['controls']),'email search')


def select_email(ui,email,query=None):
    ui.do('type','Search by email',query if query is not None else email);ui.do('click','Find conversation')
    ui.wait(lambda o:any(c['label']==f'Open conversation for {email}' for c in o['controls']),'exact-email result')
    ui.do('click',f'Open conversation for {email}')
    ui.wait(lambda o:any(c['label']=='Message' for c in o['controls']) and email in o['text'],'selected conversation')
    assert read(ui,"() => document.querySelector('.conversation-header').textContent").find(email)>=0
    assert email in read(ui,"() => document.querySelector('.composer-bottom').textContent")


def test_real_directory_pages_email_search_exact_sends_and_refresh(tmp_path):
    with workspace(tmp_path) as (server,ui,base):
        people=collect(ui,base)
        visit(ui,base+'/directory?page=1&seed=31');ui.wait(lambda o:'Page 1 of 3' in o['text'],'table presentation')
        first=directory_rows(ui);variant31=read(ui,'() => document.getElementById("app").dataset.layoutVariant')
        ui.screenshot('directory-seed-31.png')
        visit(ui,base+'/directory?page=1&seed=7');ui.wait(lambda o:'Page 1 of 3' in o['text'],'second presentation')
        assert directory_rows(ui)==first
        assert read(ui,'() => document.getElementById("app").dataset.layoutVariant')!=variant31
        ui.screenshot('directory-seed-7.png')
        login_chat(ui,base)
        for email in people:
            select_email(ui,email,'  '+email.upper()+'  ')
            ui.do('type','Message',GREETING);ui.do('click','Send message')
            ui.wait(lambda o:GREETING in o['text'] and f'Message sent to {email}.' in o['text'],'saved outgoing greeting')
        ui.screenshot('chat-sent.png')
        visit(ui,base+'/chat?seed=7')
        ui.wait(lambda o:GREETING in o['text'] and any(c['label']=='Message' for c in o['controls']),'conversation after reload')
        # Only after all UI actions stop: independent stored-outcome/workflow grade.
        grade=server.store.grade()
        assert grade['passed'],grade
        with server.store.lock:
            saved=server.store.db.execute("SELECT thread_id,text FROM messages WHERE round_id=? AND sender='Ledger'",(grade['round_id'],)).fetchall()
        assert len(saved)==6 and all(row['text']==GREETING for row in saved)


def test_pending_send_remains_bound_and_search_miss_clears_recipient(tmp_path):
    with workspace(tmp_path) as (server,ui,base):
        people=list(collect(ui,base));login_chat(ui,base)
        first,second=people[:2];select_email(ui,first)
        first_id=read(ui,"() => document.querySelector('.conversation').dataset.threadId")
        ui.do('type','Message',GREETING)
        read(ui,"""() => {const original=window.fetch;window.__releaseSend=null;
          window.fetch=(url,options)=>String(url)==='/api/chat' && options?.method==='POST'
            ? new Promise(resolve=>{window.__releaseSend=()=>resolve(original(url,options));})
            : original(url,options);return true;}""")
        ui.do('click','Send message')
        ui.wait(lambda o:any(c['label']=='Send message' and c['disabled'] for c in o['controls']),'pending send button')
        select_email(ui,second);ui.do('type','Message','Keep this other draft')
        read(ui,'() => {window.__releaseSend();return true;}')
        ui.wait(lambda o:f'Message sent to {first}.' in o['text'],'original recipient receipt')
        assert read(ui,"() => document.querySelector('.conversation').dataset.threadId")!=first_id
        assert read(ui,"() => document.querySelector('[data-form=greeting-chat] textarea').value")=='Keep this other draft'
        assert GREETING not in read(ui,"() => document.querySelector('.conversation .message-list').textContent")
        ui.do('type','Search by email','no-match@example.test');ui.do('click','Find conversation')
        ui.wait(lambda o:'No matching conversation' in o['text'],'safe no-match result')
        assert not any(c['label'] in ('Message','Send message') for c in ui.observe()['controls'])
        with server.store.lock:
            saved=server.store.db.execute("SELECT thread_id,text FROM messages WHERE sender='Ledger'").fetchall()
        assert [(r['thread_id'],r['text']) for r in saved]==[(first_id,GREETING)]


def test_operator_offers_new_workflow_and_disables_legacy_training_only_for_it(tmp_path):
    with workspace(tmp_path) as (server,ui,base):
        visit(ui,base+'/')
        ui.wait(lambda o:'Start directory greeting round' in o['text'],'new workflow operator option')
        controls=ui.observe()['controls']
        assert any(c['label']=='Open directory' for c in controls)
        assert any(c['label']=='Start continuous' and c['disabled'] for c in controls)
        assert 'original six' in ui.observe()['text']
        server.store.new_round({'kind':'intake','seed':0})
        visit(ui,base+'/')
        ui.wait(lambda o:any(c['label']=='Start continuous' and not c['disabled'] for c in o['controls']),'original training controls')
