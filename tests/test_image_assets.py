"""Verification matrix established before implementation.

Requirement/source                         Runnable check / independent criterion
Original-byte durable library (user/root)   Valid raster save -> new instance open;
                                           hash and bytes equal fixture exactly.
Strict image integrity (root contract)      Forged/HTML/truncated/MIME/ext/animated,
                                           >20MiB/>40MP inputs leave no asset/file.
Local scope/no overwrite (root contract)    Traversal/reserved names/case collision,
                                           symlink/corrupt/missing files fail closed.
Public bounded transport (root contract)    Local HTTP fixture plus mocked DNS:
                                           credentials/private DNS/redirect rejected;
                                           proxy env ignored, size/deadline bounded.
Model ownership/search (root contract)      Exact description/tags, literal query
                                           punctuation, limits/truncation; no LLM.
Exception cleanup (root integrity)         Failed catalog insert cleans own output;
                                           existing file remains byte-for-byte intact.
Format negotiation (actual NASA03 gap)     Local .jpg server defaults to JPEG unless
                                           WebP advertised; preserve returned bytes.
Mismatch feedback (actual NASA03 gap)      Wrong extension/MIME reports detected format,
                                           response MIME and allowed/supplied suffixes;
                                           no rename, conversion or file creation.
Committed index receipt (trial04 matrix)   Independent read-only SQLite connection finds
                                           exact name/source/hash at receipt; fresh local
                                           search/open preserve catalog path and status;
                                           failed commit returns no receipt/row/file.

Command: python -m pytest -q tests/test_image_assets.py
Initial status: pending; tests use generated fixtures/local HTTP only, no public
downloads, model calls, fixture graders, or expected-image answers.
Implemented checks include delayed headers plus stalled HTTP/1.0 body; this
regression failed before the transport fix (0.446s for a0.25s total budget).
Abrupt process-kill recovery is explicitly outside exception-cleanup claims.
"""
from contextlib import closing, contextmanager
import builtins
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import socket
import sqlite3
import threading
import time

from PIL import Image
import pytest

from ledger import image_assets as assets
from ledger.image_assets import ImageLibrary


def raster(fmt='PNG', size=(7, 5), color='navy'):
    stream = io.BytesIO()
    Image.new('RGB', size, color).save(stream, format=fmt)
    return stream.getvalue()


@pytest.fixture
def download(monkeypatch):
    calls = []
    def install(raw=None, mime='image/png'):
        payload = raster() if raw is None else raw
        def fetch(url):
            calls.append(url)
            return payload, mime, 'https://cdn.example.test/final'
        monkeypatch.setattr(assets, '_download', fetch)
        return payload
    install.calls = calls
    return install


@pytest.mark.parametrize('fmt,extension,mime', [
    ('PNG', 'png', 'image/png'), ('JPEG', 'jpg', 'image/jpeg'),
    ('WEBP', 'webp', 'image/webp'), ('GIF', 'gif', 'image/gif')])
def test_original_bytes_reopen_and_metadata(tmp_path, download, monkeypatch, fmt, extension, mime):
    raw = download(raster(fmt), mime)
    library = ImageLibrary(tmp_path)
    saved = library.image_save('https://example.test/photo', f'Blue desk reference.{extension}',
                               'Café desk reference — selected by caller',
                               source_page='https://example.test/gallery', tags=['Desk', 'Café'])
    assert Path(saved['path']).read_bytes() == raw
    assert saved['sha256'] == hashlib.sha256(raw).hexdigest()
    assert (saved['width'], saved['height'], saved['format'], saved['frames']) == (7, 5, fmt, 1)
    assert saved['original_url'] == 'https://example.test/photo'
    assert saved['fetched_url'] == 'https://cdn.example.test/final'
    monkeypatch.setattr(assets, '_download', lambda *a: pytest.fail('Open must never fetch'))
    reopened = ImageLibrary(tmp_path).image_open(saved['asset_id'])
    assert reopened == {**saved, 'verified': True}
    assert 'preview_base64' not in reopened
    assert (tmp_path/'catalog.sqlite3').is_file()
    assert not list(tmp_path.glob('*.part'))


