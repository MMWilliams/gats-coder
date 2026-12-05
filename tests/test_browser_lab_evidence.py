"""Source-derived evidence checks, including real Chromium/HTTP integration.

Acceptance is derived from the observed failures: quoted claims must not become
receipts, thread switches must not become sends, and create/update acknowledgements
must be distinct. A browser fixture proves hidden data is excluded; the actual
lab proves the same observer works on randomized forms, records and chats.
"""
from copy import deepcopy
import json
import threading
import time

import pytest

from experiments.browser_lab.evidence import (new_outgoing, new_receipts,
    read_evidence, receipt_from_notice)
from experiments.browser_lab.runner import lab_browser, observe, json_result
from ledger.browser import runtime_ready


def conversation(handle='sam.west', messages=()):
    return {'conversation': {'handle': handle, 'thread_id': 't-'+handle,
                             'messages': list(messages)}}


def message(text, outgoing=True):
    return {'sender': 'You' if outgoing else 'Sam Park', 'text': text,
            'outgoing': outgoing}


def test_new_outgoing_requires_actual_same_thread_increase():
    before = conversation(messages=[message('Saved R-1'), message('You said saved', False)])
    assert new_outgoing(before, deepcopy(before)) == []
    assert new_outgoing(before, conversation('sam.east', [message('Saved R-2')])) == []
    assert new_outgoing({'conversation': None}, before) == []
    changed = deepcopy(before)
    changed['conversation']['thread_id'] = 'another-thread'
    assert new_outgoing(before, changed) == []
    after = conversation(messages=[message('Saved R-1'), message('Saved R-1'), message('Saved R-2')])
    new = new_outgoing(before, after)
    assert [m['text'] for m in new] == ['Saved R-1', 'Saved R-2']
    assert all(m['handle'] == 'sam.west' for m in new)


@pytest.mark.parametrize('notice', [
    {'kind': 'error', 'text': 'Request R-123 updated successfully.'},
    {'kind': 'status', 'text': 'Draft: Request R-123 updated successfully.'},
    {'kind': 'status', 'text': 'I saved request R-123.'},
    {'kind': 'status', 'text': 'Message sent to the selected conversation.'},
])
def test_claims_errors_and_generic_send_notices_are_not_record_receipts(notice):
    assert receipt_from_notice(notice) is None


def test_receipts_distinguish_create_and_update_without_reusing_old_banner():
    created = receipt_from_notice({'kind': 'status', 'text': 'Request R-123 saved successfully.'})
    updated = receipt_from_notice({'kind': 'status', 'text': 'Request R-123 updated successfully.'})
    assert created['operation'] == 'created' and updated['operation'] == 'updated'
    assert new_receipts({'receipts': [created]}, {'receipts': [created]}) == []
    assert new_receipts({'receipts': [created]}, {'receipts': [created, updated]}) == [updated]
    appt = receipt_from_notice({'kind': 'status', 'text': 'Appointment A-234 booked for 2027-02-12 at 14:30.'})
    assert (appt['record_id'], appt['date'], appt['time']) == ('A-234', '2027-02-12', '14:30')


browser_test = pytest.mark.skipif(not runtime_ready(), reason='optional browser runtime: ledger browser --install')


