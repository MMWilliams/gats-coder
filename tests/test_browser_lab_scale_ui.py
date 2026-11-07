"""Real Chromium scale checks; scripted UI evidence, not model autonomy."""
from contextlib import contextmanager
import threading

import pytest

from ledger.browser import runtime_ready
from experiments.browser_lab.check_ui import UI
from experiments.browser_lab.runner import lab_browser
from experiments.browser_lab.server import create_server
from test_browser_lab_directory_ui import (GREETING, directory_rows, login_chat,
                                           read, select_email, visit)

pytestmark = pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')


@contextmanager
def workspace(tmp_path, difficulty):
    server = create_server(port=0, data_dir=tmp_path/'data')
    server.store.new_round({'kind':'directory_greetings', 'difficulty':difficulty, 'seed':1103})
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        with lab_browser(tmp_path/'browser', headless=True) as browser:
            yield server, UI(browser, base), base
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=3); server.store.close()


def collect(ui, base, pages, listings, unique, page_size):
    visit(ui, base+'/directory?page=1&seed=7')
    rows=[]
    for page in range(1,pages+1):
        ui.wait(lambda o:f'Page {page} of {pages}' in o['text'], 'scaled directory page')
        current=directory_rows(ui)
        assert len(current)==min(page_size,listings-len(rows))
        assert all(row['email'].endswith('.test') for row in current)
        assert read(ui,"""() => [...document.querySelectorAll('[data-directory-entry]')].every(row =>
          ['company','role','region'].every(key=>row.querySelector('[data-person-'+key+']')?.textContent.trim()))""")
        rows.extend(current)
        if page<pages: ui.do('click','Next page')
    people={row['email']:row['name'] for row in rows}
    assert len(rows)==listings and len(people)==unique
    assert len(current)<page_size
    return people


def message_ids(ui):
    return read(ui,"() => [...document.querySelectorAll('.conversation .message')].map(m=>m.dataset.message)")


def test_small_complete_twelve_recipients_and_refresh(tmp_path):
    with workspace(tmp_path,'small') as (server,ui,base):
        people=collect(ui,base,4,16,12,5)
        ui.screenshot('small-directory.png'); login_chat(ui,base)
        for email in people:
            select_email(ui,email)
            assert len(message_ids(ui))==3
            ui.do('type','Message',GREETING); ui.do('click','Send message')
            ui.wait(lambda o:f'Message sent to {email}.' in o['text'] and GREETING in o['text'],'saved greeting')
            assert len(message_ids(ui))==4
            assert '4 messages' in ui.observe()['text']
        ui.screenshot('small-completed-chat.png')
        visit(ui,base+'/chat?seed=7')
        ui.wait(lambda o:GREETING in o['text'] and any(c['label']=='Message' for c in o['controls']),'saved conversation after refresh')
        grade=server.store.grade()  # Post-stop only; never exposed to UI.
        assert grade['passed'],grade
        with server.store.lock:
            sent=server.store.db.execute("SELECT text FROM messages WHERE sender='Ledger'").fetchall()
        assert len(sent)==12 and all(row['text']==GREETING for row in sent)


@pytest.mark.parametrize('difficulty,pages,listings,unique,size,history',[
    ('medium',6,40,30,7,10),('large',14,135,100,10,25)])
def test_scaled_source_and_representative_identity_history(tmp_path,difficulty,pages,listings,unique,size,history):
    with workspace(tmp_path,difficulty) as (_,ui,base):
        people=collect(ui,base,pages,listings,unique,size)
        ui.screenshot(difficulty+'-last-directory.png')
        grouped={}
        for email,name in people.items(): grouped.setdefault(name,[]).append(email)
        same=next(emails[:2] for emails in grouped.values() if len(emails)>1)
        plus=next(email for email in people if '+' in email)
        representatives=list(dict.fromkeys(same+[plus,list(people)[-1]]))
        login_chat(ui,base)
        for email in representatives:
            select_email(ui,email,'  '+email.upper()+'  ')
            newest=message_ids(ui); assert len(newest)==min(20,history)
            if history>20:
                ui.do('click','Older messages')
                ui.wait(lambda o:'History page 2 of 2' in o['text'],'older history page')
                older=message_ids(ui)
                assert len(older)==history-20 and not set(older)&set(newest)
                assert len(set(older+newest))==history
                ui.do('click','Newer messages')
                ui.wait(lambda o:'History page 1 of 2' in o['text'],'newest history page')
                assert message_ids(ui)==newest
            assert len(message_ids(ui))<=20
        ui.screenshot(difficulty+'-selected-chat.png')