def test_catalog_receipt_matches_committed_sqlite_and_cold_local_reads(tmp_path, download, monkeypatch):
    raw=download();library=ImageLibrary(tmp_path)
    selected_url='https://example.test/original.png?version=2'
    selected_page='https://example.test/gallery/cedar'
    filename='Selected cedar reference.png'
    saved=library.image_save(selected_url,filename,'Caller-selected cedar reference',
                             source_page=selected_page,tags=['cedar'])
    catalog=Path(saved['catalog_path'])
    assert saved['cataloged'] is True and catalog==library.catalog.resolve()
    # Independent connection: success must mean a committed row visible outside
    # the writer, not merely an in-memory receipt or pending transaction.
    with closing(sqlite3.connect('file:'+str(catalog)+'?mode=ro',uri=True)) as db:
        row=db.execute('SELECT asset_id,filename_key,metadata_json FROM image_assets WHERE asset_id=?',
                       (saved['asset_id'],)).fetchone()
    stored=json.loads(row[2])
    assert row[0]==saved['asset_id'] and row[1]==filename.casefold()
    assert stored['filename']==filename
    assert stored['original_url']==selected_url and stored['source_page']==selected_page
    assert stored['fetched_url']=='https://cdn.example.test/final'
    assert stored['sha256']==hashlib.sha256(raw).hexdigest()==saved['sha256']
    assert Path(saved['path']).read_bytes()==raw
    monkeypatch.setattr(assets,'_download',lambda *a: pytest.fail('Cold local reads cannot fetch'))
    cold=ImageLibrary(tmp_path/'.')
    matches=cold.image_search('cedar')
    assert matches=={'assets':[saved],'total':1,'truncated':False}
    assert cold.image_open(saved['asset_id'])=={**saved,'verified':True}


def test_commit_failure_never_returns_catalog_receipt_or_new_row_file(tmp_path,download,monkeypatch):
    original_bytes=download();library=ImageLibrary(tmp_path)
    old=library.image_save('https://example.test/old','Existing.png','Existing image')
    original_db=library._db;returned_receipts=[]
    @contextmanager
    def fail_commit():
        with original_db() as db:
            yield db
            if db.in_transaction:
                raise RuntimeError('catalog commit failed after publication')
    monkeypatch.setattr(library,'_db',fail_commit)
    with pytest.raises(RuntimeError,match='catalog commit failed'):
        returned_receipts.append(library.image_save('https://example.test/new','New image.png','New image'))
    assert returned_receipts==[]
    assert not (tmp_path/'New image.png').exists() and not list(tmp_path.glob('*.part'))
    assert Path(old['path']).read_bytes()==original_bytes
    with closing(sqlite3.connect('file:'+str(library.catalog)+'?mode=ro',uri=True)) as db:
        rows=db.execute('SELECT asset_id,metadata_json FROM image_assets').fetchall()
    assert len(rows)==1 and rows[0][0]==old['asset_id']
    assert json.loads(rows[0][1])['original_url']=='https://example.test/old'


@pytest.mark.parametrize('filename', ['../escape.png', 'sub/image.png', r'sub\image.png',
                                     'C:photo.png', 'NUL.png', 'CON.jpg', 'COM1.webp',
                                     'photo.png ', 'photo.png.', 'photo.svg', 'photo.html'])
def test_unsafe_names_rejected_before_network(tmp_path, download, filename):
    download()
    with pytest.raises(ValueError):
        ImageLibrary(tmp_path).image_save('https://example.test/a', filename, 'Image')
    assert not download.calls


