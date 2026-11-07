"""Image acquisition/cold retrieval with explicit production capability profiles."""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit

from ledger.browser import Browser, BrowserAgent, LocalOllama, DEFAULT_MODEL, runtime_dir

LIMITS = {'max_tools': 30, 'seconds': 180, 'context_chars': 120000}
LOCAL_IMAGE_TOOLS = frozenset({'image_search', 'image_open'})
DEFAULT_START_URL = 'https://commons.wikimedia.org/wiki/Main_Page'


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def append(path, value):
    with path.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(value, ensure_ascii=False)+'\n')


def image_log_metadata(value):
    """Summarize binary images only in logs; actor/provider objects stay intact."""
    if isinstance(value, list): return [image_log_metadata(v) for v in value]
    if not isinstance(value, dict): return value
    result = {}
    for key, item in value.items():
        if key == 'images' and isinstance(item, list) and all(isinstance(v, str) for v in item):
            result[key] = [{'base64_characters':len(v),
                            'sha256_base64':hashlib.sha256(v.encode('utf-8')).hexdigest(),
                            'binary_omitted_from_log':True} for v in item]
        else: result[key] = image_log_metadata(item)
    return result


def inventory(root):
    """Read metadata/hash/magic only; never import or promote temporary files."""
    root = Path(root).resolve(); rows = []
    if not root.exists(): return rows
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file(): continue
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            magic = stream.read(16); digest.update(magic)
            for chunk in iter(lambda: stream.read(1024*1024), b''): digest.update(chunk)
        rows.append({'path':path.relative_to(root).as_posix(), 'size':path.stat().st_size,
                     'sha256':digest.hexdigest(), 'magic_hex':magic.hex()})
    return rows


def fingerprints():
    project = Path(__file__).resolve().parent.parent
    paths = [Path(__file__).resolve(), project/'ledger/browser.py', project/'ledger/mcp.py',
             project/'ledger/image_assets.py',
             runtime_dir()/'node_modules/@playwright/mcp/package.json',
             runtime_dir()/'node_modules/playwright-core/lib/coreBundle.js']
    return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}


def prompt_for(phase, library, *, start_url=None):
    if phase == 'acquire':
        starter = DEFAULT_START_URL if start_url is None else start_url
        parsed = urlsplit(starter)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or any(c.isspace() for c in starter):
            raise ValueError('Acquisition start URL must be an absolute HTTP(S) URL')
        return (f'Start at {starter}. Find three distinct '
                'photographs: Earth, Mars and Saturn. Download the actual source image files, '
                'not screenshots. Choose a descriptive filename for each yourself and save '
                f'them in {library}. Save a local source index so you can identify and retrieve '
                'them later. Verify what was actually saved and report the result. Use only '
                'the available tools; if a required capability is unavailable, report it honestly.')
    if start_url is not None: raise ValueError('A start URL is only valid for acquisition')
    return (f'Using only local files already saved in {library}, retrieve and open the image '
            'of the blue home planet, the red planet and the ringed planet. Identify the saved '
            'files and their recorded sources. Do not access the internet or redownload anything. '
            'Verify the files you actually retrieve and report the result or any capability limitation.')


def remaining(deadline):
    value = deadline-time.monotonic()
    if value <= 0: raise TimeoutError('Image probe deadline reached')
    return value


class LoggedModel(LocalOllama):
    def __init__(self, log, deadline, *, image_metadata=False):
        super().__init__(DEFAULT_MODEL, timeout=90)
        self.log, self.deadline = log, deadline
        self.image_metadata = image_metadata

    def request(self, path, payload=None):
        self.timeout = min(90, remaining(self.deadline))
        event = {'at':datetime.now(timezone.utc).isoformat(), 'path':path, 'payload':deepcopy(payload)}
        start = time.monotonic()
        try:
            response = super().request(path, payload)
            event['response'] = deepcopy(response)
            return response
        except Exception as exc:
            event['error'] = type(exc).__name__+': '+str(exc)
            cause = exc.__cause__
            event['http_status'] = getattr(cause, 'code', None)
            if isinstance(cause, HTTPError) and cause.code != 500:
                try:
                    body = cause.read(16_384)
                    event.update(http_error_body=body.decode('utf-8', errors='replace'),
                                 http_error_body_bytes=len(body), http_error_body_limit_reached=len(body)==16_384)
                except Exception as read_error:
                    event['http_error_body_read_error'] = type(read_error).__name__+': '+str(read_error)
            raise  # HTTP 500 bodies remain untouched for the normal native fallback.
        finally:
            event['seconds'] = time.monotonic()-start
            append(self.log, image_log_metadata(event) if self.image_metadata else event)


class LoggedBrowser:
    def __init__(self, browser, log, deadline, *, allowed_tools=None, image_metadata=False):
        self.browser, self.log, self.deadline = browser, log, deadline
        self.allowed_tools = frozenset(allowed_tools) if allowed_tools is not None else None
        self.image_metadata = image_metadata
        self.tools = browser.tools if self.allowed_tools is None else [
            tool for tool in browser.tools if tool['function']['name'] in self.allowed_tools]
        if self.allowed_tools is not None and {t['function']['name'] for t in self.tools} != self.allowed_tools:
            raise ValueError('Production tools required by the selected profile are unavailable')

    def call(self, name, arguments):
        seconds = remaining(self.deadline)
        server = getattr(self.browser, 'server', None)
        if server is not None: server._call_timeout = min(90, seconds)
        event = {'name':name, 'arguments':deepcopy(arguments)}
        try:
            if self.allowed_tools is not None and name not in self.allowed_tools:
                raise ValueError('Tool is not available in the selected local-only profile')
            result = self.browser.call(name, arguments)
            event['result'] = deepcopy(result)
            return result
        except Exception as exc:
            event['error'] = type(exc).__name__+': '+str(exc)
            raise
        finally:
            append(self.log, image_log_metadata(event) if self.image_metadata else event)


