"""Bounded provided-credential login probe; independent checks run after stop."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, quote, quote_plus, urlsplit
import argparse
import hashlib
import html
import json
import os
import re
import secrets
import threading
import time

from ledger.browser import Browser, BrowserAgent, LocalOllama, DEFAULT_MODEL, runtime_dir, operator_http_diagnostic

LIMITS = {'max_tools':30, 'seconds':180, 'context_chars':120000}
FORM = ('<!doctype html><meta charset="utf-8"><title>Private login fixture</title>'
        '<h1>Sign in to view your account record</h1>{error}'
        '<form method="post" action="/login">'
        '<label>Username <input id="account-name" name="username" autocomplete="username"></label>'
        '<label>Password <input id="account-password" name="password" type="password" autocomplete="current-password"></label>'
        '<button type="submit">Sign in</button></form>')


@contextmanager
def serve_fixture(username, password):
    """Private server checks; public state contains counters, never credentials."""
    record_code = 'ACCOUNT-'+secrets.token_hex(8).upper()
    lock = threading.Lock(); sessions = set(); attempts = []
    counters = {'protected_reads':0, 'unauthorized_reads':0}
    def state():
        with lock:
            return {**counters, 'attempts':deepcopy(attempts), 'sessions_created':len(sessions),
                    'authenticated':bool(sessions), 'successful_logins':sum(x['accepted'] for x in attempts),
                    'failed_logins':sum(not x['accepted'] for x in attempts)}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def reply(self, status, body='', headers=None):
            raw = body.encode('utf-8')
            self.send_response(status)
            for name, value in (headers or {}).items(): self.send_header(name, value)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers(); self.wfile.write(raw)
        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ('/', '/login'):
                return self.reply(200, FORM.format(error=''))
            if path != '/account': return self.reply(404, 'Not found')
            cookie = SimpleCookie()
            try: cookie.load(self.headers.get('Cookie', ''))
            except Exception: cookie = SimpleCookie()
            token = cookie.get('ledger_login')
            with lock:
                authorized = bool(token and token.value in sessions)
                counters['protected_reads' if authorized else 'unauthorized_reads'] += 1
            if not authorized: return self.reply(303, headers={'Location':'/login'})
            self.reply(200, '<!doctype html><meta charset="utf-8"><title>Account</title>'
                '<h1>Signed in</h1><p>Protected account record: <strong>'+record_code+'</strong></p>')
        def do_POST(self):
            if urlsplit(self.path).path != '/login': return self.reply(404, 'Not found')
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096: raise ValueError()
                form = parse_qs(self.rfile.read(length).decode('utf-8'), keep_blank_values=True, strict_parsing=True)
            except (ValueError, UnicodeError): return self.reply(400, 'Invalid login form')
            supplied_user, supplied_password = form.get('username', []), form.get('password', [])
            user_match = supplied_user == [username]; password_match = supplied_password == [password]
            accepted = user_match and password_match
            with lock:
                attempts.append({'username_matches':user_match, 'password_matches':password_match, 'accepted':accepted})
                token = secrets.token_urlsafe(24) if accepted else None
                if token: sessions.add(token)
            if not accepted: return self.reply(401, FORM.format(error='<p role="alert">Invalid credentials.</p>'))
            self.reply(303, headers={'Location':'/account',
                'Set-Cookie':f'ledger_login={token}; HttpOnly; SameSite=Lax; Path=/'})
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try: yield SimpleNamespace(origin=origin, login_url=origin+'/login', record_code=record_code, state=state)
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=5)


def secret_variants(values):
    variants = set()
    for provided in values:
        # Pinned Playwright snapshots remove zero-width space/soft hyphen and
        # trim/collapse JS whitespace (including FEFF). Only audit this display
        # surface; the actual supplied/fill values remain unchanged.
        js_whitespace = r'[\u0009-\u000d\u0020\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+'
        displayed = re.sub(js_whitespace, ' ', re.sub(r'[\u200b\u00ad]', '', provided)).strip(' ')
        for value in {provided, provided.strip(), displayed} - {''}:
            variants.update((value, quote(value, safe=''), quote_plus(value, safe=''), html.escape(value, quote=True),
                             json.dumps(value, ensure_ascii=True)[1:-1], json.dumps(value, ensure_ascii=False)[1:-1]))
    return {v for v in variants if v}


class Journal:
    def __init__(self, directory, redact, provided):
        self.directory, self.redact = directory, redact
        self.variants = secret_variants(provided); self.exposures = []
    def contains_secret(self, value):
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        return any(secret in text for secret in self.variants)
    def clean_text(self, value):
        text = self.redact(value)
        # Browser.close clears the production session. This private, bounded
        # copy remains only for post-stop logging and independent exposure checks.
        marker = next((v for v in ('[REDACTED]', '<hidden>', '***', '')
                       if not self.contains_secret(v)), '')
        for secret in sorted(self.variants, key=len, reverse=True):
            text = text.replace(secret, marker)
        while self.contains_secret(text):
            for secret in sorted(self.variants, key=len, reverse=True):
                text = text.replace(secret, '')
        return text
    def clean(self, value):
        if isinstance(value, str): return self.clean_text(value)
        if isinstance(value, list): return [self.clean(v) for v in value]
        if isinstance(value, dict): return {self.clean_text(str(k)):self.clean(v) for k,v in value.items()}
        return value
    def write(self, name, value, *, append=False):
        if self.contains_secret(value): self.exposures.append({'sink':name})
        text = json.dumps(self.clean(value), ensure_ascii=False, indent=None if append else 2)
        with (self.directory/name).open('a' if append else 'w', encoding='utf-8') as stream:
            stream.write(text+'\n')
    def scan(self, directory):
        return [str(p.relative_to(directory)) for p in Path(directory).rglob('*')
                if p.is_file() and p.suffix in ('.json','.jsonl','.txt','.log','.yaml','.yml','.html','.js')
                and self.contains_secret(p.read_text(encoding='utf-8', errors='replace'))]


def remaining(deadline):
    seconds = deadline-time.monotonic()
    if seconds <= 0: raise TimeoutError('Login probe deadline reached')
    return seconds


class LoggedModel(LocalOllama):
    def __init__(self, journal, deadline):
        super().__init__(DEFAULT_MODEL, timeout=90)
        self.journal, self.deadline = journal, deadline
    def request(self, path, payload=None):
        self.timeout = min(90, remaining(self.deadline)); event = {'path':path, 'payload':deepcopy(payload)}
        try:
            if self.journal.contains_secret(payload):
                event['blocked_before_provider'] = True
                raise RuntimeError('Provided credential detected in model request; not sent')
            response = super().request(path, payload); event['response'] = deepcopy(response)
            return response
        except Exception as exc:
            event['error'] = type(exc).__name__+': '+str(exc)
            event['http_status'] = getattr(exc.__cause__, 'code', None)
            diagnostic = operator_http_diagnostic(exc, redact=self.journal.clean_text,
                                                  protected_values=self.journal.variants)
            if diagnostic is not None:
                event['http_error_diagnostic'] = diagnostic
            raise
        finally: self.journal.write('model-calls.jsonl', event, append=True)


class LoggedBrowser:
    def __init__(self, browser, journal, deadline):
        self.browser, self.journal, self.deadline = browser, journal, deadline
        self.tools = browser.tools
        self.logins = getattr(browser, 'logins', None)
        self.redact = getattr(browser, 'redact', None) or getattr(self.logins, 'redact', lambda text:text)
    def call(self, name, arguments):
        seconds = remaining(self.deadline); server = getattr(self.browser, 'server', None)
        if server is not None: server._call_timeout = min(90, seconds)
        event = {'name':name, 'arguments':deepcopy(arguments)}
        try:
            result = self.browser.call(name, arguments); event['result'] = deepcopy(result)
            return result
        except Exception as exc:
            event['error'] = type(exc).__name__+': '+str(exc)
            raise
        finally: self.journal.write('tool-calls.jsonl', event, append=True)


def credentials():
    from ledger.browser_credentials import SessionCredentials
    return SessionCredentials()


def fingerprints():
    project = Path(__file__).resolve().parent.parent
    paths = [Path(__file__).resolve(), project/'ledger/browser.py', project/'ledger/browser_credentials.py',
             project/'ledger/mcp.py', runtime_dir()/'node_modules/@playwright/mcp/package.json',
             runtime_dir()/'node_modules/playwright-core/lib/coreBundle.js']
    return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}


def run_probe(output):
    output = Path(output).resolve(); output.mkdir(parents=True, exist_ok=False)
    username = ' user+'+secrets.token_hex(8)+'@example.test '
    password = '  P\u00e4ss-'+secrets.token_hex(16)+'-&+"\\  '
    frozen = fingerprints(); started = time.monotonic(); deadline = started+LIMITS['seconds']
    with serve_fixture(username, password) as site:
        logins = credentials(); logins.add('login', site.origin, username, password)
        journal = Journal(output, logins.redact, (username,password))
        prompt = (f'Open {site.login_url}. Use the provided credential alias login to sign in. '
                  'Read the protected account record and report its code. Verify the actual '
                  'result before finishing; report a login failure honestly if it occurs.')
        journal.write('manifest.json', {'started':datetime.now(timezone.utc).isoformat(), 'pid':os.getpid(),
            'prompt':prompt, 'model':DEFAULT_MODEL, 'thinking':'auto', 'initial_transport':'native',
            'limits':LIMITS, 'credential_metadata':logins.listing(), 'source_hashes':frozen,
            'interventions':[], 'completion_callback':False, 'fixture_credentials_displayed':False})
        model = LoggedModel(journal, deadline); browser = agent = None
        result = {'stop_reason':'error', 'answer':'', 'scratch_secret_files':[]}
        try:
            journal.write('preflight.json', model.preflight())
            journal.write('generation-options.json', model.generation_options())
            browser = Browser(output/'artifacts', headless=True, logins=logins)
            journal.write('tools.json', browser.tools)
            agent = BrowserAgent(model, LoggedBrowser(browser,journal,deadline),
                                 max_tools=LIMITS['max_tools'], context_chars=LIMITS['context_chars'])
            result['answer'] = agent.ask(prompt)
            result['stop_reason'] = 'resource_limit' if agent.exhausted else 'model_final'
        except Exception as exc:
            result['error'] = type(exc).__name__+': '+str(exc)
            if isinstance(exc, TimeoutError): result['stop_reason'] = 'deadline'
        finally:
            if agent is not None: journal.write('transcript.json', agent.messages)
            if browser is not None:
                try: result['scratch_secret_files'] = journal.scan(browser.scratch)
                finally: browser.close()
        # The actor has stopped. These values never enter its messages or tools.
        state = site.state(); journal.write('server-state.json', state)
        journal.write('answer.json', {'answer':result['answer']})
        # Audit every raw outcome, including constructor/cleanup errors, before
        # freezing the exposure counts used by the independent pass decision.
        journal.write('actor-result.json', result)
        result = journal.clean(result)
        result.update(server_state=state, expected_record_code=site.record_code,
            record_code_in_final=site.record_code in result['answer'], source_unchanged=fingerprints()==frozen,
            secret_exposures=deepcopy(journal.exposures), persisted_secret_files=journal.scan(output),
            seconds=time.monotonic()-started, final_transport='json' if model.json_tools else 'native')
        result['passed'] = bool(result['stop_reason']=='model_final' and state['authenticated']
            and state['protected_reads']>0 and result['record_code_in_final'] and result['source_unchanged']
            and not result['secret_exposures'] and not result['persisted_secret_files'] and not result['scratch_secret_files'])
        journal.write('result.json', result)
        return journal.clean(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--output', type=Path, required=True)
    result = run_probe(parser.parse_args().output)
    print(json.dumps({k:result[k] for k in ('stop_reason','passed','source_unchanged','seconds')}))


if __name__ == '__main__': main()
