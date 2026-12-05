"""Normal chat dispatch must preserve local browser and coding boundaries."""
from contextlib import contextmanager
import json

import pytest

from ledger import chat, cli, sessions
from ledger.browser_chat import BrowserRoutingError, BrowserRoutingUnavailable
from ledger.journal import Journal
from ledger.llm import FakeBackend
from ledger.taint import Provenance


PAGE = 'PRIVATE-PAGE-RECORD-73'
SECRET = 'provided-private-password-439'


class Controller:
    def __init__(self, routes=()):
        self.routes=list(routes); self.requests=[]; self.closed=0; self.cleared=0; self.active=False
    def route(self,text):
        self.requests.append(('route',text))
        result=self.routes.pop(0)
        if isinstance(result,BaseException): raise result
        return result
    def ask(self,text,progress=None):
        self.requests.append(('ask',text)); self.active=True
        if progress:progress('using browser controls')
        return PAGE
    def redact(self,text):return text.replace(SECRET,'[REDACTED]')
    def clear(self):self.cleared+=1;self.active=False
    def close(self):self.closed+=1;self.clear()
    def looks_like_browser_request(self,text):return 'http' in text or 'browser' in text


@contextmanager
def busy(label):
    yield lambda status:None


def remote_spy(calls):
    def respond(prompt):calls.append(prompt);return 'Ordinary answer.'
    return FakeBackend(respond)


def test_browser_request_followup_stays_local_and_journal_is_metadata_only(tmp_path):
    calls=[];path=tmp_path/'session.jsonl';journal=Journal(str(path))
    conv=chat.Conversation(remote_spy(calls),journal=journal,provenance=Provenance())
    controller=Controller([('browser',''),('browser','')]);outputs=[]
    inputs=iter(['Open https://example.test/login and sign in.','Read it again.','/exit'])
    assert chat.repl(conv,tmp_path,input_fn=lambda _:next(inputs),output_fn=outputs.append,
                     browser=controller,busy=busy)==0
    journal.close()
    assert calls==[] and conv.turns==[] and conv.summary==''
    assert outputs.count(PAGE)==2 and controller.closed==1
    assert [kind for kind,_ in controller.requests]==['route','ask','route','ask']
    assert conv.provenance.sources==['browser']
    entries=Journal.read(str(path));encoded=json.dumps(entries)
    assert PAGE not in encoded and 'https://example.test' not in encoded and SECRET not in encoded
    assert sum(e['t']=='BROWSER_REQUEST' for e in entries)==2
    assert sum(e['t']=='BROWSER_RESULT' for e in entries)==2
    fresh=chat.Conversation(remote_spy(calls),provenance=Provenance())
    assert sessions.restore(fresh,path)==0
    assert fresh.turns==[] and fresh.provenance.sources==['browser']


def test_normal_chat_and_code_request_do_not_reuse_browser_content(tmp_path):
    calls=[];conv=chat.Conversation(remote_spy(calls));ran=[];outputs=[]
    controller=Controller([('browser',''),('chat',''),('change','Fix login code')])
    inputs=iter(['Browse the site','Explain a function','Fix the browser.py login bug','y','/exit'])
    def run(task,progress=None):
        ran.append(task);return {'success':True,'summary_plain':'Episode completed.'}
    chat.repl(conv,tmp_path,input_fn=lambda _:next(inputs),output_fn=outputs.append,
              browser=controller,runner=run,busy=busy)
    assert ran==['Fix login code'] and len(calls)==1
    assert PAGE not in calls[0] and 'Ordinary answer.' in outputs
    assert all(PAGE not in t.text for t in conv.turns)


def test_known_pasted_credentials_stop_before_router_backend_or_journal(tmp_path):
    calls=[];journal=Journal(str(tmp_path/'j.jsonl'));conv=chat.Conversation(remote_spy(calls),journal=journal)
    controller=Controller();outputs=[]
    inputs=iter(['Use password '+SECRET,'/exit'])
    chat.repl(conv,tmp_path,input_fn=lambda _:next(inputs),output_fn=outputs.append,
              browser=controller,busy=busy)
    journal.close()
    assert not controller.requests and not calls and not conv.turns
    assert SECRET not in (tmp_path/'j.jsonl').read_text(encoding='utf-8')
    assert any('private' in text.lower() for text in outputs)


def test_known_private_values_cannot_bypass_dispatch_through_slash_commands(tmp_path):
    ran=[];controller=Controller();outputs=[]
    inputs=iter(['/do change using '+SECRET,'/save '+str(tmp_path/SECRET),'/exit'])
    chat.repl(chat.Conversation(FakeBackend('unused')),tmp_path,input_fn=lambda _:next(inputs),
        output_fn=outputs.append,runner=lambda task,**kw:ran.append(task),browser=controller,busy=busy)
    assert not ran and not (tmp_path/SECRET).exists()
    assert not controller.requests and all(SECRET not in text for text in outputs)


