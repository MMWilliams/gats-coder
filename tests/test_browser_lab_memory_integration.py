"""Rendered-message to persistent-memory acceptance, without a model or grader.

The expected values below belong to a separate synthetic HTTP fixture. Chromium
reads the pages through the production evidence observer; only those observed
messages enter MemoryStore. Queries use different wording with overlapping
field terms, so these checks establish scoped retrieval, not LLM understanding.
"""
from contextlib import contextmanager
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from urllib.parse import urlsplit

import pytest

from experiments.browser_lab.evidence import read_evidence
from experiments.browser_lab.memory import MemoryStore
from experiments.browser_lab.runner import lab_browser
from ledger.browser import runtime_ready


pytestmark = pytest.mark.skipif(not runtime_ready(), reason='optional browser runtime: ledger browser --install')
HANDLE = 'sam.west'
OLD_TASK = 'round-returning-001'
CURRENT_TASK = 'round-returning-002'
OLD_ADDRESS = "14 Cedar Lane, O'Brien Court"
CURRENT_ADDRESS = '7 Rue Étoile, arrière entrée'


def chat_page(task_id, messages, handle=HANDLE):
    articles=[]
    for message_id,text,outgoing in messages:
        articles.append(
            f'<article class="message {"outgoing" if outgoing else "incoming"}" data-message="{escape(message_id)}">'
            f'<div class="message-meta"><strong>{"You" if outgoing else "Sam Park"}</strong><time>09:15</time></div>'
            f'<div class="message-bubble">{escape(text)}</div></article>')
    return (
        '<!doctype html><meta charset="utf-8"><title>Independent conversation fixture</title>'
        '<section class="task-card"><div class="eyebrow">ACTIVE TASK '
        f'<span>ROUND {escape(task_id)}</span></div></section>'
        f'<section data-contact-handle="{escape(handle)}" data-thread-name="Sam Park" data-thread-id="t-{escape(handle)}">'
        f'<h2>Sam Park</h2><p>{escape(handle)}</p>{"".join(articles)}</section>'
        '<section hidden data-contact-handle="sam.hidden"><p>Hidden private decoy.</p></section>')


@contextmanager
def website(pages):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            content=pages.get(urlsplit(self.path).path)
            payload=(content or 'Missing fixture page').encode('utf-8')
            self.send_response(200 if content else 404)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(payload)))
            self.end_headers();self.wfile.write(payload)

        def log_message(self,*args):
            pass

    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown();server.server_close();thread.join(timeout=5)


def capture_into_memory(browser,memory,url):
    browser.call('browser_navigate',{'url':url})
    evidence=read_evidence(browser)
    location=urlsplit(evidence['url'])
    site=f'{location.scheme}://{location.netloc}'
    conversation=evidence['conversation']
    incoming=[]
    for message in conversation['messages']:
        args=(site,evidence['task_id'],conversation['handle'],message['id'],message['text'])
        kwargs={'sender':message['sender'],'position':message['index'],'outgoing':message['outgoing']}
        if message['outgoing']:
            with pytest.raises(ValueError,match='incoming'):
                memory.observe_message(*args,**kwargs)
        else:
            incoming.append(memory.observe_message(*args,**kwargs))
    return evidence,incoming


def remember_address(memory,source,address,**kwargs):
    return memory.remember(source['site'],source['task_id'],source['handle'],
                           'Delivery address',address,source['id'],source['text'],**kwargs)