def test_duplicate_case_and_preexisting_file_never_overwrite(tmp_path, download):
    raw = download()
    library = ImageLibrary(tmp_path)
    library.image_save('https://example.test/a', 'Photo.png', 'First')
    with pytest.raises(FileExistsError):
        library.image_save('https://example.test/b', 'photo.PNG', 'Second')
    (tmp_path/'manual.png').write_bytes(b'outside catalog')
    with pytest.raises(FileExistsError):
        library.image_save('https://example.test/c', 'manual.png', 'Third')
    assert len(download.calls) == 1
    assert (tmp_path/'Photo.png').read_bytes() == raw
    assert (tmp_path/'manual.png').read_bytes() == b'outside catalog'


@pytest.mark.parametrize('kind', ['html', 'forged', 'truncated_png', 'truncated_jpeg',
                                 'truncated_gif', 'truncated_webp', 'mime', 'extension', 'animated'])
def test_bad_images_leave_no_file_or_catalog_row(tmp_path, download, kind):
    raw, mime, filename = raster(), 'image/png', 'Reference.png'
    if kind == 'html':raw = b'<html><body>not an image</body></html>'
    elif kind == 'forged':raw = b'\x89PNG\r\n\x1a\n' + b'not real pixels'*20
    elif kind.startswith('truncated_'):
        fmt = kind.split('_')[1].upper(); raw = raster(fmt)[:-8]
        mime, extensions = assets.FORMATS[fmt]; filename = 'Reference'+sorted(extensions)[0]
    elif kind == 'mime':mime = 'image/jpeg'
    elif kind == 'extension':filename = 'Reference.jpg'
    elif kind == 'animated':
        stream=io.BytesIO()
        Image.new('RGB',(3,3),'red').save(stream,format='GIF',save_all=True,
                                        append_images=[Image.new('RGB',(3,3),'blue')])
        raw,mime,filename=stream.getvalue(),'image/gif','Reference.gif'
    download(raw,mime)
    library=ImageLibrary(tmp_path)
    with pytest.raises((ValueError, OSError)):
        library.image_save('https://example.test/a',filename,'Candidate')
    assert library.image_search()['total']==0
    assert [p.name for p in tmp_path.iterdir()]==['catalog.sqlite3']


@pytest.mark.parametrize('fmt,mime,filename,expected_mime,allowed,supplied', [
    ('WEBP','image/webp','Observed-photo.jpg','image/webp','.webp','.jpg'),
    ('PNG','image/jpeg','Observed-photo.png','image/png','.png','.png')])
def test_mismatch_error_reports_actual_evidence_without_renaming(
        tmp_path,download,fmt,mime,filename,expected_mime,allowed,supplied):
    download(raster(fmt),mime);library=ImageLibrary(tmp_path)
    with pytest.raises(ValueError) as failure:
        library.image_save('https://example.test/photo.jpg',filename,'Selected photo')
    text=str(failure.value)
    assert f'detected format: {fmt}' in text
    assert f'response MIME: {mime}' in text
    assert f'required MIME: {expected_mime}' in text
    assert f'allowed extensions: {allowed}' in text
    assert f'supplied extension: {supplied}' in text
    assert library.image_search()['total']==0
    assert list(tmp_path.iterdir())==[library.catalog]


def test_decode_load_not_only_header_verify(tmp_path, download, monkeypatch):
    download(raster('JPEG'),'image/jpeg')
    original=Image.Image.load; calls=[]
    def load(image,*args,**kwargs):
        calls.append(image.size)
        return original(image,*args,**kwargs)
    monkeypatch.setattr(Image.Image,'load',load)
    ImageLibrary(tmp_path).image_save('https://example.test/a','Reference.jpg','Photo')
    assert (7,5) in calls


def test_missing_pillow_has_actionable_install_message(tmp_path, download, monkeypatch):
    download();original=builtins.__import__
    def missing(name,*args,**kwargs):
        if name=='PIL':raise ImportError('Pillow unavailable')
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',missing)
    with pytest.raises(RuntimeError,match=r"pip install 'ledger-agent\[images\]'"):
        ImageLibrary(tmp_path).image_save('https://example.test/a','Saved.png','Image')
    assert not (tmp_path/'Saved.png').exists()


