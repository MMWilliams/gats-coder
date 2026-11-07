"""Production browser boundary: model selection, observed URLs, local readback."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest
from ledger import browser as module

URL = 'https://images.example/earth.jpg?width=1024&v=2'
PAGE = 'https://example.org/photo/earth'


class Assets:
    def __init__(self): self.calls = []
    def image_save(self, **args): self.calls.append(('save', deepcopy(args))); return {'asset_id': 1, **args}
    def image_search(self, **args): self.calls.append(('search', args)); return {'assets': [{'asset_id': 1}]}
    def image_open(self, **args): self.calls.append(('open', args)); return {'asset_id': 1, 'verified': True, 'sha256': 'saved-hash'}


def fixture_browser(tmp_path, observation=None):
    instance = module.Browser.__new__(module.Browser)
    instance.data = module.Datasets(tmp_path)
    instance._image_library = Assets()
    calls = []
    def call(name, args):
        calls.append((name, args))
        assert name == 'browser_evaluate'
        return {'content': [{'type': 'text', 'text': '### Result\n' + json.dumps(
            observation if observation is not None else {'page_url': PAGE, 'urls': [URL]})}]}
    instance.server = SimpleNamespace(call_result=call)
    instance.offered = {}
    return instance, calls


def test_save_preserves_actor_choices_and_derives_actual_page(tmp_path):
    browser, reads = fixture_browser(tmp_path)
    args = {'url': URL, 'filename': 'blue-home.jpg', 'description': 'Blue home planet.', 'tags': ['Earth', 'blue']}
    before = deepcopy(args)
    result = json.loads(browser.call('image_save', args)['text'])
    assert result['asset_id'] == 1 and args == before
    assert browser._image_library.calls == [('save', {**before, 'source_page': PAGE})]
    assert len(reads) == 1


@pytest.mark.parametrize('args', [
    {'url': URL + '&invented=1', 'filename': 'earth.jpg', 'description': 'Earth'},
    {'url': URL, 'filename': 'earth.jpg', 'description': 'Earth', 'source_page': 'https://false.example/claim'},
])
def test_unobserved_url_or_conflicting_page_cannot_download(tmp_path, args):
    browser, _ = fixture_browser(tmp_path)
    with pytest.raises(ValueError, match='current page'):
        browser.call('image_save', args)
    assert browser._image_library.calls == []


@pytest.mark.parametrize('name,args,kind', [
    ('image_search', {'query': 'blue'}, 'search'),
    ('image_open', {'asset_id': 1}, 'open'),
])
def test_local_operations_never_call_browser_network_or_return_binary(tmp_path, name, args, kind):
    browser, reads = fixture_browser(tmp_path)
    result = browser.call(name, args)
    assert reads == [] and browser._image_library.calls == [(kind, args)]
    assert set(result) == {'text'}
    assert 'preview_base64' not in result['text']


def test_image_tools_have_disjoint_valid_schemas():
    tools = module.IMAGE_TOOLS
    assert {t['function']['name'] for t in tools} == {'image_candidates', 'image_save', 'image_search', 'image_open'}
    schema = module.json_tool_schema(tools)
    assert len(schema['oneOf']) == 5


def test_real_browser_provenance_uses_observed_original_link(tmp_path):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    if not module.runtime_ready():
        pytest.skip('optional browser runtime: ledger browser --install')
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = ('<html><body><a href="http://">Broken unrelated link</a>'
                    '<a href="#metadata">This page is not a source image</a>'
                    '<div hidden><a href="https://images.example/hidden.jpg">Hidden menu</a></div>'
                    '<a href="/logo.svg">Unsupported vector</a><a href="' +
                    URL.replace('&', '&amp;') + '">Original image</a></body></html>').encode()
            self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args): pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    page = f'http://127.0.0.1:{server.server_port}/photo.jpg'
    try:
        with module.Browser(tmp_path, headless=True) as browser:
            assert not (tmp_path/'catalog.sqlite3').exists(), 'Catalog must be lazy'
            browser._image_library = Assets()
            result = browser.call('browser_navigate', {'url': page})
            assert not result['text'].startswith('TOOL ERROR')
            candidates = json.loads(browser.call('image_candidates', {})['text'])
            assert candidates['source_page'] == page
            assert candidates['candidates'] == [{'url': URL, 'kind': 'file_link',
                'label': 'Original image', 'width': 0, 'height': 0}]
            assert browser._image_library.calls == []
            browser.call('image_save', {'url': URL, 'filename': 'earth.jpg', 'description': 'Earth'})
            assert browser._image_library.calls == [('save', {
                'url': URL, 'filename': 'earth.jpg', 'description': 'Earth', 'source_page': page})]
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=5)