def test_router_restatement_cannot_send_known_credentials_to_coding(tmp_path):
    ran=[];controller=Controller([('change','Fix code using '+SECRET)]);outputs=[]
    assert not chat.dispatch(chat.Conversation(FakeBackend('unused')),tmp_path,'Fix this bug',
        browser=controller,runner=lambda task,**kw:ran.append(task),output_fn=outputs.append,busy=busy)
    assert not ran and all(SECRET not in text for text in outputs)


@pytest.mark.parametrize('failure',[BrowserRoutingError('invalid route'),BrowserRoutingUnavailable('offline')])
def test_explicit_browser_routing_failure_never_falls_back_to_remote(tmp_path,failure):
    calls=[];controller=Controller([failure]);outputs=[]
    assert not chat.dispatch(chat.Conversation(remote_spy(calls)),tmp_path,'Open https://example.test',
        browser=controller,output_fn=outputs.append,busy=busy)
    assert not calls and not any(kind=='ask' for kind,_ in controller.requests)


def test_unavailable_optional_local_router_preserves_ordinary_chat(tmp_path):
    calls=[];controller=Controller([BrowserRoutingUnavailable('offline')]);outputs=[]
    assert chat.dispatch(chat.Conversation(remote_spy(calls)),tmp_path,'Explain this code',
        browser=controller,output_fn=outputs.append,busy=busy)
    assert len(calls)==1 and outputs==['Ordinary answer.']


def test_clear_and_eof_close_browser_without_saving_page_data(tmp_path):
    controller=Controller([('browser','')]);conv=chat.Conversation(FakeBackend('unused'));outputs=[]
    inputs=iter(['Browse the site','/clear','/save '+str(tmp_path/'saved.txt')])
    def read(_):
        try:return next(inputs)
        except StopIteration:raise EOFError
    chat.repl(conv,tmp_path,input_fn=read,output_fn=outputs.append,browser=controller,busy=busy)
    assert controller.cleared>=2 and controller.closed==1
    assert PAGE not in (tmp_path/'saved.txt').read_text()


@pytest.mark.parametrize('failure',[KeyboardInterrupt(),RuntimeError('browser stopped')])
def test_browser_failure_closes_private_state_and_chat_survives(tmp_path,failure):
    calls=[];controller=Controller([('browser',''),('chat','')]);outputs=[]
    def fail(*args,**kwargs):raise failure
    controller.ask=fail
    inputs=iter(['Browse the site','Hello','/exit'])
    chat.repl(chat.Conversation(remote_spy(calls)),tmp_path,input_fn=lambda _:next(inputs),
        output_fn=outputs.append,browser=controller,busy=busy)
    assert controller.cleared>=1 and len(calls)==1 and 'Ordinary answer.' in outputs


@pytest.mark.parametrize('entry',['bare','positional','oneshot','no-main-backend','voice'])
def test_normal_cli_entrypoints_wire_browser_without_browser_flags(tmp_path,monkeypatch,capsys,entry):
    monkeypatch.chdir(tmp_path);calls=[];controller=Controller([('browser','')])
    monkeypatch.setattr(cli,'_config',lambda root:{'backend':{'id':'fake'}})
    monkeypatch.setattr(cli,'_backend',lambda *args:None if entry=='no-main-backend' else remote_spy(calls))
    monkeypatch.setattr(cli,'_browser_session',lambda *args:controller)
    monkeypatch.setattr('ledger.tui.interactive',lambda:False)
    monkeypatch.setattr('ledger.sessions.new_path',lambda root:tmp_path/'session.jsonl')
    task='Open https://example.test/login and sign in.'
    inputs=iter([task,'/exit'] if entry in ('bare','no-main-backend','voice') else ['/exit'])
    monkeypatch.setattr('builtins.input',lambda prompt:next(inputs))
    if entry=='voice':
        from types import SimpleNamespace
        voice=SimpleNamespace(read=lambda prompt:next(inputs),write=print,
            stt=SimpleNamespace(id='local-test'),tts=SimpleNamespace(id='local-test'))
        monkeypatch.setattr(cli,'_voice_session',lambda *args:voice)
    argv=([] if entry in ('bare','no-main-backend') else [task] if entry=='positional'
          else ['chat','--voice'] if entry=='voice' else ['chat','--ask',task])
    assert cli.main(argv)==0
    assert calls==[] and ('ask',task) in controller.requests and controller.closed>=1
    assert PAGE in capsys.readouterr().out


def test_editor_history_removes_known_credentials_before_dispatch():
    controller=Controller();history=['previous',SECRET];reads=[]
    def read(prompt):reads.append(prompt);return SECRET
    wrapped=cli._browser_input(read,controller,history)
    assert wrapped('> ')==SECRET
    assert history==['previous','[REDACTED]'] and len(reads)==1