def test_pixel_and_byte_bounds(tmp_path, download, monkeypatch):
    assert assets.MAX_BYTES==20*1024*1024 and assets.MAX_PIXELS==40_000_000
    raw=download(raster(size=(7,5)))
    monkeypatch.setattr(assets,'MAX_PIXELS',34)
    library=ImageLibrary(tmp_path)
    with pytest.raises(ValueError,match='megapixel'):
        library.image_save('https://example.test/a','Pixels.png','Pixels')
    monkeypatch.setattr(assets,'MAX_PIXELS',40_000_000)
    monkeypatch.setattr(assets,'MAX_BYTES',len(raw)-1)
    with pytest.raises(ValueError,match='byte limit'):
        library.image_save('https://example.test/a','Bytes.png','Bytes')
    assert library.image_search()['assets']==[]


def test_search_literal_unicode_bounded_and_restart(tmp_path,download,monkeypatch):
    download();library=ImageLibrary(tmp_path)
    for name,description,tags in [('Alpha.png','A Café reference',['BlÜe']),
                                  ('Beta.png',"Literal ' OR 1=1; --",['second']),
                                  ('Gamma.png','Third',['last'])]:
        library.image_save('https://example.test/a',name,description,tags=tags)
    library=ImageLibrary(tmp_path)
    assert library.image_search('CAFÉ')['assets'][0]['filename']=='Alpha.png'
    assert library.image_search('blüe')['total']==1
    assert library.image_search("' OR 1=1; --")['assets'][0]['filename']=='Beta.png'
    assert library.image_search('%')['total']==0
    limited=library.image_search(limit=2)
    assert limited['total']==3 and limited['truncated'] and len(limited['assets'])==2
    monkeypatch.setattr(assets,'SEARCH_BUDGET',1)
    assert library.image_search()=={'assets':[],'total':3,'truncated':True}


@pytest.mark.parametrize('limit',[True,0,-1,101,'2'])
def test_invalid_search_limit(tmp_path,limit):
    with pytest.raises(ValueError):ImageLibrary(tmp_path).image_search(limit=limit)


@pytest.mark.parametrize('damage',['corrupt','missing','catalog_dimensions','symlink'])
def test_open_checks_existing_bytes_and_scope(tmp_path,download,damage):
    download();library=ImageLibrary(tmp_path)
    saved=library.image_save('https://example.test/a','Saved.png','Saved')
    path=Path(saved['path'])
    if damage=='corrupt':path.write_bytes(raster(color='red'))
    elif damage=='missing':path.unlink()
    elif damage=='catalog_dimensions':
        with closing(sqlite3.connect(library.catalog)) as db, db:
            metadata=json.loads(db.execute('select metadata_json from image_assets').fetchone()[0]);metadata['width']=999
            db.execute('update image_assets set metadata_json=?',(json.dumps(metadata),))
    else:
        other=tmp_path/'other.png';other.write_bytes(path.read_bytes());path.unlink()
        try:path.symlink_to(other)
        except OSError:pytest.skip('Symlink creation unavailable in this Windows account')
    with pytest.raises((ValueError,FileNotFoundError)):
        library.image_open(saved['asset_id'])


def test_unknown_asset_and_no_path_guess(tmp_path):
    library=ImageLibrary(tmp_path)
    for value in ['../photo.png','0'*32,1]:
        with pytest.raises(ValueError):library.image_open(value)


def test_failed_catalog_write_cleans_own_staging(tmp_path,download):
    download();library=ImageLibrary(tmp_path)
    with closing(sqlite3.connect(library.catalog)) as db, db:
        db.execute("CREATE TRIGGER refuse_image BEFORE INSERT ON image_assets BEGIN SELECT RAISE(ABORT,'test failure'); END")
    with pytest.raises(sqlite3.IntegrityError,match='test failure'):
        library.image_save('https://example.test/a','Saved.png','Saved')
    assert list(tmp_path.iterdir())==[library.catalog]
    assert library.image_search()['total']==0