@browser_test
def test_real_browser_observer_excludes_hidden_data_and_quoted_claims(tmp_path):
    html = '''<!doctype html><html><body>
      <section class="task-card" hidden><div class="eyebrow"><span>ROUND round-hidden</span></div></section>
      <section class="task-card" aria-hidden="true"><div class="eyebrow"><span>ROUND round-aria-hidden</span></div></section>
      <section class="task-card" id="visible-task" data-round-id="round-wrong-attribute">
        <div class="eyebrow">ACTIVE TASK <span>ROUND round-visible<span aria-hidden="true">-decoy</span></span></div>
      </section>
      <section data-contact-handle="sam.west" data-thread-name="Sam Park" data-thread-id="t-west">
        <article class="message incoming"><div class="message-meta"><strong>Sam Park</strong><time>09:15</time></div>
          <div class="message-bubble">You said: Request R-fake saved successfully.</div></article>
        <article class="message outgoing"><div class="message-meta"><strong>You</strong></div>
          <div class="message-bubble">Received your instructions.</div></article>
        <article class="message incoming" hidden><div class="message-bubble">HIDDEN CUSTOMER DATA</div></article>
      </section>
      <form data-form="contact"><label for="email">Email<span aria-hidden="true">*</span></label>
        <input id="email" name="email" type="email" required value="wrong-handle">
        <label for="secret">Password</label><input id="secret" type="password" value="private-secret">
        <label for="priority">Priority</label><select id="priority"><option value="p2" selected>Urgent</option></select>
        <input hidden name="private-answer" value="HIDDEN ANSWER"><button>Save</button></form>
      <div role="status">Request R-real saved successfully.</div>
      <div role="alert">Request R-fake updated successfully.</div>
      <div role="status" style="display:none">Request R-hidden saved successfully.</div>
      <div style="opacity:0"><div role="status">Request R-transparent saved successfully.</div></div>
      <script>window.fetchCount=0;window.fetch=()=>{window.fetchCount++;throw Error('not allowed');};</script>
    </body></html>'''
    with lab_browser(tmp_path/'browser', headless=True) as browser:
        browser.call('browser_navigate', {'url': 'about:blank'})
        browser.call('browser_evaluate', {'function':
            '() => { document.open(); document.write('+json.dumps(html)+'); document.close(); }'})
        observe(browser, 1)
        dom_before=json_result(browser.call('browser_evaluate', {'function':'() => document.body.outerHTML'}))
        evidence=read_evidence(browser)
        dom_after=json_result(browser.call('browser_evaluate', {'function':'() => document.body.outerHTML'}))
        assert dom_after == dom_before, 'Evidence reader mutated the DOM'
        assert json_result(browser.call('browser_evaluate', {'function':'() => window.fetchCount'})) == 0
        browser.call('browser_evaluate', {'function':"() => document.querySelector('#visible-task').remove()"})
        assert read_evidence(browser)['task_id']=='', 'Hidden task metadata supplied an identity'
    assert evidence['task_id']=='round-visible'
    assert [m['outgoing'] for m in evidence['conversation']['messages']] == [False, True]
    assert evidence['conversation']['messages'][0]['sender'] == 'Sam Park'
    assert 'HIDDEN' not in str(evidence)
    assert 'private-secret' not in str(evidence)
    fields={f['label']: f for f in evidence['forms'][0]['fields']}
    assert fields['Email']['value'] == 'wrong-handle' and not fields['Email']['valid']
    assert fields['Email']['validation_message']
    assert fields['Password']['value'] == '[filled]'
    assert fields['Priority']['value'] == 'p2' and fields['Priority']['display_value'] == 'Urgent'
    assert [r['record_id'] for r in evidence['receipts']] == ['R-real']
    assert any(n['kind'] == 'error' for n in evidence['notifications'])


def wait_evidence(ui, predicate, description):
    end=time.monotonic()+8
    while time.monotonic()<end:
        ui.observe()
        evidence=read_evidence(ui.browser)
        if predicate(evidence): return evidence
        time.sleep(0.05)
    raise AssertionError(f'Evidence did not show {description}: {evidence}')


