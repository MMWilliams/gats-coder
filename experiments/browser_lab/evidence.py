"""Rendered UI evidence for action verification; never reads application APIs.

This observer reports what is present, not what a task should contain. The
existing runner observer should run first to attach current control references.
Receipts are evidence of a UI acknowledgement, not independent server grading.
"""
from __future__ import annotations

from collections import Counter
import re

from experiments.browser_lab.runner import json_result


EVIDENCE_JS = r"""() => {
  const visible = el => {
    if (!el || !el.getClientRects().length || el.closest('[hidden],[aria-hidden="true"]')) return false;
    for (let p=el; p && p.nodeType===1; p=p.parentElement) {
      const style=getComputedStyle(p);
      if(style.display==='none' || style.visibility==='hidden' || style.visibility==='collapse' || style.opacity==='0') return false;
    }
    return true;
  };
  const text = el => el && visible(el) ? el.innerText.trim() : '';
  const labelText = el => {
    if(!el) return '';
    const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
    const pieces=[];
    while(walker.nextNode()) if(visible(walker.currentNode.parentElement)) pieces.push(walker.currentNode.textContent);
    return pieces.join(' ').replace(/\s+/g,' ').trim();
  };
  const label = el => el.getAttribute('aria-label') ||
    [...(el.labels||[])].map(labelText).filter(Boolean).join(' ') ||
    text(el) || el.placeholder || el.getAttribute('title') || el.name || el.type || '';
  const control = el => ({ref:el.getAttribute('data-ledger-ref'),name:el.name||'',
    label:label(el),tag:el.tagName.toLowerCase(),type:el.type||'',
    value:el.type==='password'?(el.value?'[filled]':''):el.value||'',
    display_value:el.tagName==='SELECT'?[...el.selectedOptions].map(o=>o.text).join(', '):
      el.type==='password'?(el.value?'[filled]':''):el.value||'',
    required:!!el.required,disabled:!!el.disabled,
    ...(el.validity?{valid:el.validity.valid,validation_message:el.validationMessage}:{}),
    ...(el.tagName==='SELECT'?{options:[...el.options].map(o=>({value:o.value,label:o.text,disabled:o.disabled}))}:{})});
  const items = (root,selector) => [...root.querySelectorAll(selector)].filter(visible);
  const taskIds = [...new Set(items(document,'.task-card .eyebrow span')
    .map(el=>labelText(el).match(/^ROUND\s+([A-Za-z0-9][A-Za-z0-9._:-]*)$/i)?.[1]).filter(Boolean))];
  const task_id = taskIds.length===1 ? taskIds[0] : '';
  const details = root => items(root,'dl').flatMap(dl=>[...dl.children]
    .filter(el=>el.tagName==='DT'&&visible(el)).map(dt=>({label:text(dt),value:
      dt.nextElementSibling?.tagName==='DD'?text(dt.nextElementSibling):''})));
  const active=items(document,'[data-contact-handle]')[0];
  const conversation=active?{
    handle:active.dataset.contactHandle,name:active.dataset.threadName||'',
    thread_id:active.dataset.threadId||'',
    messages:items(active,'.message').map((el,index)=>({index,id:el.dataset.message||'',
      sender:text(el.querySelector('.message-meta strong')),
      outgoing:el.classList.contains('outgoing') && text(el.querySelector('.message-meta strong'))==='You',
      text:text(el.querySelector('.message-bubble')),
      at:text(el.querySelector('time'))}))
  }:null;
  const threads=items(document,'.thread-item').map(el=>({
    name:text(el.querySelector('.thread-summary strong')),
    handle:text(el.querySelector('.thread-summary small')),
    ref:el.getAttribute('data-ledger-ref')}));
  const forms=items(document,'form').map((form,index)=>{
    const panel=form.closest('section,article,[role="dialog"]')||form;
    const recordSelector=items(panel,'select').find(el=>label(el)==='Request ID');
    return {key:form.getAttribute('data-form')||form.id||'form-'+index,
      heading:text(panel.querySelector('h1,h2,h3')),
      record_id:recordSelector?.value||'',
      fields:items(form,'input,select,textarea').filter(el=>el.type!=='hidden').map(control),
      buttons:items(form,'button,input[type="submit"],input[type="button"]').map(control)};
  });
  const notifications=items(document,'[role="status"],[role="alert"]')
    .filter(el=>!el.closest('.message'))
    .map(el=>({kind:el.getAttribute('role')==='alert'?'error':'status',text:text(el)}))
    .filter(n=>n.text);
  const records=items(document,'.request-record,.appointment-record').map(el=>{
    const kind=el.classList.contains('request-record')?'request':'appointment';
    const fields={};
    if(kind==='request') {
      fields['Customer name']=text(el.querySelector('h3'));
      fields['Status']=text(el.querySelector('.badge'));
      const product=el.querySelector(':scope > p');
      fields['Quantity']=text(product?.querySelector('span')).replace(/^[×x]\s*/,'');
      fields['Item']=product?[...product.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim():'';
      for(const pair of details(el)) fields[pair.label==='Due'?'Due date':pair.label]=pair.value;
    } else {
      fields['Appointment title']=text(el.querySelector('h3'));
      fields['Contact']=text(el.querySelector('small'));
      const dateTime=text(el.querySelector('h3 + p')).match(/^(\d{4}-\d{2}-\d{2})\s*[·•]\s*(\d{2}:\d{2})$/);
      if(dateTime) {fields['Date']=dateTime[1];fields['Time']=dateTime[2];}
      fields['Notes']=text(el.querySelector('.appointment-notes'));
    }
    return {kind,id:text(el.querySelector('.record-id')),heading:text(el.querySelector('h3')),
      text:text(el),details:details(el),fields};
  });
  const contacts=items(document,'.contact-card').map(el=>({
    name:text(el.querySelector('h3')),
    handle:text(el.querySelector('.contact-heading div > span')),
    text:text(el),details:details(el)}));
  const catalog=items(document,'.product-card').map(el=>({
    name:text(el.querySelector('h3')),
    id:text(el.querySelector('.product-kicker span:last-child')),
    text:text(el)}));
  for(const row of items(document,'.catalog-panel table tbody tr')) {
    const first=row.querySelector('td');
    catalog.push({name:text(first?.querySelector('strong')),
      id:text(first?.querySelector('small')),text:text(row)});
  }
  const tables=items(document,'table').map(table=>({
    headers:items(table,'thead th').map(text),
    rows:items(table,'tbody tr').map(row=>items(row,'td,th').map(text))}));
  const dialogs=items(document,'dialog,[role="dialog"]').map(el=>({
    name:el.getAttribute('aria-label')||text(el.querySelector('h1,h2,h3')),
    text:text(el),details:details(el)}));
  return {url:location.href,task_id,conversation,threads,forms,notifications,records,contacts,catalog,tables,dialogs};
}"""


