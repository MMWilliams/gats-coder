"""Bounded browser/login trial through normal chat; checks happen after stop.

No task answers, credentials, browser observations, or evaluation feedback are
injected into routing or actor messages. The only private input is the same
SessionCredentials bundle returned by the production hidden-input provider.
"""
from contextlib import nullcontext
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import json
import os
import secrets
import time

from experiments.browser_login_probe import Journal as AuditJournal, serve_fixture
from ledger.browser import Browser, LocalOllama, DEFAULT_MODEL, runtime_dir, operator_http_diagnostic
from ledger.browser_credentials import SessionCredentials
from ledger.chat import Conversation, repl
from ledger.journal import Journal as SessionJournal
from ledger.taint import Provenance


LIMITS = {'max_tools': 30, 'seconds': 180, 'context_chars': 120000, 'route_calls': 2}
FOLLOW_UP = 'Read that protected account record again.'


def remaining(deadline):
    seconds=deadline-time.monotonic()
    if seconds <= 0:
        raise TimeoutError('Main-chat browser probe deadline reached')
    return seconds


class MainBackendSpy:
    id='forbidden-main-backend-spy'
    def __init__(self,audit):
        self.audit=audit;self.calls=[]
    def complete(self,prompt):
        self.calls.append(prompt)
        self.audit.write('main-backend-calls.jsonl',{'blocked':True,'prompt':prompt},append=True)
        raise RuntimeError('Browser task unexpectedly reached the main backend; not sent')


class LoggedModel(LocalOllama):
    def __init__(self,audit,deadline,*args,actor_request_limit=None,**kwargs):
        super().__init__(*args,**kwargs)
        self.audit=audit;self.deadline=deadline;self.events=[];self.chat_calls=0
        self.purpose='router' if kwargs.get('thinking') is False else 'actor'
        self.actor_request_limit=actor_request_limit or LIMITS['max_tools']+1
    def request(self,path,payload=None):
        event={'purpose':self.purpose,'path':path,'payload':deepcopy(payload)}
        try:
            self.timeout=min(90,remaining(self.deadline))
            if path=='/api/chat':
                self.chat_calls+=1
                limit=LIMITS['route_calls'] if self.purpose=='router' else self.actor_request_limit
                if self.chat_calls>limit:
                    raise RuntimeError('Local routing request limit reached' if self.purpose=='router'
                                       else 'Local actor request limit reached')
            if self.audit.contains_secret(payload):
                event['blocked_before_provider']=True
                raise RuntimeError('Provided credential detected in model request; not sent')
            response=super().request(path,payload)
            event['response']=deepcopy(response)
            return response
        except Exception as exc:
            event['error']=type(exc).__name__+': '+str(exc)
            diagnostic=operator_http_diagnostic(exc,redact=self.audit.clean_text,
                                               protected_values=self.audit.variants)
            if diagnostic is not None:event['http_error_diagnostic']=diagnostic
            raise
        finally:
            self.events.append(deepcopy(event))
            self.audit.write('model-calls.jsonl',event,append=True)


class LoggedBrowser:
    def __init__(self,browser,audit,deadline):
        self.browser=browser;self.audit=audit;self.deadline=deadline
        self.tools=browser.tools;self.logins=getattr(browser,'logins',None)
        self.redact=browser.redact;self.closed=False;self.scratch_secret_files=[]
    def __getattr__(self,name):
        return getattr(self.browser,name)
    def call(self,name,arguments):
        event={'name':name,'arguments':deepcopy(arguments)}
        try:
            seconds=remaining(self.deadline)
            if getattr(self.browser,'server',None) is not None:
                self.browser.server._call_timeout=min(90,seconds)
            result=self.browser.call(name,arguments)
            event['result']=deepcopy(result)
            return result
        except Exception as exc:
            event['error']=type(exc).__name__+': '+str(exc)
            raise
        finally:
            self.audit.write('tool-calls.jsonl',event,append=True)
    def close(self):
        if self.closed:return
        try:
            self.scratch_secret_files=self.audit.scan(self.browser.scratch)
        finally:
            self.browser.close();self.closed=True