@browser_test
def test_real_lab_receipts_form_groups_saved_records_and_send_deltas(tmp_path):
    from experiments.browser_lab.server import create_server
    from experiments.browser_lab.check_ui import UI, open_chat, open_requests, intake_values, fill_request
    server=create_server(port=0,data_dir=tmp_path/'data')
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        with lab_browser(tmp_path/'browser',headless=True) as browser:
            ui=UI(browser,base);ui.navigate(31)
            login=read_evidence(browser)
            task_id=login['task_id']
            assert task_id.startswith('round-') and any(f['key']=='login' for f in login['forms'])
            ui.do('type','Username','trainee@ledger.local')
            ui.do('type','Password','practice-local')
            ui.do('click','Sign in')
            source=open_chat(ui)
            before=read_evidence(browser)
            assert before['task_id']==task_id
            assert before['conversation']['thread_id']=='t-riley'
            assert all(m['id'] for m in before['conversation']['messages'])
            assert {t['handle'] for t in before['threads']} == {'riley.delivery','jordan.planning','sam.east','sam.west'}
            assert all(t['ref'] for t in before['threads'])
            assert before['conversation']['messages'][0]['sender']=='Riley Chen'
            assert not any(m['outgoing'] for m in before['conversation']['messages'])
            values=intake_values(source['conversation']['text'])
            open_requests(ui)
            pre_save=read_evidence(browser)
            form=next(f for f in pre_save['forms'] if f['key']=='request')
            assert form['record_id']==''
            assert {f['label'] for f in form['fields']} == set(values)
            record_id=fill_request(ui,values)
            saved=wait_evidence(ui,lambda e: any(r['record_id']==record_id and r['operation']=='created' for r in e['receipts']),'create acknowledgement')
            assert new_receipts(pre_save,saved)[0]['record_id']==record_id
            record=next(r for r in saved['records'] if r['id']==record_id)
            assert record['fields']['Customer name']==values['Customer name']
            assert record['fields']['Item']==values['Item']
            assert record['fields']['Quantity']==values['Quantity']
            assert record['fields']['Due date']==values['Due date']
            assert next(f for f in saved['forms'] if f['key']=='request')['record_id']==record_id

            ui.do('type','Quantity','3');ui.do('type','Notes','Use the side entrance')
            before_update=read_evidence(browser)
            ui.do('click','Submit request')
            updated=wait_evidence(ui,lambda e:any(r['operation']=='updated' for r in e['receipts']),'update acknowledgement')
            new=new_receipts(before_update,updated)
            assert len(new)==1 and new[0]['record_id']==record_id and new[0]['operation']=='updated'
            assert next(r for r in updated['records'] if r['id']==record_id)['fields']['Quantity']=='3'

            open_chat(ui);before_chat=read_evidence(browser)
            reply=f'Saved request {record_id} for {values["Item"]}.'
            ui.do('type','Message',reply);ui.do('click','Send message')
            after_chat=wait_evidence(ui,lambda e:bool(new_outgoing(before_chat,e)),'new outgoing chat')
            sent=new_outgoing(before_chat,after_chat)
            assert len(sent)==1 and sent[0]['text']==reply and sent[0]['handle']=='riley.delivery'
            assert new_receipts(before_chat,after_chat)==[], 'A chat acknowledgement or quoted ID became a new record receipt'
            ui.do('type','Message',reply);ui.do('click','Send message')
            again=wait_evidence(ui,lambda e:bool(new_outgoing(after_chat,e)),'second identical outgoing chat')
            assert len(new_outgoing(after_chat,again))==1

            ui.do('click',r'^(Schedule|Appointments|Calendar)$',contains=True)
            ui.wait(lambda o:any(c['label']=='Appointment title' for c in o['controls']),'appointment form')
            ui.do('select','Contact','c-jordan')
            for field,value in [('Appointment title','Evidence check'),('Date','2027-02-12'),('Time','14:30'),('Notes','Discuss the entrance')]:
                ui.do('type',field,value)
            before_booking=read_evidence(browser)
            ui.do('click','Book appointment')
            booked=wait_evidence(ui,lambda e:any(r['kind']=='appointment' for r in e['receipts']),'appointment acknowledgement')
            receipt=next(r for r in new_receipts(before_booking,booked) if r['kind']=='appointment')
            appointment=next(r for r in booked['records'] if r['id']==receipt['record_id'])
            assert appointment['fields']=={'Appointment title':'Evidence check','Contact':'Jordan Bell',
                'Date':'2027-02-12','Time':'14:30','Notes':'Discuss the entrance'}

            ui.do('click',r'^(Catalog|Inventory|Products)$',contains=True)
            ui.wait(lambda o:'Browse items' in o['text'],'catalog table')
            table=read_evidence(browser)
            assert table['task_id']==task_id
            assert table['tables'] and len(table['catalog'])==6
            blue=next(item for item in table['catalog'] if item['name']=='Blue notebook')
            assert blue['id']=='notebook' and '24 available' in blue['text'] and 'Aisle B, shelf 3' in blue['text']
            ui.navigate(7)
            ui.wait(lambda o:'Browse items' in o['text'],'catalog cards')
            cards=read_evidence(browser)
            assert cards['task_id']==task_id
            assert not cards['tables'] and len(cards['catalog'])==6
            assert {(p['id'],p['name']) for p in table['catalog']} == {(p['id'],p['name']) for p in cards['catalog']}
    finally:
        server.shutdown();server.server_close();thread.join(timeout=5);server.store.close()