def test_real_line_editor_startup_uses_state_history(tmp_path,monkeypatch):
    from ledger import tui
    controller=Controller([('browser','')]);editors=[];reads=iter(['Browse the site',SECRET,'/exit'])
    monkeypatch.setattr(cli,'_config',lambda root:{'backend':{'id':'fake'}})
    monkeypatch.setattr(cli,'_backend',lambda *args:FakeBackend('unused'))
    monkeypatch.setattr(cli,'_browser_session',lambda *args:controller)
    monkeypatch.setattr(tui,'interactive',lambda:True)
    monkeypatch.setattr(tui,'show_banner',lambda **kwargs:None)
    def read(editor,prompt='> '):
        editors.append(editor);text=next(reads);editor.state.history.append(text);return text
    monkeypatch.setattr(tui.LineEditor,'read',read)
    args=cli.build_parser().parse_args(['chat','--repo',str(tmp_path),'--journal',str(tmp_path/'j.jsonl')])
    assert cli.cmd_chat(args)==0
    assert editors and all(SECRET not in value for value in editors[0].state.history)
    assert [kind for kind,_ in controller.requests]==['route','ask']


def test_real_backend_resolution_failure_does_not_block_browser_startup(tmp_path,monkeypatch):
    controller=Controller([('browser','')]);reads=iter(['Browse the site','/exit'])
    monkeypatch.setattr(cli,'_config',lambda root:{'backend':{'id':'claude'}})
    def missing(*args,**kwargs):raise RuntimeError('configured coding backend is unavailable')
    monkeypatch.setattr('ledger.llm.resolve_backend',missing)
    monkeypatch.setattr(cli,'_browser_session',lambda *args:controller)
    monkeypatch.setattr('ledger.tui.interactive',lambda:False)
    monkeypatch.setattr('builtins.input',lambda prompt:next(reads))
    args=cli.build_parser().parse_args(['chat','--repo',str(tmp_path),'--journal',str(tmp_path/'j.jsonl')])
    assert cli.cmd_chat(args)==0
    assert controller.closed>=1 and ('ask','Browse the site') in controller.requests


def test_default_coding_backend_resolves_only_after_browser_turn(tmp_path,monkeypatch,capsys):
    controller=Controller([('browser',''),('chat','')]);reads=iter(['Browse the site','Explain this code','/exit']);resolved=[]
    monkeypatch.setattr(cli,'_config',lambda root:{})
    def backend(*args):resolved.append(True);return FakeBackend('Default coding answer.',id='fake:configured-provider')
    monkeypatch.setattr(cli,'_backend',backend)
    monkeypatch.setattr(cli,'_browser_session',lambda *args:controller)
    monkeypatch.setattr('ledger.tui.interactive',lambda:False)
    def read(prompt):
        value=next(reads)
        if value=='Explain this code':assert not resolved
        return value
    monkeypatch.setattr('builtins.input',read)
    args=cli.build_parser().parse_args(['chat','--repo',str(tmp_path),'--journal',str(tmp_path/'j.jsonl')])
    assert cli.cmd_chat(args)==0 and resolved==[True]
    assert 'Default coding answer.' in capsys.readouterr().out
    entries=Journal.read(str(tmp_path/'j.jsonl'))
    assert next(e['backend'] for e in entries if e['t']=='CHAT_ASSISTANT')=='fake:configured-provider'


def test_control_commands_close_even_when_their_text_matches_a_private_value(tmp_path):
    controller=Controller();controller.redact=lambda text:text.replace('clear','[REDACTED]').replace('exit','[REDACTED]')
    reads=iter(['/clear','/exit'])
    chat.repl(chat.Conversation(FakeBackend('unused')),tmp_path,input_fn=lambda _:next(reads),
        output_fn=lambda text:None,browser=controller,busy=busy)
    assert controller.closed==1 and controller.cleared>=2


def test_coding_runner_receives_real_provider_not_lazy_proxy(tmp_path,monkeypatch):
    actual=FakeBackend('answer');resolved=[]
    def factory():resolved.append(True);return actual
    lazy=cli._DeferredChatBackend(factory,'configured')
    def execute(*args,**kwargs):
        assert kwargs['backend'] is actual
        raise RuntimeError('provider identity verified')
    monkeypatch.setattr('ledger.executor.run_repo_episode',execute)
    args=cli.build_parser().parse_args(['chat','--repo',str(tmp_path)])
    runner=cli._chat_runner(tmp_path,args,{},lazy)
    assert not resolved
    with pytest.raises(RuntimeError,match='provider identity verified'):
        runner('Fix the code')
    assert resolved==[True]
