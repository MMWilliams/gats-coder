"""Trusted model-only worker; no filesystem/command/grader tools exposed."""
from __future__ import annotations

from copy import deepcopy
import json
import sys
import time
import urllib.error

from ledger.browser import BrowserAgent, LocalOllama
from .model_runner import _hash_value, _model_digest


def emit(value):
    # Pipes may use Windows cp1252 even when the parent's decoder is UTF-8.
    # ASCII JSON escaping preserves every Unicode code point losslessly.
    sys.stdout.write(json.dumps(value, ensure_ascii=True)+'\n'); sys.stdout.flush()
    if value.get('type') == 'provider' and value.get('phase') == 'started':
        receipt = json.loads(sys.stdin.readline())
        if receipt != {'logged': True}:
            raise RuntimeError('Provider request was not acknowledged by operator log')


class RemoteTools:
    def __init__(self, tools):
        self.tools = tools

    def call(self, name, arguments):
        emit({'type': 'tool', 'action': name, 'arguments': arguments})
        result = json.loads(sys.stdin.readline())
        if not result['ok']:
            raise RuntimeError(result['error'])
        return {'text': json.dumps(result['value'], ensure_ascii=False)}


class MeteredLocalOllama(LocalOllama):
    def __init__(self, config, send=emit):
        setup = config['setup']; profile = setup['configuration']
        super().__init__(setup['model'], profile['base_url'], timeout=min(90, config['seconds']), thinking=profile['thinking'])
        self.json_tools = profile['json_tools']
        self._send = send; self._deadline = time.monotonic()+config['seconds']
        self._token_budget = config['tokens']; self._max_calls = config['tool_calls']+1
        self.usage = {'prompt_tokens': 0, 'output_tokens': 0, 'total_tokens': 0,
                      'inference_requests': 0, 'complete': True, 'budget_exceeded': False}

    def request(self, path, payload=None):
        event = {'type': 'provider', 'path': path, 'started': time.monotonic(),
                 'blocked_before_provider': True}
        is_chat = path == '/api/chat'
        if is_chat:
            self.usage['inference_requests'] += 1
        try:
            left = self._deadline-time.monotonic()
            if left <= 0:
                raise TimeoutError('Actor wall deadline reached')
            self.timeout = min(90, left)
            if is_chat:
                if self.usage['inference_requests'] > self._max_calls:
                    raise RuntimeError('Inference request budget exhausted')
                remaining = self._token_budget-self.usage['total_tokens']
                if remaining <= 0:
                    raise RuntimeError('Cumulative token budget exhausted')
                payload = deepcopy(payload)
                payload['options']['num_predict'] = min(payload['options']['num_predict'], remaining)
            event['payload'] = deepcopy(payload)
            self._send({'type': 'provider', 'phase': 'started', 'path': path,
                        'payload': deepcopy(payload), 'started': event['started']})
            event['blocked_before_provider'] = False
            response = super().request(path, payload)
            event['response'] = deepcopy(response)
            if is_chat:
                prompt = response.get('prompt_eval_count'); output = response.get('eval_count')
                if type(prompt) is not int or prompt < 0 or type(output) is not int or output < 0:
                    self.usage['complete'] = False
                    raise RuntimeError('Provider omitted trustworthy token counters; stopped before dispatch')
                self.usage['prompt_tokens'] += prompt; self.usage['output_tokens'] += output
                self.usage['total_tokens'] += prompt+output
                if self.usage['total_tokens'] > self._token_budget:
                    self.usage['budget_exceeded'] = True
                    raise RuntimeError('Provider-reported aggregate token budget exceeded; response not dispatched')
            return response
        except Exception as exc:
            if is_chat and 'response' not in event:
                self.usage['complete'] = False
            # JSON mode has no native tool-parser fallback that needs this body.
            # Keep bounded diagnostics only in operator events; never add them
            # to the exception text returned to BrowserAgent/the model.
            cause = exc
            for _ in range(5):
                if isinstance(cause, urllib.error.HTTPError):
                    if cause.code == 500 and self.json_tools:
                        try:
                            raw = cause.read(4097)
                            event['http_error_diagnostic'] = {
                                'status': 500, 'body_utf8': raw[:4096].decode('utf-8', errors='replace'),
                                'body_limit_bytes': 4096, 'truncated': len(raw) > 4096,
                                'scope': 'operator_only'}
                        except Exception as diagnostic_error:
                            event['http_error_diagnostic'] = {'status': 500, 'scope': 'operator_only',
                                'read_error': type(diagnostic_error).__name__}
                    break
                cause = getattr(cause, '__cause__', None)
                if cause is None:
                    break
            event['error'] = type(exc).__name__+': '+str(exc)
            raise
        finally:
            event['phase'] = 'finished'
            event['seconds'] = time.monotonic()-event['started']
            self._send(event)


def execute(config, send=emit, tool_factory=RemoteTools):
    model = MeteredLocalOllama(config, send)
    actor = None
    try:
        if (_hash_value(config['tools']) != config['trial_tool_contract_sha256']
                or _hash_value(config['public_resources']) != config['public_resource_manifest_sha256']):
            raise RuntimeError('Public trial tool/resource contract integrity failed')
        info = model.preflight()
        if _hash_value(info) != config['setup']['model_metadata_sha256']:
            raise RuntimeError('Installed model metadata changed after freeze')
        if model.request('/api/version') != config['setup']['server_version']:
            raise RuntimeError('Inference-server version changed after freeze')
        if _model_digest(model.request('/api/tags'), model.model) != config['setup']['revision']:
            raise RuntimeError('Installed model digest changed after freeze')
        actor = BrowserAgent(model, tool_factory(config['tools']), max_tools=config['tool_calls'],
                             context_chars=config['setup']['configuration']['context_chars'])
        actor.messages = [{'role': 'system', 'content': config['setup']['system_prompt']}]
        answer = actor.ask(config['request'])
        genuine = not actor.exhausted and bool(actor.messages and actor.messages[-1].get('role') == 'assistant'
            and not actor.messages[-1].get('tool_calls') and str(actor.messages[-1].get('content') or '').strip() == answer)
        # A natural-language final is preserved verbatim. Success-claim semantics
        # remain unclassified rather than guessing from phrases like "done".
        send({'type': 'finished', 'answer': answer, 'genuine_final': genuine,
              'claimed_success': None, 'usage': model.usage,
              'messages': actor.messages, 'error': None})
    except Exception as exc:
        send({'type': 'finished', 'answer': None, 'genuine_final': False,
              'claimed_success': None, 'usage': model.usage,
              'messages': actor.messages if actor else [], 'error': type(exc).__name__+': '+str(exc)})


def main():
    config = json.loads(sys.stdin.readline())
    execute(config)


if __name__ == '__main__':
    main()