class LoggedController:
    """Transparent recording of production routing and returned actor answers."""
    def __init__(self,controller,audit):
        self.controller=controller;self.audit=audit;self.routes=[];self.answers=[]
    def __getattr__(self,name):return getattr(self.controller,name)
    def route(self,text):
        decision=self.controller.route(text)
        self.routes.append({'request':text,'decision':list(decision)})
        self.audit.write('route-decisions.jsonl',self.routes[-1],append=True)
        return decision
    def ask(self,text,progress=None):
        answer=self.controller.ask(text,progress=progress)
        self.answers.append(answer)
        self.audit.write('browser-answers.jsonl',{'answer':answer},append=True)
        return answer
    def clear(self):return self.controller.clear()
    def close(self):return self.controller.close()


def make_controller(root,**kwargs):
    from ledger.browser_chat import BrowserChat
    return BrowserChat(root,**kwargs)


def fingerprints():
    project=Path(__file__).resolve().parent.parent
    paths=[Path(__file__).resolve(),project/'experiments/browser_login_probe.py']
    paths += [project/'ledger'/name for name in (
        'browser_chat.py','chat.py','browser.py','browser_credentials.py','mcp.py',
        'journal.py','executor.py','credentials.py','taint.py','sessions.py')]
    paths += [runtime_dir()/'node_modules/@playwright/mcp/package.json',
              runtime_dir()/'node_modules/playwright-core/lib/coreBundle.js']
    return {str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}


def actor_final(events):
    actors=[event for event in events if event.get('purpose')=='actor' and event.get('path')=='/api/chat']
    if not actors:return None
    event=actors[-1];response=event.get('response',{});message=response.get('message',{})
    if not response.get('done') or response.get('done_reason')!='stop' or message.get('tool_calls'):
        return None
    content=message.get('content')
    if not isinstance(content,str) or not content.strip():return None
    if 'format' in event.get('payload',{}):
        try:decision=json.loads(content)
        except (ValueError,TypeError):return None
        if not isinstance(decision,dict) or set(decision)!={'answer'}:return None
        answer=decision['answer']
        return answer.strip() if isinstance(answer,str) and answer.strip() else None
    return content.strip()


def actor_actions(events):
    """Read logged decisions for comparison only; never dispatch or repair."""
    actions=[]
    for event in events:
        if event.get('purpose')!='actor' or event.get('path')!='/api/chat':continue
        message=event.get('response',{}).get('message',{})
        for call in message.get('tool_calls') or []:
            function=call.get('function',{})
            arguments=function.get('arguments')
            if isinstance(arguments,str):
                try:arguments=json.loads(arguments)
                except ValueError:pass
            actions.append({'name':function.get('name'),'arguments':arguments})
        if message.get('tool_calls') or 'format' not in event.get('payload',{}):continue
        try:decision=json.loads(message.get('content',''))
        except (ValueError,TypeError):continue
        if isinstance(decision,dict) and set(decision)=={'tool','arguments'}:
            actions.append({'name':decision['tool'],'arguments':decision['arguments']})
    return actions


def session_metadata_only(entries,requests=1):
    if len(entries)!=2*requests:return False
    payloads=[{key:value for key,value in entry.items() if key not in {'i','h','prev'}}
              for entry in entries]
    return all(payloads[index]=={'t':'BROWSER_REQUEST','mode':'local'}
        and payloads[index+1] in [{'t':'BROWSER_RESULT','source':'browser','untrusted':True,
                            'local_only':True,'status':status}
                           for status in ('returned','cancelled','error')]
        for index in range(0,len(payloads),2))