def test_transaction_failure_after_publish_rolls_back_own_file(tmp_path,download,monkeypatch):
    download();library=ImageLibrary(tmp_path);original=library._db
    @contextmanager
    def fail_commit():
        with original() as db:
            yield db
            if db.in_transaction:
                raise RuntimeError('simulated commit failure')
    monkeypatch.setattr(library,'_db',fail_commit)
    with pytest.raises(RuntimeError,match='commit failure'):
        library.image_save('https://example.test/a','Saved.png','Saved')
    assert list(tmp_path.iterdir())==[library.catalog]
    assert library.image_search()['total']==0


def test_publish_race_does_not_overwrite_existing_file(tmp_path,download,monkeypatch):
    download();library=ImageLibrary(tmp_path);original=assets.os.link
    def racing_link(source,destination):
        Path(destination).write_bytes(b'concurrent owner')
        return original(source,destination)
    monkeypatch.setattr(assets.os,'link',racing_link)
    with pytest.raises(FileExistsError):
        library.image_save('https://example.test/a','Saved.png','Saved')
    assert (tmp_path/'Saved.png').read_bytes()==b'concurrent owner'
    assert library.image_search()['total']==0
    assert not list(tmp_path.glob('*.part'))


@pytest.mark.parametrize('url',['file:///C:/photo.png','https://user:secret@example.test/a',
                              'https://example.test:0/a','https://example.test/a\r\nx:y'])
def test_invalid_urls_before_network(tmp_path,download,url):
    download()
    with pytest.raises(ValueError):ImageLibrary(tmp_path).image_save(url,'Saved.png','Saved')
    assert not download.calls


@pytest.mark.parametrize('address',['127.0.0.1','10.0.0.1','192.168.0.1','169.254.169.254','::1'])
def test_private_literal_rejected(address):
    with pytest.raises(ValueError,match='public'):
        assets._resolve_public(address,80,time.monotonic()+1)


