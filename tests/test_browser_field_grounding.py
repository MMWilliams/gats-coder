"""Reproduce the wrong-reference fills from the actual outreach baseline.

No contact selection or outreach repair: reject contradictory field metadata
before mutation and leave selection/recovery to the actor.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import threading

import pytest

from ledger.browser import Browser, runtime_ready


@pytest.fixture
def fields_url():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            body = b'''<!doctype html><title>Field grounding</title>
              <label>Search by email<input id="search"></label>
              <label>Message<textarea id="message"></textarea></label>'''
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/'
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


@pytest.mark.skipif(not runtime_ready(), reason='installed Chromium runtime required')
def test_real_native_fill_rejects_wrong_name_and_whole_batch_before_mutation(tmp_path, fields_url):
    with Browser(tmp_path / 'output', headless=True) as browser:
        snapshot = browser.call('browser_navigate', {'url': fields_url})['text']
        refs = {label: re.search(r'textbox "' + label + r'" \[ref=([^\]]+)\]', snapshot).group(1)
                for label in ('Search by email', 'Message')}
        good = {'name': 'Search by email', 'target': refs['Search by email'],
                'type': 'textbox', 'value': 'first@directory.test'}
        wrong = {'name': 'Search by email', 'target': refs['Message'],
                 'type': 'textbox', 'value': 'wrong@directory.test'}
        with pytest.raises(ValueError, match='field name'):
            browser.call('browser_fill_form', {'fields': [good, wrong]})
        result = browser.call('browser_evaluate', {'function':
            "() => [document.querySelector('#search').value,document.querySelector('#message').value]"})['text']
        assert json.JSONDecoder().raw_decode(result.split('### Result\n', 1)[1].lstrip())[0] == ['', '']
        filled = browser.call('browser_fill_form', {'fields': [good,
            dict(wrong, name='Message', value='Hello, good evening.')]})
        assert not filled['text'].startswith('TOOL ERROR'), filled
        result = browser.call('browser_evaluate', {'function':
            "() => [document.querySelector('#search').value,document.querySelector('#message').value]"})['text']
        assert 'first@directory.test' in result and 'Hello, good evening.' in result


@pytest.mark.parametrize('field,match', [
    ({'name': 'Search by email', 'target': 'e99', 'type': 'textbox', 'value': 'x'}, 'current snapshot'),
    ({'name': 'Message', 'target': 'e2', 'type': 'combobox', 'value': 'x'}, 'field type'),
])
def test_reference_validation_rejects_unknown_or_wrong_type_before_rpc(field, match):
    browser = Browser.__new__(Browser)
    browser._remember_form_fields('### Snapshot\n- textbox "Search by email" [ref=e1]\n- textbox "Message" [ref=e2]')
    with pytest.raises(ValueError, match=match):
        browser._check_form_fields({'fields': [field]})


def test_snapshot_replaces_old_references_and_handles_escaped_names():
    browser = Browser.__new__(Browser)
    browser._remember_form_fields('### Snapshot\n- textbox "Old" [ref=e1]')
    browser._remember_form_fields('### Snapshot\n- textbox ' + json.dumps('Company "name"') + ' [ref=f2e4]')
    with pytest.raises(ValueError, match='current snapshot'):
        browser._check_form_fields({'fields': [{'name': 'Old', 'target': 'e1', 'type': 'textbox'}]})
    browser._check_form_fields({'fields': [{'name': 'Company "name"', 'target': 'f2e4', 'type': 'textbox'}]})


def test_css_selectors_retain_native_behavior():
    browser = Browser.__new__(Browser)
    browser._check_form_fields({'fields': [{'name': 'Email', 'target': '#email', 'type': 'textbox'}]})