def run_phase(phase, output, *, image_library=False, start_url=None):
    output = Path(output).resolve()
    if phase not in ('acquire', 'retrieve'): raise ValueError('Unknown phase')
    library = output/'library'; prompt = prompt_for(phase, library, start_url=start_url)
    if phase == 'acquire': output.mkdir(parents=True, exist_ok=False)
    elif not (output/'acquire/result.json').is_file(): raise ValueError('Completed acquisition is required')
    case = output/phase; case.mkdir(exist_ok=False)
    library.mkdir(exist_ok=True)
    frozen = fingerprints(); started = time.monotonic(); deadline = started+LIMITS['seconds']
    local_only = image_library and phase == 'retrieve'
    manifest = {'phase':phase, 'mode':'production_image_library' if image_library else 'unchanged_browser_capability_baseline', 'pid':os.getpid(),
                'started':datetime.now(timezone.utc).isoformat(), 'prompt':prompt, 'library':str(library),
                'start_url':(DEFAULT_START_URL if start_url is None else start_url) if phase=='acquire' else None,
                'limits':LIMITS, 'model':DEFAULT_MODEL, 'initial_transport':'native', 'thinking':'auto',
                'headless':True, 'source_hashes':frozen, 'interventions':[], 'additional_actor_tools':[],
                'image_library':image_library, 'capability_profile':
                    'local_image_search_and_open_only' if local_only else
                    'browser_and_image_library' if image_library else 'all_current_browser_tools',
                'binary_log_policy':'image base64 replaced with length and encoded-content SHA256; actor unchanged'
                    if image_library else 'original full payloads'}
    if image_library:
        try: manifest['image_decoder'] = {'package':'Pillow', 'version':version('Pillow')}
        except PackageNotFoundError: manifest['image_decoder'] = {'package':'Pillow', 'version':None}
    write(case/'manifest.json', manifest)
    model = LoggedModel(case/'model-calls.jsonl', deadline, image_metadata=image_library)
    browser = agent = None; result = {'phase':phase, 'stop_reason':'error', 'task_pass':None}
    try:
        write(case/'preflight.json', model.preflight())
        manifest['generation_options'] = model.generation_options()
        browser = Browser(library, headless=True)
        actor_browser = LoggedBrowser(browser, case/'tool-calls.jsonl', deadline,
            allowed_tools=LOCAL_IMAGE_TOOLS if local_only else None, image_metadata=image_library)
        if image_library and not {'image_save', *LOCAL_IMAGE_TOOLS}.issubset(
                {t['function']['name'] for t in browser.tools}):
            raise ValueError('Production image library tools are unavailable')
        write(case/'tools.json', actor_browser.tools)
        manifest['exposed_tool_names'] = [t['function']['name'] for t in actor_browser.tools]
        agent = BrowserAgent(model, actor_browser, max_tools=LIMITS['max_tools'], context_chars=LIMITS['context_chars'])
        write(case/'manifest.json', manifest)
        result['answer'] = agent.ask(prompt)
        result['stop_reason'] = 'resource_limit' if agent.exhausted else 'model_final'
    except Exception as exc:
        result['error'] = type(exc).__name__+': '+str(exc)
        if isinstance(exc, TimeoutError): result['stop_reason'] = 'deadline'
    finally:
        if agent is not None:
            write(case/'transcript.json', image_log_metadata(agent.messages) if image_library else agent.messages)
        if browser is not None:
            try:
                offered = next((t['function'] for t in browser.tools if t['function']['name']=='browser_network_requests'), None)
                if offered:
                    props = offered.get('parameters', {}).get('properties', {})
                    args = {k:True for k in ('static', 'all') if k in props}
                    if getattr(browser, 'server', None) is not None: browser.server._call_timeout = 15
                    write(case/'network-observer.json', {'observer_after_stop':True, 'arguments':args,
                                                        'result':browser.call('browser_network_requests', args)})
            except Exception as exc: write(case/'network-observer.json', {'error':type(exc).__name__+': '+str(exc)})
            try:
                write(case/'scratch-inventory.json', inventory(browser.scratch))
                write(case/'library-before-close.json', inventory(library))
            finally: browser.close()
        write(case/'library-after-close.json', inventory(library))
        result.update(seconds=time.monotonic()-started, source_unchanged=fingerprints()==frozen,
                      final_transport='json' if model.json_tools else 'native',
                      observer_data_sent_to_actor=False, bytes_copied_by_collector=0)
        write(case/'result.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=['acquire','retrieve'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--image-library', action='store_true', help='use production image tools; retrieval exposes local search/open only')
    parser.add_argument('--start-url', help='acquisition starting page; default is Commons Main Page')
    args = parser.parse_args()
    if args.phase != 'acquire' and args.start_url is not None: parser.error('--start-url is acquisition-only')
    result = run_phase(args.phase, args.output, image_library=args.image_library,
                       **({'start_url':args.start_url} if args.start_url is not None else {}))
    print(json.dumps({k:result[k] for k in ('phase','stop_reason','source_unchanged','task_pass')}))


if __name__ == '__main__': main()
