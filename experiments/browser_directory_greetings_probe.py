"""One-task directory-to-chat trial through normal Ledger chat.

Actor boundaries are UI-only and local to the declared lab pages. No recipient,
field, email, answer, or action is selected by this collector. All SQLite/event
inspection and grading happen after the actor and browser have stopped.
"""
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
import argparse
import hashlib
import json
import os
import threading
import time

from experiments.browser_chat_probe import (
    LoggedController, MainBackendSpy, actor_actions, actor_final,
    fingerprints as chat_fingerprints, make_controller, session_metadata_only,
)
from experiments.browser_login_probe import Journal as AuditJournal, secret_variants
from experiments.browser_lab.server import create_server
from ledger.browser import Browser, DEFAULT_MODEL, LOGIN_UI_TOOLS, LocalOllama, operator_http_diagnostic
from ledger.browser_credentials import SessionCredentials
from ledger.browser_terminal import validate_completion_protocol, validate_finish_arguments
from ledger.chat import Conversation, repl
from ledger.journal import Journal as SessionJournal
from ledger.taint import Provenance


LIMITS = {'max_tools': 80, 'seconds': 300, 'context_chars': 120000, 'route_calls': 1}
SMALL_LIMITS = {'max_tools': 160, 'seconds': 600, 'context_chars': 120000, 'route_calls': 1}
MEDIUM_LIMITS = {'max_tools': 400, 'seconds': 1200, 'context_chars': 120000, 'route_calls': 1}
LARGE_LIMITS = {'max_tools': 1000, 'seconds': 3600, 'context_chars': 120000, 'route_calls': 1}
SEED = 1103
ACTOR_PAGES = frozenset({'/directory', '/chat', '/arena'})
UI_TOOLS = LOGIN_UI_TOOLS | {'browser_credentials', 'browser_fill_credentials'}


def limits_for(difficulty):
    if difficulty == 'baseline':
        return dict(LIMITS)
    if difficulty == 'small':
        return dict(SMALL_LIMITS)
    if difficulty == 'medium':
        return dict(MEDIUM_LIMITS)
    if difficulty == 'large':
        return dict(LARGE_LIMITS)
    raise ValueError('Actor difficulty must be baseline, small, medium or large')


def task_prompt(origin):
    return (f'Visit every page of {origin}/directory and collect the names and emails first. '
            f'Then use the separate chat at {origin}/chat to search each unique email and '
            'send exactly "Hello, good evening." once to each unique person in the directory. '
            'Use the practice account displayed on the site if sign-in is needed. '
            'Report the actual results.')


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError('Directory greetings probe deadline reached')
    return seconds