def receipt_from_notice(notice):
    """Recognize acknowledgements only from rendered status regions, not chat."""
    if notice.get('kind') != 'status':
        return None
    text = notice.get('text', '')
    request = re.fullmatch(r'Request (\S+) (saved|updated) successfully\.', text)
    if request:
        return {'kind': 'request', 'operation': 'created' if request[2] == 'saved' else 'updated',
                'record_id': request[1], 'text': text}
    appointment = re.fullmatch(r'Appointment (\S+) booked for (\d{4}-\d{2}-\d{2}) at (\d{2}:\d{2})\.', text)
    if appointment:
        return {'kind': 'appointment', 'operation': 'created', 'record_id': appointment[1],
                'date': appointment[2], 'time': appointment[3], 'text': text}
    return None


def read_evidence(browser):
    evidence = json_result(browser.call('browser_evaluate', {'function': EVIDENCE_JS}))
    evidence['receipts'] = []
    seen = set()
    for notice in evidence['notifications']:
        receipt = receipt_from_notice(notice)
        if receipt and receipt['text'] not in seen:
            evidence['receipts'].append(receipt)
            seen.add(receipt['text'])
    return evidence


def new_outgoing(before, after):
    """Return newly rendered outgoing messages in the same observed thread.

    Counts repeated identical text correctly. A thread switch or disappearing
    transcript is never treated as proof of sending a message.
    """
    old, new = before.get('conversation'), after.get('conversation')
    if not old or not new or old.get('handle') != new.get('handle'):
        return []
    if old.get('thread_id') and new.get('thread_id') and old['thread_id'] != new['thread_id']:
        return []
    counts = Counter((m.get('sender'), m.get('text')) for m in old.get('messages', []) if m.get('outgoing'))
    result = []
    for message in new.get('messages', []):
        if not message.get('outgoing'):
            continue
        key = (message.get('sender'), message.get('text'))
        if counts[key]:
            counts[key] -= 1
        else:
            result.append({'handle': new['handle'], 'thread_id': new.get('thread_id', ''), **message})
    return result


def new_receipts(before, after):
    """New acknowledgement text only; an unchanged old banner is not a write.

    Repeating the exact same update while its receipt remains visible cannot
    be distinguished here; report no new receipt rather than invent success.
    """
    old = {(r['kind'], r['operation'], r['record_id'], r['text']) for r in before.get('receipts', [])}
    return [r for r in after.get('receipts', [])
            if (r['kind'], r['operation'], r['record_id'], r['text']) not in old]