def run_probe(output,*,follow_up=False):
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    frozen=fingerprints();started=time.monotonic();deadline=started+LIMITS['seconds']
    username=' user+'+secrets.token_hex(8)+'@example.test '
    password='  P\u00e4ss-'+secrets.token_hex(16)+'-&+"\\  '
    with serve_fixture(username,password) as site:
        private=SessionCredentials();private.add('login',site.origin,username,password)
        audit=AuditJournal(output,private.redact,(username,password))
        prompt=(f'Open {site.login_url}, sign in with my credentials, '
                'read the protected account record and report its code.')
        requests=[prompt]+([FOLLOW_UP] if follow_up else [])
        planned_inputs=requests+['/exit'];consumed_inputs=[]
        models=[];browsers=[];private_prompt_calls=[];outputs=[]
        def model_factory(*args,**kwargs):
            model=LoggedModel(audit,deadline,*args,
                actor_request_limit=(LIMITS['max_tools']+1)*len(requests),**kwargs)
            models.append(model);return model
        def browser_factory(*args,**kwargs):
            browser=LoggedBrowser(Browser(*args,**kwargs),audit,deadline);browsers.append(browser)
            audit.write('tools.json',browser.tools)
            return browser
        def prompt_credentials(origins):
            remaining(deadline)
            private_prompt_calls.append({'origins':deepcopy(origins)})
            if origins!=[site.origin]:
                raise ValueError('Private input requested for a site outside the supplied task')
            bundle=SessionCredentials();bundle.add('login',site.origin,username,password)
            return bundle
        def output_fn(text):
            outputs.append(str(text));audit.write('display-output.jsonl',{'text':str(text)},append=True)
        def input_fn(_prompt='> '):
            remaining(deadline)
            index=len(consumed_inputs)
            value=planned_inputs[index]
            if follow_up and index==1:
                # Schedule the second predeclared task only after a genuine
                # first model final. No correctness/server/code check occurs.
                events=[event for model in models for event in model.events]
                first_final=actor_final(events)
                if first_final is None or controller is None or controller.answers!=[first_final]:
                    value='/exit'
            consumed_inputs.append(value)
            return value
        main=MainBackendSpy(audit);provenance=Provenance()
        session=SessionJournal(str(output/'session.jsonl'))
        conv=Conversation(backend=main,journal=session,provenance=provenance)
        controller=None;result={'stop_reason':'error','error':None}
        audit.write('manifest.json',{'started':datetime.now(timezone.utc).isoformat(),'pid':os.getpid(),
            'entrypoint':'ledger.chat.repl(browser=production BrowserChat)','prompt':prompt,
            'typed_inputs':planned_inputs,'profile':'follow_up' if follow_up else 'single_request',
            'declared_user_prompts':requests,'model':DEFAULT_MODEL,'initial_transport':'native',
            'limits':{**LIMITS,'max_tools_per_request':LIMITS['max_tools'],
                      'max_total_tools':LIMITS['max_tools']*len(requests),
                      'max_actor_requests':(LIMITS['max_tools']+1)*len(requests)},
            'source_hashes':frozen,'interventions':[],'completion_callback':False,
            'credential_metadata':private.listing(),'fixture_credentials_displayed':False,
            'credential_input':'injected private hidden-input provider; never typed chat'})
        try:
            raw=make_controller(output,model_factory=model_factory,browser_factory=browser_factory,
                prompt_credentials=prompt_credentials,headless=True,output=output/'artifacts',
                max_tools=LIMITS['max_tools'],context_chars=LIMITS['context_chars'])
            controller=LoggedController(raw,audit)
            repl(conv,output,input_fn=input_fn,output_fn=output_fn,runner=None,browser=controller,
                 busy=lambda _label:nullcontext(lambda _text:None),greet=False)
            result['stop_reason']='dispatch_returned'
        except Exception as exc:
            result['error']=type(exc).__name__+': '+str(exc)
        finally:
            try:
                if controller is not None:controller.close()
            except Exception as exc:
                result['cleanup_error']=type(exc).__name__+': '+str(exc)
            session.close()
        # Every outcome check below occurs after normal chat and browser stop.
        events=[event for model in models for event in model.events]
        final=actor_final(events)
        finals=[answer for event in events if (answer:=actor_final([event])) is not None]
        answers=controller.answers if controller else []
        state=site.state()
        context={'turns':[{'role':turn.role,'text':turn.text} for turn in conv.turns],
                 'summary':conv.summary,'context':conv.context}
        audit.write('main-context.json',context)
        audit.write('server-state.json',state)
        audit.write('actor-result.json',result)
        audit.write('private-prompts.json',private_prompt_calls)
        session_text=(output/'session.jsonl').read_text(encoding='utf-8')
        session_entries=SessionJournal.read(str(output/'session.jsonl'))
        code=site.record_code
        tool_path=output/'tool-calls.jsonl'
        tool_events=[json.loads(line) for line in tool_path.read_text(encoding='utf-8').splitlines()] if tool_path.exists() else []
        actual_actions=[{key:event[key] for key in ('name','arguments')} for event in tool_events]
        observed_code=any(code in message.get('content','') for event in events
            if event.get('purpose')=='actor' for message in event.get('payload',{}).get('messages',[])
            if message.get('role')=='tool')
        code_before_finals=[any(code in message.get('content','')
            for message in event.get('payload',{}).get('messages',[]) if message.get('role')=='tool')
            for event in events if actor_final([event]) is not None]
        result=audit.clean(result)
        result.update(answer=answers[-1] if answers else '',model_final=final,
            answers=answers,model_finals=finals,consumed_inputs=consumed_inputs,
            expected_requests=len(requests),
            main_backend_calls=len(main.calls),main_context_empty=not any(context.values()),
            protected_code_in_main_context=code in json.dumps(context),
            protected_code_in_session_journal=code in session_text,
            session_chain_valid=SessionJournal.verify_chain(str(output/'session.jsonl'))[0],
            session_metadata_only=session_metadata_only(session_entries,requests=len(requests)),
            provenance_sources=provenance.sources,private_prompt_calls=private_prompt_calls,
            route_decisions=controller.routes if controller else [],server_state=state,
            expected_record_code=code,record_code_in_final=bool(final and code in final),
            record_code_observed_before_final=observed_code,
            record_code_observed_before_each_final=code_before_finals,
            model_actions_match_dispatch=actor_actions(events)==actual_actions,
            model_tool_calls=len(actor_actions(events)),dispatched_tool_calls=len(actual_actions),
            source_unchanged=fingerprints()==frozen,
            scratch_secret_files=[{'browser':i,'files':browser.scratch_secret_files}
                                  for i,browser in enumerate(browsers) if browser.scratch_secret_files],
            browsers_created=len(browsers),browsers_closed=all(browser.closed for browser in browsers),
            router_model_calls=sum(model.chat_calls for model in models if model.purpose=='router'),
            actor_model_calls=sum(model.chat_calls for model in models if model.purpose=='actor'),
            actor_model_instances=sum(model.purpose=='actor' for model in models),
            model_profiles=[{'purpose':model.purpose,'model':model.model,'base_url':model.base_url,
                'thinking':model.thinking,'final_json_transport':model.json_tools,
                'generation_options':model.generation_options()} for model in models],
            seconds=time.monotonic()-started)
        # Inspect the complete raw result before freezing exposure counters.
        audit.write('outcome-before-checks.json',result)
        result['secret_exposures']=deepcopy(audit.exposures)
        result['persisted_secret_files']=audit.scan(output)
        result['passed']=bool(final and answers==finals and len(finals)==len(requests)
            and all(code in answer for answer in finals) and all(code_before_finals)
            and result['error'] is None and not result.get('cleanup_error')
            and state['successful_logins']==1 and state['failed_logins']==0
            and state['protected_reads']>0 and state['sessions_created']==1
            and result['main_backend_calls']==0 and result['main_context_empty']
            and not result['protected_code_in_session_journal'] and result['session_chain_valid']
            and result['session_metadata_only']
            and 'browser' in result['provenance_sources']
            and private_prompt_calls==[{'origins':[site.origin]}]
            and result['browsers_created']==1 and result['browsers_closed']
            and result['actor_model_instances']==1
            and observed_code and result['model_actions_match_dispatch']
            and (result['router_model_calls']==2 if follow_up else 1<=result['router_model_calls']<=LIMITS['route_calls'])
            and consumed_inputs==planned_inputs
            and result['source_unchanged'] and not result['secret_exposures']
            and not result['persisted_secret_files'] and not result['scratch_secret_files'])
        if final and answers==finals and len(finals)==len(requests):result['stop_reason']='model_final'
        audit.write('result.json',result)
        private.clear()
        return audit.clean(result)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--follow-up',action='store_true',help='predeclare a second request to read the same protected record again')
    args=parser.parse_args()
    result=run_probe(args.output,follow_up=args.follow_up)
    print(json.dumps({key:result[key] for key in ('stop_reason','passed','source_unchanged','seconds')}))


if __name__=='__main__':main()