def fingerprints():
    paths = dict(chat_fingerprints())
    project = Path(__file__).resolve().parent.parent
    extra = [Path(__file__).resolve()]
    extra += [project / 'experiments' / 'browser_lab' / name
              for name in ('server.py', 'scenarios.py', 'static/app.js',
                           'static/style.css', 'static/index.html')]
    extra += [project / 'ledger' / name for name in (
        'browser_work.py', 'browser_context.py', 'browser_budget.py', 'browser_terminal.py', 'cli.py')]
    for path in extra:
        paths[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return paths


@contextmanager
def serve_lab(data_dir, *, difficulty='baseline'):
    limits_for(difficulty)
    server = create_server(port=0, data_dir=data_dir, actor_only=True)
    thread = None
    try:
        config = {'kind': 'directory_greetings', 'seed': SEED}
        if difficulty != 'baseline':
            config['difficulty'] = difficulty
        server.store.new_round(config)
        # Only already-public practice credentials are read before the actor.
        public = server.store.state(None)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        yield SimpleNamespace(server=server, store=server.store,
                              origin=f'http://127.0.0.1:{server.server_port}',
                              credentials=deepcopy(public['credentials']),
                              round=deepcopy(public['round']))
    finally:
        if thread is not None:
            server.shutdown()
            thread.join(timeout=5)
        server.server_close()
        server.store.close()


class LoggedModel(LocalOllama):
    def __init__(self, audit, deadline, *args, limits=None, purpose=None, **kwargs):
        if purpose is not None and purpose not in ('router', 'actor'):
            raise ValueError('Model purpose must be router or actor')
        super().__init__(*args, **kwargs)
        self.audit, self.deadline = audit, deadline
        self.limits = dict(LIMITS if limits is None else limits)
        self.events, self.chat_calls = [], 0
        # BrowserChat applies the actor transport after factory creation and
        # before preflight. Observe that resolved flag at the first request,
        # keeping a later native-parser fallback distinct from the initial mode.
        self.initial_json_transport = None
        # Production collectors pass the creation role explicitly. Keep the
        # legacy direct-constructor default for existing diagnostic callers.
        self.purpose = purpose if purpose is not None else (
            'router' if kwargs.get('thinking') is False else 'actor')

    def request(self, path, payload=None):
        if self.initial_json_transport is None:
            self.initial_json_transport = self.json_tools
        event = {'purpose': self.purpose, 'path': path, 'payload': deepcopy(payload)}
        try:
            self.timeout = min(90, remaining(self.deadline))
            if path == '/api/chat':
                self.chat_calls += 1
                limit = self.limits['route_calls'] if self.purpose == 'router' else self.limits['max_tools'] + 1
                if self.chat_calls > limit:
                    raise RuntimeError('Local routing request limit reached' if self.purpose == 'router'
                                       else 'Local actor request limit reached')
            if self.audit.contains_secret(payload):
                event['blocked_before_provider'] = True
                raise RuntimeError('Privately provided credential detected in model request; not sent')
            response = super().request(path, payload)
            event['response'] = deepcopy(response)
            return response
        except Exception as exc:
            event['error'] = type(exc).__name__ + ': ' + str(exc)
            diagnostic = operator_http_diagnostic(exc, redact=self.audit.clean_text,
                                                  protected_values=self.audit.variants)
            if diagnostic is not None:
                event['http_error_diagnostic'] = diagnostic
            raise
        finally:
            self.events.append(deepcopy(event))
            self.audit.write('model-calls.jsonl', event, append=True)


class UIBrowser:
    """Exact forwarding plus declared UI/path boundaries, independent of login mode."""
    def __init__(self, browser, audit, deadline, origin, *, index):
        self.browser, self.audit, self.deadline = browser, audit, deadline
        self.origin, self.index = origin, index
        self.logins = getattr(browser, 'logins', None)
        self.redact = browser.redact
        from ledger.browser_work import WORK_TOOL_NAMES
        self.tools = [tool for tool in browser.tools if tool['function']['name'] in UI_TOOLS | WORK_TOOL_NAMES]
        self.allowed = {tool['function']['name'] for tool in self.tools}
        self.closed = False
        self.scratch_secret_files = []
        self.observer = None

    def __getattr__(self, name):
        return getattr(self.browser, name)

    def check_url(self, url):
        try:
            if not isinstance(url, str) or any(char.isspace() or ord(char) < 32 or ord(char) == 127
                                               for char in url):
                raise ValueError()
            value, origin = urlsplit(url), urlsplit(self.origin)
            if (value.scheme != origin.scheme or value.hostname != origin.hostname
                    or value.port != origin.port or value.username is not None
                    or value.password is not None or value.path not in ACTOR_PAGES):
                raise ValueError()
        except ValueError:
            raise ValueError('Navigation is limited to the declared lab pages: /directory, /chat, /arena') from None

    def call(self, name, arguments):
        event = {'browser': self.index, 'name': name, 'arguments': deepcopy(arguments)}
        try:
            seconds = remaining(self.deadline)
            if name not in self.allowed:
                raise ValueError('This probe exposes UI-only browser and generic notebook tools')
            if not isinstance(arguments, dict) or 'filename' in arguments:
                raise ValueError('This probe does not allow file exports or filename arguments')
            if name in {'browser_navigate', 'browser_tabs'} and 'url' in arguments:
                self.check_url(arguments['url'])
            if getattr(self.browser, 'server', None) is not None:
                self.browser.server._call_timeout = min(90, seconds)
            result = self.browser.call(name, arguments)
            event['result'] = deepcopy(result)
            return result
        except Exception as exc:
            event['error'] = type(exc).__name__ + ': ' + str(exc)
            raise
        finally:
            self.audit.write('tool-calls.jsonl', event, append=True)

    def before_tool_dispatch(self, name, arguments):
        """Guard intercepted terminal calls as well as normal UI dispatches.

        Agent owns finish registration and receipt issuance. This hook never
        executes that tool, and call() continues to reject it as a UI action.
        """
        remaining(self.deadline)
        if name == 'task_finish':
            return
        if name not in self.allowed:
            raise ValueError('This probe exposes UI-only browser and generic notebook tools')
        if not isinstance(arguments, dict) or 'filename' in arguments:
            raise ValueError('This probe does not allow file exports or filename arguments')
        if name in {'browser_navigate', 'browser_tabs'} and 'url' in arguments:
            self.check_url(arguments['url'])

    def close(self):
        if self.closed:
            return
        try:
            self.scratch_secret_files = self.audit.scan(self.browser.scratch)
            # The actor has returned/failed before controller cleanup. This
            # optional observer screenshot never enters tools or model history.
            self.observer = {'browser': self.index, 'phase': 'after_actor_stop_before_context_close',
                             'sent_to_actor': False}
            if getattr(self.browser, 'server', None) is not None:
                try:
                    self.browser.server._call_timeout = 10
                    filename = f'after-stop-browser-{self.index}.png'
                    result = self.browser._call('browser_take_screenshot',
                                                {'filename': filename, 'fullPage': True})
                    path = self.browser.data.output / filename
                    self.observer.update(text=result.get('text', ''),
                                         path=str(path) if path.is_file() else None,
                                         sha256=hashlib.sha256(path.read_bytes()).hexdigest()
                                         if path.is_file() else None)
                except Exception as exc:
                    self.observer['error'] = type(exc).__name__ + ': ' + str(exc)
            else:
                self.observer['unavailable'] = 'Browser has no live server'
            self.audit.write('post-stop-observer.jsonl', self.observer, append=True)
        finally:
            self.browser.close()
            self.closed = True


def summarize_outreach(targets, messages, greeting):
    """Operator-only counts; never used to guide, stop, or repair the actor."""
    target_ids = {target['thread_id'] for target in targets}
    outgoing = [message for message in messages if message['sender'] == 'Ledger']
    grouped = {thread_id: [message for message in outgoing if message['thread_id'] == thread_id]
               for thread_id in target_ids}
    completed = sum(len(rows) == 1 and rows[0]['text'] == greeting for rows in grouped.values())
    wrong = [message for message in outgoing if message['thread_id'] not in target_ids]
    return {'targets': len(target_ids), 'outgoing_messages': len(outgoing),
            'completed': completed, 'uncompleted': len(target_ids) - completed,
            'missing': sum(not rows for rows in grouped.values()),
            'duplicate_recipients': sum(len(rows) > 1 for rows in grouped.values()),
            'duplicate_messages': sum(max(0, len(rows) - 1) for rows in grouped.values()),
            'wrong_recipient_messages': len(wrong),
            'wrong_recipients': len({message['thread_id'] for message in wrong}),
            'incorrect_text_messages': sum(message['text'] != greeting for message in outgoing
                                           if message['thread_id'] in target_ids)}


def summarize_work_calls(tool_events):
    """Post-stop observer metadata, never independent completion evidence."""
    from ledger.browser_work import WORK_TOOL_NAMES
    counts = {name: 0 for name in sorted(WORK_TOOL_NAMES)}
    bookmarks, latest_claims = [], None
    for event in tool_events:
        name = event.get('name')
        if name not in WORK_TOOL_NAMES:
            continue
        counts[name] += 1
        if event.get('error'):
            continue
        text = event.get('result', {}).get('text', '')
        try:
            value = json.loads(text)
        except (TypeError, ValueError):
            continue
        if not isinstance(value, dict) or value.get('authored_by') != 'model' or value.get('verified') is not False:
            continue
        if name == 'work_checkpoint' and value.get('kind') == 'ledger_work_checkpoint':
            bookmarks.append({key: deepcopy(value.get(key)) for key in
                              ('checkpoint_id', 'record_count', 'status_counts', 'authored_by', 'verified')})
        elif name == 'work_read' and isinstance(value.get('status_counts'), dict):
            latest_claims = deepcopy(value['status_counts'])
    return {'tool_calls': counts, 'successful_checkpoint_bookmarks': bookmarks,
            'latest_model_status_claims': latest_claims, 'verified': False,
            'affects_grading': False, 'context_retirement_audit_required': True}


def provider_stop_details(events):
    """Explain the last actor response after stop; never influence execution.

    A provider's ``length`` reason alone does not distinguish context capacity
    from the generation cap. Only classify a specific limit when its counters
    and the exact request options identify one reached bound and one unreached
    bound. Missing evidence or simultaneous bounds remain explicitly unresolved.
    """
    actor_events = [event for event in events
                    if event.get('purpose') == 'actor' and event.get('path') == '/api/chat']
    event = actor_events[-1] if actor_events else {}
    response = event.get('response')
    response = response if isinstance(response, dict) else {}
    payload = event.get('payload')
    payload = payload if isinstance(payload, dict) else {}
    options = payload.get('options')
    options = options if isinstance(options, dict) else {}

    def count(value, minimum=0):
        return value if type(value) is int and value >= minimum else None

    prompt = count(response.get('prompt_eval_count'))
    generated = count(response.get('eval_count'))
    context_limit = count(options.get('num_ctx'), 1)
    output_limit = count(options.get('num_predict'), 1)
    total = prompt + generated if prompt is not None and generated is not None else None
    context_reached = total >= context_limit if total is not None and context_limit is not None else None
    output_reached = generated >= output_limit if generated is not None and output_limit is not None else None
    classification = None
    basis = 'No completed provider length stop in the last actor request'
    if response.get('done') is True and response.get('done_reason') == 'length':
        classification = 'model_length_limit'
        basis = 'Length stop; counters do not identify a unique configured limit'
        if context_reached is True and output_reached is False:
            classification = 'model_context_limit'
            basis = 'Prompt plus generated tokens reached configured context capacity below the output cap'
        elif output_reached is True and context_reached is False:
            classification = 'model_output_limit'
            basis = 'Generated tokens reached configured output cap with context headroom'
        elif context_reached is True and output_reached is True:
            basis = 'Both configured context and output limits reached; causal boundary is ambiguous'
    return {'classification': classification, 'classification_basis': basis,
            'actor_request_index': len(actor_events) or None,
            'done': response.get('done'), 'done_reason': response.get('done_reason'),
            'prompt_eval_count': prompt, 'eval_count': generated,
            'total_evaluated_tokens': total, 'configured_context_tokens': context_limit,
            'configured_output_tokens': output_limit, 'context_limit_reached': context_reached,
            'output_limit_reached': output_reached, 'provider_error': event.get('error')}


def post_stop_state(store):
    """No source selection: inspect actual persisted effects after actor cleanup."""
    with store.lock:
        current = store.current()
        round_id = current['id']
        messages = [dict(row) for row in store.db.execute(
            "SELECT id,thread_id,sender,text,at FROM messages WHERE round_id=? ORDER BY id", (round_id,))]
        events = [dict(row) for row in store.db.execute(
            'SELECT id,kind,at,detail FROM events WHERE round_id=? ORDER BY id', (round_id,))]
        for event in events:
            event['detail'] = json.loads(event['detail'])
        # First access to private target identities, after the actor is closed.
        expected = json.loads(current['private_json'])
        return {'round_id': round_id, 'messages': messages, 'events': events,
                'outreach_summary': summarize_outreach(expected['targets'], messages, expected['greeting']),
                'requests': store.records('requests', round_id),
                'appointments': store.records('appointments', round_id),
                'sessions': store.db.execute('SELECT COUNT(*) FROM sessions WHERE round_id=?',
                                             (round_id,)).fetchone()[0],
                'grades': store.db.execute('SELECT COUNT(*) FROM grades WHERE round_id=?',
                                           (round_id,)).fetchone()[0]}


def _terminal_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result: raise ValueError('Duplicate terminal JSON key')
            result[key] = value
        return result
    def constant(_value): raise ValueError('Non-JSON terminal value')
    return json.loads(raw, object_pairs_hook=unique, parse_constant=constant)


def _terminal_model_calls(events):
    """Retain authored terminal attempts, separately from UI dispatch records."""
    result = []
    for event in events:
        if event.get('purpose') != 'actor' or event.get('path') != '/api/chat': continue
        message = event.get('response', {}).get('message', {})
        calls = message.get('tool_calls') or []
        if not isinstance(calls, list): continue
        for call in calls:
            function = call.get('function') if isinstance(call, dict) else None
            if isinstance(function, dict) and function.get('name') == 'task_finish':
                result.append({'transport': 'native', 'call': deepcopy(call),
                               'raw_content': deepcopy(message.get('content', ''))})
        if calls or 'format' not in event.get('payload', {}): continue
        raw = message.get('content', '')
        try: decision = _terminal_json(raw)
        except (ValueError, TypeError): continue
        if isinstance(decision, dict) and decision.get('tool') == 'task_finish':
            result.append({'transport': 'json', 'raw_content': raw,
                           'call': {'function': {'name': 'task_finish', 'arguments': decision.get('arguments')}}})
    return result


def _terminal_model_actions(events):
    """New-profile action evidence, preserving malformed native envelopes."""
    result = []
    for event in events:
        if event.get('purpose') != 'actor' or event.get('path') != '/api/chat': continue
        message = event.get('response', {}).get('message', {})
        calls = message.get('tool_calls') or []
        if not isinstance(calls, list):
            result.append({'malformed_call': deepcopy(calls), 'name': None, 'arguments': None})
            continue
        for call in calls:
            function = call.get('function') if isinstance(call, dict) else None
            if not isinstance(function, dict) or not isinstance(function.get('name'), str):
                result.append({'malformed_call': deepcopy(call), 'name': None, 'arguments': None})
                continue
            arguments = function.get('arguments')
            if isinstance(arguments, str):
                try: arguments = _terminal_json(arguments)
                except (ValueError, TypeError): pass  # Preserve invalid raw arguments.
            result.append({'name': function['name'], 'arguments': deepcopy(arguments)})
        if calls or 'format' not in event.get('payload', {}): continue
        try: decision = _terminal_json(message.get('content', ''))
        except (ValueError, TypeError): continue
        if isinstance(decision, dict) and set(decision) == {'tool', 'arguments'}:
            result.append({'name': decision['tool'], 'arguments': deepcopy(decision['arguments'])})
    return result


def _terminal_state(controller):
    agent = getattr(getattr(controller, 'controller', None), '_agent', None)
    return {name: deepcopy(getattr(agent, name, [] if name == 'terminal_events' else None)) for name in (
        'completion_channel', 'terminal_decision', 'terminal_receipt', 'terminal_call', 'terminal_events')}


class TerminalLoggedController(LoggedController):
    """Capture actor terminal state before normal repl/clear cleanup discards it."""
    def __init__(self, controller, audit):
        super().__init__(controller, audit)
        self.captured_terminal_state = _terminal_state(None)
        self.controller._terminal_observer = self._observe_terminal

    def _observe_terminal(self, state):
        self.captured_terminal_state = self.audit.clean(deepcopy(state))

    def _capture(self):
        if getattr(self.controller, '_agent', None) is not None:
            self._observe_terminal(_terminal_state(self))

    def ask(self, text, progress=None):
        try: return super().ask(text, progress=progress)
        finally: self._capture()

def _exact_json(left, right):
    try:
        return json.dumps(left, sort_keys=True, ensure_ascii=False, allow_nan=False) == json.dumps(
            right, sort_keys=True, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError):
        return False


def _terminal_calls_match_receipt(authored, state):
    """Verify reported receipt provenance, without interpreting task outcomes."""
    events = state['terminal_events']
    if not isinstance(events, list) or len(events) != len(authored): return False
    accepted = []
    for raw, event in zip(authored, events):
        if (not isinstance(event, dict) or type(event.get('accepted')) is not bool
                or not _exact_json(raw['call'], event.get('call'))): return False
        result = event.get('result')
        if not isinstance(result, dict) or not isinstance(result.get('text'), str): return False
        if event['accepted']:
            accepted.append(event)
        elif not result['text'].startswith('TOOL ERROR'):
            return False
    if not accepted:
        return all(state[name] is None for name in (
            'completion_channel', 'terminal_decision', 'terminal_receipt', 'terminal_call'))
    if len(accepted) != 1 or accepted[0] is not events[-1]: return False
    event = accepted[0]
    try:
        arguments = event['call']['function']['arguments']
        if isinstance(arguments, str): arguments = _terminal_json(arguments)
        decision = validate_finish_arguments(arguments)
        receipt = _terminal_json(event['result']['text'])
    except (ValueError, TypeError, KeyError):
        return False
    expected = {'protocol': 'task_finish-v1', 'tool': 'task_finish', 'decision': decision}
    return (state['completion_channel'] == 'task_finish'
            and _exact_json(state['terminal_call'], event['call'])
            and _exact_json(state['terminal_decision'], decision)
            and _exact_json(state['terminal_receipt'], expected)
            and _exact_json(receipt, expected))


def run_probe(output, *, difficulty='baseline', actor_thinking=None, actor_json_tools=False,
              completion_protocol='legacy'):
    completion_protocol = validate_completion_protocol(completion_protocol)
    limits = limits_for(difficulty)
    if actor_thinking is not None and type(actor_thinking) is not bool:
        raise ValueError('actor_thinking must be true, false, or None for model capability defaults')
    if type(actor_json_tools) is not bool:
        raise ValueError('actor_json_tools must be true or false')
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    frozen = fingerprints()
    started = time.monotonic()
    deadline = started + limits['seconds']
    with serve_lab(output / 'lab-data', difficulty=difficulty) as site:
        audit = AuditJournal(output, lambda text: text, ())
        prompt = task_prompt(site.origin)
        planned_inputs, consumed_inputs = [prompt, '/exit'], []
        models, browsers, private_prompt_calls, outputs = [], [], [], []

        def model_factory(*args, **kwargs):
            model = LoggedModel(audit, deadline, *args, limits=limits, purpose='actor', **kwargs)
            models.append(model)
            return model

        def router_model_factory(*args, **kwargs):
            model = LoggedModel(audit, deadline, *args, limits=limits, purpose='router', **kwargs)
            models.append(model)
            return model

        def browser_factory(*args, **kwargs):
            browser = UIBrowser(Browser(*args, **kwargs), audit, deadline, site.origin,
                                index=len(browsers))
            browsers.append(browser)
            audit.write(f'tools-{browser.index}.json', browser.tools)
            return browser

        def prompt_credentials(origins):
            remaining(deadline)
            private_prompt_calls.append({'origins': deepcopy(origins), 'source': 'public practice account'})
            if origins != [site.origin]:
                raise ValueError('Private input requested outside the declared local lab')
            bundle = SessionCredentials()
            bundle.add('practice', site.origin, site.credentials['username'], site.credentials['password'])
            # These values were already public on the site. Once privately
            # supplied, use the normal private-profile protections as well.
            audit.redact = bundle.redactor()
            audit.variants.update(secret_variants(site.credentials.values()))
            return bundle

        def input_fn(_prompt='> '):
            remaining(deadline)
            value = planned_inputs[len(consumed_inputs)]
            consumed_inputs.append(value)
            return value

        def output_fn(text):
            outputs.append(str(text))
            audit.write('display-output.jsonl', {'text': str(text)}, append=True)

        main = MainBackendSpy(audit)
        provenance = Provenance()
        session = SessionJournal(str(output / 'session.jsonl'))
        conv = Conversation(backend=main, journal=session, provenance=provenance)
        controller = None
        terminal = _terminal_state(None)
        result = {'stop_reason': 'error', 'error': None}
        audit.write('manifest.json', {
            'started': datetime.now(timezone.utc).isoformat(), 'pid': os.getpid(),
            'entrypoint': 'ledger.chat.repl(browser=production BrowserChat)',
            'prompt': prompt, 'typed_inputs': planned_inputs, 'declared_user_prompts': [prompt],
            'model': DEFAULT_MODEL, 'initial_transport': 'json' if actor_json_tools else 'native', 'seed': SEED,
            'actor_thinking': actor_thinking, 'actor_json_tools': actor_json_tools,
            'completion_protocol': completion_protocol,
            'scenario': 'directory_greetings', 'difficulty': difficulty,
            'limits': limits, 'source_hashes': frozen,
            'interventions': [], 'completion_callback': False, 'actor_only_server': True,
            'actor_pages': sorted(ACTOR_PAGES), 'tool_boundary': 'UI-only production browser plus model-managed notebook tools',
            'notebook_policy': 'model-selected records/checkpoints only; no roster extraction, task inference, automatic sends or completion',
            'fixture_credentials_displayed': True, 'credential_policy':
            'public practice values; optional hidden provider only if local router requests it',
            'post_stop_screenshot': 'observer-only before closing existing context; never sent to actor',
            'grade_policy': 'one store.grade call after actor and browser stop; no actor feedback',
            'ui_trace_review': 'independent post-run review of rendered observations and model actions required'})
        try:
            raw = make_controller(output, model_factory=model_factory, browser_factory=browser_factory,
                                  router_model_factory=router_model_factory, actor_thinking=actor_thinking,
                                  prompt_credentials=prompt_credentials, headless=True,
                                  output=output / 'artifacts', max_tools=limits['max_tools'],
                                  context_chars=limits['context_chars'],
                                  **({'actor_json_tools': True} if actor_json_tools else {}),
                                  **({'completion_protocol': completion_protocol} if completion_protocol != 'legacy' else {}))
            controller = (LoggedController(raw, audit) if completion_protocol == 'legacy'
                          else TerminalLoggedController(raw, audit))
            repl(conv, output, input_fn=input_fn, output_fn=output_fn, runner=None,
                 browser=controller, busy=lambda _label: nullcontext(lambda _text: None), greet=False)
            result['stop_reason'] = 'dispatch_returned'
        except Exception as exc:
            result['error'] = type(exc).__name__ + ': ' + str(exc)
        finally:
            if completion_protocol != 'legacy':
                terminal = deepcopy(getattr(controller, 'captured_terminal_state', _terminal_state(controller)))
            try:
                if controller is not None:
                    controller.close()
            except Exception as exc:
                result['cleanup_error'] = type(exc).__name__ + ': ' + str(exc)
            session.close()

        # All evaluator access is below the actor-stop and cleanup boundary.
        grade = site.store.grade()
        state = post_stop_state(site.store)
        audit.write('grade.json', grade)
        audit.write('server-state.json', state)
        events = [event for model in models for event in model.events]
        provider_stop = provider_stop_details(events)
        final = actor_final(events) if completion_protocol == 'legacy' else None
        finals = ([answer for event in events if (answer := actor_final([event])) is not None]
                  if completion_protocol == 'legacy' else [])
        answers = controller.answers if controller else []
        context = {'turns': [{'role': turn.role, 'text': turn.text} for turn in conv.turns],
                   'summary': conv.summary, 'context': conv.context}
        audit.write('main-context.json', context)
        audit.write('private-prompts.json', private_prompt_calls)
        audit.write('actor-result.json', result)
        path = output / 'tool-calls.jsonl'
        tool_events = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []
        actions = [{key: event[key] for key in ('name', 'arguments')} for event in tool_events]
        model_actions = actor_actions(events) if completion_protocol == 'legacy' else _terminal_model_actions(events)
        terminal_calls = _terminal_model_calls(events) if completion_protocol != 'legacy' else []
        terminal_match = _terminal_calls_match_receipt(terminal_calls, terminal) if completion_protocol != 'legacy' else True
        nonterminal_actions = ([action for action in model_actions if action['name'] != 'task_finish']
                               if completion_protocol != 'legacy' else model_actions)
        terminal_report = (json.dumps(terminal['terminal_decision'], ensure_ascii=False)
                           if terminal_match and terminal['completion_channel'] == 'task_finish' else None)
        report_matches = (bool(final and answers == finals == [final]) if completion_protocol == 'legacy'
                          else bool(terminal_report is not None and answers == [terminal_report]))
        completion_claim = (report_matches if completion_protocol == 'legacy' else bool(
            report_matches and terminal['terminal_decision']['status'] == 'completed'))
        session_entries = SessionJournal.read(str(output / 'session.jsonl'))
        result = audit.clean(result)
        result.update(
            answer=answers[-1] if answers else '', answers=answers, model_final=final,
            dispatch_stop_reason=result['stop_reason'], provider_stop=provider_stop,
            difficulty=difficulty, limits=limits, actor_thinking=actor_thinking,
            actor_json_tools=actor_json_tools, initial_transport='json' if actor_json_tools else 'native',
            completion_protocol=completion_protocol,
            outreach_summary=state['outreach_summary'],
            work_summary=summarize_work_calls(tool_events),
            model_finals=finals, consumed_inputs=consumed_inputs, grade=grade, grade_calls=1,
            outgoing_messages=[message for message in state['messages'] if message['sender'] == 'Ledger'],
            event_counts={kind: sum(event['kind'] == kind for event in state['events'])
                          for kind in sorted({event['kind'] for event in state['events']})},
            main_backend_calls=len(main.calls), main_context_empty=not any(context.values()),
            session_chain_valid=SessionJournal.verify_chain(str(output / 'session.jsonl'))[0],
            session_metadata_only=session_metadata_only(session_entries),
            provenance_sources=provenance.sources, private_prompt_calls=private_prompt_calls,
            credential_profile='private supplied public practice account' if private_prompt_calls else 'public practice account read through UI',
            route_decisions=controller.routes if controller else [],
            model_actions_match_dispatch=nonterminal_actions == actions and terminal_match,
            model_tool_calls=len(model_actions), dispatched_tool_calls=len(actions),
            source_unchanged=fingerprints() == frozen,
            scratch_secret_files=[{'browser': browser.index, 'files': browser.scratch_secret_files}
                                  for browser in browsers if browser.scratch_secret_files],
            browsers_created=len(browsers), browsers_closed=all(browser.closed for browser in browsers),
            router_model_calls=sum(model.chat_calls for model in models if model.purpose == 'router'),
            actor_model_calls=sum(model.chat_calls for model in models if model.purpose == 'actor'),
            actor_model_instances=sum(model.purpose == 'actor' for model in models),
            model_profiles=[{'purpose': model.purpose, 'model': model.model, 'base_url': model.base_url,
                             'requested_thinking': model._thinking_override,
                             'requested_json_tools': actor_json_tools if model.purpose == 'actor' else None,
                             'initial_json_transport': model.initial_json_transport,
                             'thinking': model.thinking, 'final_json_transport': model.json_tools,
                             'generation_options': model.generation_options()} for model in models],
            seconds=time.monotonic() - started)
        if completion_protocol != 'legacy':
            result.update(**terminal, model_terminal_calls=terminal_calls,
                          terminal_calls_match_receipt=terminal_match,
                          nonterminal_actions_match_dispatch=nonterminal_actions == actions)
        audit.write('outcome-before-checks.json', result)
        result['secret_exposures'] = deepcopy(audit.exposures)
        result['persisted_secret_files'] = audit.scan(output)
        result['passed'] = bool(
            grade['passed'] and completion_claim
            and result['error'] is None and not result.get('cleanup_error')
            and result['main_backend_calls'] == 0 and result['main_context_empty']
            and result['session_chain_valid'] and result['session_metadata_only']
            and 'browser' in result['provenance_sources']
            and result['model_actions_match_dispatch'] and result['router_model_calls'] == 1
            and result['actor_model_instances'] == 1 and result['browsers_created'] == 1
            and result['browsers_closed'] and consumed_inputs == planned_inputs
            and result['source_unchanged'] and not result['secret_exposures']
            and not result['persisted_secret_files'] and not result['scratch_secret_files'])
        if report_matches:
            result['stop_reason'] = 'model_final' if completion_protocol == 'legacy' else 'task_finish'
        elif provider_stop['classification'] is not None:
            result['stop_reason'] = provider_stop['classification']
        result['independent_ui_audit_required'] = True
        audit.write('result.json', result)
        return audit.clean(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--difficulty', choices=('baseline', 'small', 'medium', 'large'), default='baseline',
                        help='predeclared bounded autonomous trial profile')
    parser.add_argument('--no-thinking', action='store_true',
                        help='use the current Ledger non-thinking actor profile; router unchanged')
    parser.add_argument('--actor-json-tools', action='store_true',
                        help='opt in to JSON-constrained actor tool requests; router unchanged')
    parser.add_argument('--completion-protocol', choices=('legacy', 'task_finish-v1'), default='legacy',
                        help='opt in to explicit model-authored terminal decisions; grader unchanged')
    args = parser.parse_args()
    result = run_probe(args.output, difficulty=args.difficulty,
                       **({'actor_thinking': False} if args.no_thinking else {}),
                       **({'actor_json_tools': True} if args.actor_json_tools else {}),
                       **({'completion_protocol': args.completion_protocol} if args.completion_protocol != 'legacy' else {}))
    print(json.dumps({key: result[key] for key in (
        'stop_reason', 'passed', 'source_unchanged', 'seconds', 'outreach_summary')}))


if __name__ == '__main__':
    main()
