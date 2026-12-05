"""A normal chat task can span the directory workflow, while remaining bounded."""
import argparse

import pytest

from ledger.browser_chat import BrowserChat
from ledger.browser import function_tool


@pytest.mark.parametrize('configured,expected', [(None,1000),(80,80)])
def test_normal_chat_allows_long_workflow_but_stops_at_declared_actions(tmp_path,configured,expected):
    calls=[]
    class Model:
        vision=False
        def preflight(self):return {}
        def chat(self,messages,tools):
            return {'content':'','tool_calls':[{'function':{'name':'browser_snapshot','arguments':{}}} for _ in range(expected+1)]}
    class Browser:
        def __init__(self,*args,**kwargs):
            self.tools=[function_tool('browser_snapshot','Observe',{},[])]
            self.server=None
        def call(self,name,args):calls.append(name);return {'text':'Observed page.'}
        def close(self):pass
    options={} if configured is None else {'max_tools':configured}
    controller=BrowserChat(tmp_path,model_factory=lambda **kwargs:Model(),browser_factory=Browser,**options)
    controller._routed_text='Complete the multi-page workflow';controller.last_route='browser'
    try:
        answer=controller.ask('Complete the multi-page workflow')
        assert len(calls)==expected and f'{expected} tool calls' in answer
        assert controller._agent.exhausted
    finally:controller.close()


@pytest.mark.parametrize('budget',[0,-1,1001,True,'1000',None])
def test_chat_budget_configuration_is_bounded_before_model_start(tmp_path,budget):
    with pytest.raises(ValueError,match='max_tools'):
        BrowserChat(tmp_path,max_tools=budget)


@pytest.mark.parametrize('budget',[201,400,1000])
def test_hard_workflow_configuration_is_accepted_before_start(tmp_path,budget):
    controller=BrowserChat(tmp_path,max_tools=budget)
    assert controller.max_tools==budget and controller._agent is None
    controller.close()


def test_bare_ledger_session_uses_hard_task_default_without_flags(tmp_path,monkeypatch):
    from ledger import browser_chat,cli
    captured=[]
    monkeypatch.setattr(browser_chat,'BrowserChat',lambda root,**kwargs:captured.append((root,kwargs)))
    cli._browser_session(tmp_path,{})
    assert captured[0][1]['max_tools']==1000
    cli._browser_session(tmp_path,{'browser':{'max_tools':400}})
    assert captured[1][1]['max_tools']==400


def test_standalone_browser_default_remains_thirty():
    from ledger.browser import add_parser
    parser=argparse.ArgumentParser()
    add_parser(parser.add_subparsers())
    assert parser.parse_args(['browser']).max_tools==30
