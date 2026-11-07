"""Pre-change verification matrix for browser chat provenance/resume.

Metadata-only ingress / browser-chat plan: BROWSER_RESULT(untrusted=True)
derives canonical 'browser' without payload; requests/trusted statuses do not.
Privacy marker independence / parent contract: local_only cannot disable taint.
Shared gate identity / existing MCP contract: restore notes all journal sources
onto the existing Provenance, preserving MCP denied semantics and source order.
Resume privacy / browser-chat plan: only ordinary chat/episode turns/summary
restore; no browser request/result/page/authentication/controller state returns.
Discoverability / metadata-only journals: BROWSER_REQUEST counts in listing and
uses fixed Browser task title; it creates no restored browser conversation turn.

Commands: python -m pytest -q tests/test_browser_chat_provenance.py
          python -m pytest -q tests/test_launch_sessions.py tests/test_receipt.py
No model, external website, browser process or credential is used by this module.
"""
import json

import pytest

from ledger import sessions
from ledger.chat import Conversation
from ledger.executor import PolicyGate
from ledger.journal import Journal
from ledger.llm import FakeBackend
from ledger.taint import Provenance, external_sources


def metadata_result(**updates):
    return {'t':'BROWSER_RESULT','source':'browser','untrusted':True,
            'local_only':True,'status':'complete','tool_calls':4,**updates}


def write_journal(path,entries):
    with Journal(str(path)) as journal:
        for entry in entries:
            fields=dict(entry)
            journal.append(fields.pop('t'),**fields)
    assert Journal.verify_chain(str(path))==(True,None)
    return path


def conversation(provenance=None):
    def no_model(_):pytest.fail('Restore must not invoke a model')
    return Conversation(backend=FakeBackend(no_model),provenance=provenance)


def test_browser_metadata_ingress_has_fixed_source_without_payload():
    event=metadata_result()
    assert set(event)=={'t','source','untrusted','local_only','status','tool_calls'}
    assert external_sources(event)==['browser']
    assert external_sources(metadata_result(source='page-controlled-source',status='error'))==['browser']


@pytest.mark.parametrize('local_only',[False,None,True])
def test_local_only_privacy_flag_does_not_disable_ingress(local_only):
    assert external_sources(metadata_result(local_only=local_only))==['browser']


@pytest.mark.parametrize('event',[
    {'t':'BROWSER_REQUEST','local_only':True,'request_chars':40},
    {'t':'BROWSER_RESULT','untrusted':False,'local_only':True},
    {'t':'BROWSER_RESULT','local_only':True},
    {'t':'BROWSER_RESULT','untrusted':'true','local_only':True},
    {'t':'BROWSER_RESULT','untrusted':1,'local_only':True},
])
def test_requests_or_unmarked_results_do_not_claim_external_ingress(event):
    assert external_sources(event)==[]


def test_restore_preserves_shared_gate_identity_and_mcp_provenance(tmp_path):
    path=write_journal(tmp_path/'session.jsonl',[
        {'t':'CHAT_USER','text':'Explain the project'},
        {'t':'CHAT_ASSISTANT','text':'A normal public answer'},
        {'t':'MCP_RESULT','tool':'docs:read','denied':True},
        {'t':'MCP_RESULT','tool':'docs:read','denied':False,'chars':12},
        {'t':'BROWSER_REQUEST','local_only':True,'request_chars':31},
        metadata_result(),metadata_result(),
        {'t':'RESEARCH','sources':['https://docs.example.test']},
        {'t':'EXEC','action':'mcp.vendor.read'},
    ])
    provenance=Provenance(['already-in-scope']);conv=conversation(provenance)
    approvals=[]
    gate=PolicyGate(profile='autonomous',taint_probe=provenance,
                    approver=lambda action,risk: approvals.append((action,risk)) or True)
    assert sessions.restore(conv,path)==1
    assert conv.provenance is provenance and gate.taint_probe is provenance
    assert provenance.sources==['already-in-scope','mcp:docs:read','browser',
                                'https://docs.example.test','mcp:mcp.vendor.read']
    assert [(turn.role,turn.text) for turn in conv.turns]==[
        ('user','Explain the project'),('assistant','A normal public answer')]
    assert gate('ApplyPatch:after-resume','write') is True
    assert approvals==[('ApplyPatch:after-resume','write')]
    assert gate('InspectFile','read') is True
    assert len(approvals)==1
    sessions.restore(conv,path)
    assert provenance.sources.count('browser')==1