def test_rendered_returning_customer_survives_restart_without_site_task_or_handle_leakage(tmp_path):
    old_quote=f'For my first parcel, the delivery address is {OLD_ADDRESS}.'
    current_quote=f'This new order must go to {CURRENT_ADDRESS}. This replaces the address used last time.'
    pages={
        '/old':chat_page(OLD_TASK,[('m1',old_quote,False)]),
        '/current':chat_page(CURRENT_TASK,[('m1',current_quote,False),
            ('m2','I already saved a different address: Fabricated agent address.',True)]),
        '/other-customer':chat_page(CURRENT_TASK,[('m1','Delivery address: East customer dock.',False)],'sam.east'),
    }
    other_pages={'/current':chat_page(CURRENT_TASK,[('m1','Delivery address: Other website dock.',False)])}
    path=tmp_path/'observed-memory.sqlite3'
    memory=MemoryStore(path)
    with website(pages) as site, website(other_pages) as other_site:
        with lab_browser(tmp_path/'browser',headless=True) as browser:
            old_evidence,old_sources=capture_into_memory(browser,memory,site+'/old')
            old=remember_address(memory,old_sources[0],OLD_ADDRESS)
            assert old_evidence['task_id']==OLD_TASK
            # A new round does not silently inherit a previous order's address.
            assert MemoryStore(path).retrieve(site,HANDLE,task_id=CURRENT_TASK)['facts']==[]
            current_evidence,current_sources=capture_into_memory(browser,memory,site+'/current')
            current=remember_address(memory,current_sources[0],CURRENT_ADDRESS)
            assert current_evidence['task_id']==CURRENT_TASK and len(current_sources)==1
            _,east=capture_into_memory(browser,memory,site+'/other-customer')
            remember_address(memory,east[0],'East customer dock')
            _,foreign=capture_into_memory(browser,memory,other_site+'/current')
            remember_address(memory,foreign[0],'Other website dock')

        reopened=MemoryStore(path)
        result=reopened.retrieve(site,HANDLE,task_id=CURRENT_TASK,
            query='Which delivery address should I use for the parcel?',limit=1)
        assert [(f['id'],f['value'],f['status']) for f in result['facts']]==[(current['id'],CURRENT_ADDRESS,'active')]
        saved=reopened.get_source(current_sources[0]['id'],site=site,handle=HANDLE,task_id=CURRENT_TASK)
        assert saved['text']==current_quote and saved['message_id']=='m1'
        assert (saved['site'],saved['task_id'],saved['handle'])==(site,CURRENT_TASK,HANDLE)
        assert result['facts'][0]['source_quote']==current_quote
        assert result['facts'][0]['source_id']==saved['id']
        assert result['conflicts']==[]
        assert all(decoy not in str(result) for decoy in (OLD_ADDRESS,'East customer dock','Other website dock'))
        assert all(s['site']==site and s['task_id']==CURRENT_TASK and s['handle']==HANDLE for s in result['sources'])
        assert 'Fabricated agent address' not in str(reopened.retrieve(site,HANDLE,task_id=CURRENT_TASK))
        history=reopened.retrieve(site,HANDLE,task_id=OLD_TASK,query='Where was the prior delivery address?')
        assert [(f['id'],f['value']) for f in history['facts']]==[(old['id'],OLD_ADDRESS)]
        assert history['facts'][0]['source_quote']==old_quote
        assert reopened.retrieve(site,'Sam Park',task_id=CURRENT_TASK)['facts']==[]


def test_rendered_correction_remains_current_after_restart_and_old_page_reobservation(tmp_path):
    initial=('original','Delivery address: West gate.',False)
    correction=('correction','Correction: the delivery address is North gate.',False)
    pages={'/old':chat_page(CURRENT_TASK,[initial]),
           '/corrected':chat_page(CURRENT_TASK,[initial,correction,
               ('agent-claim','Actually I changed it back to West gate.',True)])}
    path=tmp_path/'correction-memory.sqlite3'
    memory=MemoryStore(path)
    with website(pages) as site, lab_browser(tmp_path/'browser',headless=True) as browser:
        _,sources=capture_into_memory(browser,memory,site+'/old')
        original_source=sources[0]
        old=remember_address(memory,original_source,'West gate')
        _,sources=capture_into_memory(browser,memory,site+'/corrected')
        corrected_source=next(source for source in sources if source['message_id']=='correction')
        current=remember_address(memory,corrected_source,'North gate',supersedes=old['id'])
        reopened=MemoryStore(path)
        _,reread=capture_into_memory(browser,reopened,site+'/old')
        assert reread==[original_source], 'A later page visit changed the original source chronology'
        with pytest.raises(ValueError,match='newer'):
            remember_address(reopened,reread[0],'West gate',supersedes=current['id'])
        result=MemoryStore(path).retrieve(site,HANDLE,task_id=CURRENT_TASK,query='Current delivery address')
        active=[fact for fact in result['facts'] if fact['status']=='active']
        assert [(fact['id'],fact['value']) for fact in active]==[(current['id'],'North gate')]
        assert next(fact for fact in result['facts'] if fact['id']==old['id'])['status']=='superseded'
        assert active[0]['source_quote']==correction[1] and active[0]['source_id']==corrected_source['id']
        assert result['conflicts']==[]
        assert all(source['message_id']!='agent-claim' for source in result['sources'])