def test_mixed_public_private_dns_rejected(monkeypatch):
    monkeypatch.setattr(socket,'getaddrinfo',lambda *a,**k:[
        (socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',80)),
        (socket.AF_INET,socket.SOCK_STREAM,6,'',('127.0.0.1',80))])
    with pytest.raises(ValueError,match='public'):
        assets._resolve_public('images.example.test',80,time.monotonic()+1)


def test_dns_wait_is_bounded(monkeypatch):
    def slow(*a,**k):time.sleep(.2);return []
    monkeypatch.setattr(socket,'getaddrinfo',slow)
    start=time.monotonic()
    with pytest.raises(TimeoutError):assets._resolve_public('slow.example.test',80,start+.02)
    assert time.monotonic()-start<.15


@pytest.fixture
def http_images(monkeypatch):
    raw=raster();seen=[];jpeg=raster('JPEG');webp=raster('WEBP')
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            seen.append({'path':self.path,'headers':dict(self.headers)})
            if self.path=='/slow':time.sleep(.4)
            if self.path=='/slowbody':time.sleep(.18)
            if self.path in ['/redirect','/private','/credentials']:
                destination={'/redirect':'/image','/private':'http://10.0.0.1/nope',
                             '/credentials':'http://user:secret@127.0.0.1/nope'}[self.path]
                self.send_response(302);self.send_header('Location',destination);self.end_headers();return
            body=raw;mime='text/html' if self.path=='/html' else 'image/png'
            if self.path=='/negotiated.jpg':
                # Reproduce a server's optional modern-codec representation.
                body,mime=(webp,'image/webp') if 'image/webp' in self.headers.get('Accept','') else (jpeg,'image/jpeg')
            self.send_response(200)
            self.send_header('Content-Type',mime)
            if self.path!='/chunkless':self.send_header('Content-Length',str(len(body)+(10 if self.path=='/truncated' else 0)))
            self.end_headers()
            if self.path=='/slowbody':time.sleep(.5)
            try:self.wfile.write(body)
            except OSError:pass  # deadline tests deliberately close the peer
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    original=assets._resolve_public
    def local_fixture(host,port,deadline):
        if host=='127.0.0.1' and port==server.server_port:return ['127.0.0.1']
        return original(host,port,deadline)
    monkeypatch.setattr(assets,'_resolve_public',local_fixture)
    try:yield f'http://127.0.0.1:{server.server_port}',raw,seen
    finally:server.shutdown();server.server_close();thread.join(timeout=2)


def test_real_http_redirect_original_bytes_proxy_off(tmp_path,http_images,monkeypatch):
    url,raw,seen=http_images
    monkeypatch.setenv('HTTP_PROXY','http://127.0.0.1:1')
    monkeypatch.setenv('HTTPS_PROXY','http://127.0.0.1:1')
    monkeypatch.setenv('ALL_PROXY','http://127.0.0.1:1')
    saved=ImageLibrary(tmp_path).image_save(url+'/redirect','Saved.png','Image')
    assert Path(saved['path']).read_bytes()==raw
    assert saved['original_url']==url+'/redirect' and saved['fetched_url']==url+'/image'
    assert [entry['path'] for entry in seen]==['/redirect','/image']
    assert all('Cookie' not in entry['headers'] and 'Authorization' not in entry['headers'] for entry in seen)


def test_image_request_uses_default_representation_without_codec_negotiation(tmp_path,http_images):
    url,raw,seen=http_images
    saved=ImageLibrary(tmp_path).image_save(url+'/negotiated.jpg','Observed-photo.jpg','Selected photo')
    assert saved['format']=='JPEG' and saved['mime']=='image/jpeg'
    assert Path(saved['path']).read_bytes()==raster('JPEG')
    assert saved['original_url']==saved['fetched_url']==url+'/negotiated.jpg'
    assert seen[-1]['headers']['Accept']=='*/*'


@pytest.mark.parametrize('path',['/private','/credentials','/html','/truncated'])
def test_real_http_invalid_responses_no_write(tmp_path,http_images,path):
    url,raw,seen=http_images;library=ImageLibrary(tmp_path)
    with pytest.raises((ValueError,OSError)):
        library.image_save(url+path,'Saved.png','Image')
    assert library.image_search()['total']==0 and not (tmp_path/'Saved.png').exists()
    assert len(seen)==1


@pytest.mark.parametrize('path',['/image','/chunkless'])
def test_http_byte_cap_with_and_without_length(tmp_path,http_images,monkeypatch,path):
    url,raw,seen=http_images;monkeypatch.setattr(assets,'MAX_BYTES',len(raw)-1)
    with pytest.raises(ValueError,match='byte limit'):
        ImageLibrary(tmp_path).image_save(url+path,'Saved.png','Image')
    assert not (tmp_path/'Saved.png').exists()


def test_slow_http_download_has_whole_request_deadline(tmp_path,http_images,monkeypatch):
    url,raw,seen=http_images;monkeypatch.setattr(assets,'TIMEOUT',.1)
    start=time.monotonic()
    with pytest.raises((TimeoutError,OSError)):
        ImageLibrary(tmp_path).image_save(url+'/slow','Saved.png','Image')
    assert time.monotonic()-start<1.5
    assert not (tmp_path/'Saved.png').exists()


def test_close_response_body_keeps_total_deadline_after_slow_headers(tmp_path,http_images,monkeypatch):
    # BaseHTTPRequestHandler defaults HTTP/1.0: getresponse detaches conn.sock.
    # A .25s total budget must not become .18s headers + .25s body timeout.
    url,raw,seen=http_images;monkeypatch.setattr(assets,'TIMEOUT',.25)
    start=time.monotonic()
    with pytest.raises((TimeoutError,OSError)):
        ImageLibrary(tmp_path).image_save(url+'/slowbody','Saved.png','Image')
    elapsed=time.monotonic()-start
    assert elapsed<.37, f'Whole download deadline exceeded: {elapsed:.3f}s'
    assert not (tmp_path/'Saved.png').exists()