def test_browser_only_restore_initializes_provenance_without_turns_or_private_state(tmp_path):
    path=write_journal(tmp_path/'browser.jsonl',[
        {'t':'BROWSER_REQUEST','local_only':True,'request_chars':100},metadata_result()])
    conv=conversation()
    untouched={key:value for key,value in vars(conv).items() if key not in {'turns','summary','provenance'}}
    assert sessions.restore(conv,path)==0
    assert isinstance(conv.provenance,Provenance) and conv.provenance.sources==['browser']
    assert conv.turns==[] and conv.summary==''
    assert {key:value for key,value in vars(conv).items() if key not in {'turns','summary','provenance'}}==untouched
    stored=path.read_text(encoding='utf-8')
    assert 'page_text' not in stored and 'password' not in stored and 'cookie' not in stored


def test_unknown_browser_payload_fields_are_not_restored_into_main_context(tmp_path):
    # Defense against older/malformed journals: reading a result event does not
    # make arbitrary fields chat turns, a summary, credentials or browser state.
    sentinel='SYNTHETIC-BROWSER-PAYLOAD-DO-NOT-RESTORE'
    path=write_journal(tmp_path/'unexpected.jsonl',[
        {'t':'CHAT_USER','text':'ordinary first question'},
        {'t':'CHAT_ASSISTANT','text':'ordinary first answer'},
        {'t':'CHAT_SUMMARY','text':'ordinary summary','folded':2},
        {'t':'BROWSER_REQUEST','text':sentinel,'local_only':True},
        metadata_result(text=sentinel,summary=sentinel,page_text=sentinel,
                        browser_state={'cookies':sentinel},credentials={'password':sentinel}),
        {'t':'CHAT_USER','text':'ordinary next question'},
    ])
    conv=conversation()
    assert sessions.restore(conv,path)==1
    assert conv.provenance.sources==['browser']
    assert conv.summary=='ordinary summary'
    assert [(t.role,t.text) for t in conv.turns]==[('user','ordinary next question')]
    assert sentinel not in conv.render('Continue ordinary work')
    assert not hasattr(conv,'credentials') and not hasattr(conv,'browser_state')


def test_restore_keeps_existing_mcp_denial_and_inherited_source_rules(tmp_path):
    path=write_journal(tmp_path/'mcp.jsonl',[
        {'t':'HEADER','inherited_taint':['upstream']},
        {'t':'MCP_RESULT','tool':'denied:read','denied':True},
        {'t':'MCP_RESULT','tool':'error:read','denied':False,'chars':10},
        {'t':'EXEC','action':'PushBranch','risk':'network'},
    ])
    conv=conversation()
    sessions.restore(conv,path)
    assert conv.provenance.sources==['upstream','mcp:error:read']


@pytest.mark.parametrize('browser_first',[True,False])
def test_browser_requests_make_metadata_only_sessions_discoverable(tmp_path,monkeypatch,browser_first):
    home=tmp_path/'home';home.mkdir();project=tmp_path/'project';project.mkdir()
    monkeypatch.setattr('pathlib.Path.home',staticmethod(lambda:home))
    path=sessions.new_path(project)
    browser=[{'t':'BROWSER_REQUEST','local_only':True,'request_chars':72},metadata_result()]
    ordinary=[{'t':'CHAT_USER','text':'ordinary title'},
              {'t':'CHAT_ASSISTANT','text':'ordinary response'}]
    write_journal(path,browser if browser_first else ordinary+browser)
    listed=sessions.listing(project)
    assert len(listed)==1 and listed[0].path==path
    assert listed[0].title==('Browser task' if browser_first else 'ordinary title')
    assert listed[0].turns==(1 if browser_first else 2)
    assert sessions.find(project,None).path==path
    conv=conversation()
    assert sessions.restore(conv,path)==(0 if browser_first else 1)
    assert conv.provenance.sources==['browser']