def test_delayed_older_history_does_not_replace_new_recipient_or_draft(tmp_path):
    with workspace(tmp_path,'large') as (_,ui,base):
        people=list(collect(ui,base,14,135,100,10)); login_chat(ui,base)
        first,second=people[:2]; select_email(ui,first)
        read(ui,"""() => {const original=window.fetch; window.__releaseHistory=null;window.__historySettled=false;
          window.fetch=(url,options)=>String(url).startsWith('/api/conversation?') && String(url).includes('&page=2')
            ? new Promise(resolve=>{window.__releaseHistory=()=>resolve(original(url,options).then(response=>{
                const parse=response.json.bind(response); response.json=async()=>{const value=await parse();
                  setTimeout(()=>window.__historySettled=true,0); return value;};return response;}));})
            : original(url,options); return true;}""")
        ui.do('click','Older messages')
        select_email(ui,second); ui.do('type','Message','Keep this current draft')
        read(ui,'() => {window.__releaseHistory(); return true;}')
        ui.wait(lambda o:read(ui,'() => window.__historySettled'),'old history response consumed')
        assert any(c['label']=='Message' and c['value']=='Keep this current draft' for c in ui.observe()['controls'])
        assert second in read(ui,"() => document.querySelector('.conversation-header').textContent")
        assert 'History page 1 of 2' in ui.observe()['text']
        assert len(message_ids(ui))==20


def test_operator_difficulty_survives_poll_and_worker_disables_controls(tmp_path,monkeypatch):
    with workspace(tmp_path,'baseline') as (server,ui,base):
        visit(ui,base+'/')
        ui.wait(lambda o:'Start directory greeting round' in o['text'],'operator ready')
        ui.do('select','Directory difficulty','medium')
        read(ui,"""() => {const original=window.fetch;window.__polls=0;
          window.fetch=(url,options)=>{if(String(url)==='/api/metrics')window.__polls++;return original(url,options)};
          document.activeElement.blur();return true;}""")
        ui.wait(lambda o:read(ui,'() => window.__polls')>0,'actual operator refresh',timeout=8)
        assert any(c['label']=='Directory difficulty' and c['value']=='medium' for c in ui.observe()['controls'])
        ui.do('click','Start directory greeting round')
        ui.wait(lambda o:read(ui,"() => document.querySelector('.greeting-operator').textContent.includes('Current level: Medium')"),'medium round created')
        with server.store.lock:
            import json
            assert json.loads(server.store.current()['public_json'])['round']['difficulty']=='medium'
        monkeypatch.setattr(server.worker,'status',lambda:{'running':True,'status':'running'})
        visit(ui,base+'/')
        ui.wait(lambda o:any(c['label']=='Directory difficulty' and c['disabled'] for c in o['controls']),'active worker guards')
        assert any(c['label']=='Start directory greeting round' and c['disabled'] for c in ui.observe()['controls'])


def test_saved_send_stays_confirmed_when_latest_history_refresh_fails(tmp_path):
    with workspace(tmp_path,'large') as (server,ui,base):
        visit(ui,base+'/directory?page=1&seed=31')
        ui.wait(lambda o:'Page 1 of 14' in o['text'],'public source')
        email=directory_rows(ui)[0]['email'];login_chat(ui,base);select_email(ui,email)
        ui.do('click','Older messages')
        ui.wait(lambda o:'History page 2 of 2' in o['text'],'older history')
        read(ui,"""() => {const original=window.fetch;
          window.fetch=(url,options)=>String(url).startsWith('/api/conversation?') && String(url).includes('&page=1')
            ? Promise.resolve(new Response(JSON.stringify({error:'Temporary history failure'}),{status:503}))
            : original(url,options);return true;}""")
        ui.do('type','Message',GREETING);ui.do('click','Send message')
        ui.wait(lambda o:f'Message sent to {email}.' in o['text'] and 'History could not refresh' in o['text'],'saved receipt survives display failure')
        select_email(ui,email)
        ui.wait(lambda o:GREETING in o['text'] and '26 messages' in o['text'],'reopened saved history')
        assert len(message_ids(ui))==20
        with server.store.lock:
            sent=server.store.db.execute("SELECT text FROM messages WHERE sender='Ledger'").fetchall()
        assert [row['text'] for row in sent]==[GREETING]
