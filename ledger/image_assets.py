"""Durable, verified original raster images; no model or browser dependency.

Only the caller selects URLs, names, descriptions and tags. Verification proves
file integrity/format, not that an image depicts the caller's description.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import http.client
import io
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import socket
import sqlite3
import ssl
import stat
import tempfile
import threading
import time
from urllib.parse import quote, urljoin, urlsplit
import warnings


MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 40_000_000
TIMEOUT = 30
SEARCH_BUDGET = 24_000
FORMATS = {'JPEG': ('image/jpeg', {'.jpg', '.jpeg'}),
           'PNG': ('image/png', {'.png'}),
           'WEBP': ('image/webp', {'.webp'}),
           'GIF': ('image/gif', {'.gif'})}


def _text(value, label, maximum, *, empty=False):
    if not isinstance(value, str) or len(value) > maximum or (not empty and not value.strip()):
        raise ValueError(f'{label} must be text of {0 if empty else 1} to {maximum} characters')
    return value


def _filename(value):
    # Same constrained basename policy as browser.safe_filename, without a
    # circular browser import. Extensions are independently checked below.
    if (not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,119}', value)
            or value.endswith(('.', ' ')) or value.split('.')[0].upper() in
            {'CON', 'PRN', 'AUX', 'NUL', *[f'COM{i}' for i in range(10)], *[f'LPT{i}' for i in range(10)]}):
        raise ValueError('Use a simple image filename without directories or reserved names')
    if Path(value).suffix.lower() not in {ext for _, exts in FORMATS.values() for ext in exts}:
        raise ValueError('Image filename must end in .jpg, .jpeg, .png, .webp or .gif')
    return value


def _url(value):
    _text(value, 'URL', 4096)
    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in value):
        raise ValueError('URL must not contain whitespace or control characters')
    parts = urlsplit(value)
    if parts.scheme not in {'http', 'https'} or not parts.hostname or parts.username is not None or parts.password is not None:
        raise ValueError('Use a public HTTP(S) URL without credentials')
    if '%' in parts.hostname or not 1 <= (parts.port if parts.port is not None else (443 if parts.scheme == 'https' else 80)) <= 65535:
        raise ValueError('Invalid URL port')
    return parts


def _remaining(deadline):
    value = deadline - time.monotonic()
    if value <= 0:
        raise TimeoutError('Image download exceeded its time limit')
    return value


def _resolve_public(host, port, deadline):
    """Bound DNS waiting and retain validated addresses for the connection."""
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        result = queue.Queue(maxsize=1)
        def resolve():
            try:
                result.put((socket.getaddrinfo(host, port, type=socket.SOCK_STREAM), None))
            except Exception as exc:
                result.put((None, exc))
        threading.Thread(target=resolve, daemon=True).start()
        try:
            addresses, error = result.get(timeout=_remaining(deadline))
        except queue.Empty as exc:
            raise TimeoutError('Image DNS resolution exceeded its time limit') from exc
        if error:
            raise ValueError('Image host could not be resolved') from error
        ips = list(dict.fromkeys(entry[4][0] for entry in addresses))
    else:
        ips = [str(literal)]
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise ValueError('Image URL must resolve only to public global addresses')
    # Prefer IPv4 when both are offered; the chosen IP is pinned, not resolved
    # a second time by an HTTP redirect/proxy handler.
    return sorted(ips, key=lambda ip: ':' in ip)


def _download(url):
    """Direct GET, no cookies/proxies, pinned public DNS and bounded redirects."""
    deadline = time.monotonic() + TIMEOUT
    current = url
    for redirect in range(6):
        parts = _url(current)
        host = parts.hostname.encode('idna').decode('ascii')
        port = parts.port or (443 if parts.scheme == 'https' else 80)
        addresses = _resolve_public(host, port, deadline)
        conn = http.client.HTTPConnection(host, port, timeout=_remaining(deadline))
        transport = {'socket': None}
        def abort(transport=transport):
            # HTTP/1.0 / Connection: close detaches conn.sock after headers,
            # while response.fp still reads it. Keep the actual transport.
            active_socket = transport['socket']
            if active_socket:
                try:
                    active_socket.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                active_socket.close()
        timer = threading.Timer(_remaining(deadline), abort)
        timer.daemon = True
        timer.start()
        response = None
        try:
            conn.sock = socket.create_connection((addresses[0], port), timeout=_remaining(deadline))
            transport['socket'] = conn.sock
            if parts.scheme == 'https':
                conn.sock = ssl.create_default_context().wrap_socket(conn.sock, server_hostname=host,
                                                                    do_handshake_on_connect=False)
                transport['socket'] = conn.sock
                conn.sock.settimeout(_remaining(deadline))
                conn.sock.do_handshake()
            target = quote(parts.path or '/', safe="/%:@!$&'()*+,;=-._~")
            if parts.query:
                target += '?' + quote(parts.query, safe="/%?:@!$&'()*+,;=-._~")
            conn.request('GET', target, headers={'User-Agent': 'Ledger image library/1',
                         # Ask for the server's default representation rather
                         # than explicitly advertising optional codec conversion.
                         'Accept': '*/*', 'Accept-Encoding': 'identity'})
            response = conn.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader('Location')
                if not location or redirect == 5:
                    raise ValueError('Image redirect is missing or exceeds the redirect limit')
                current = urljoin(current, location)
                continue
            if response.status != 200:
                raise ValueError(f'Image download returned HTTP {response.status}')
            if response.getheader('Content-Encoding', 'identity').lower() not in {'', 'identity'}:
                raise ValueError('Encoded image responses are not supported')
            mime = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
            if mime not in {entry[0] for entry in FORMATS.values()}:
                raise ValueError('Response Content-Type is not a supported image')
            length = response.getheader('Content-Length')
            if length is not None:
                try:
                    length = int(length)
                except ValueError as exc:
                    raise ValueError('Invalid image Content-Length') from exc
                if length < 0 or length > MAX_BYTES:
                    raise ValueError('Image exceeds the 20 MiB byte limit')
            chunks, size = [], 0
            while not response.isclosed():
                if transport['socket']:
                    transport['socket'].settimeout(_remaining(deadline))
                _remaining(deadline)
                chunk = response.read1(min(65536, MAX_BYTES + 1 - size))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError('Image exceeds the 20 MiB byte limit')
            if length is not None and size != length:
                raise ValueError('Image response was truncated')
            _remaining(deadline)
            return b''.join(chunks), mime, current
        finally:
            timer.cancel()
            if response is not None:
                response.close()
            conn.close()
    raise ValueError('Image redirect limit exceeded')


def _verify(raw, filename, mime):
    try:
        from PIL import Image, ImageFile
    except ImportError as exc:
        raise RuntimeError("Pillow is required. Install image support with pip install 'ledger-agent[images]'") from exc
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError('Image is empty or exceeds the 20 MiB byte limit')
    if ImageFile.LOAD_TRUNCATED_IMAGES:
        raise RuntimeError('Strict Pillow decoding is required; truncated-image loading is enabled')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                fmt = image.format
                if fmt not in FORMATS:
                    raise ValueError('Unsupported raster image format')
                expected_mime, extensions = FORMATS[fmt]
                if mime != expected_mime or Path(filename).suffix.lower() not in extensions:
                    raise ValueError('Image format, MIME type and filename extension must agree; '
                                     f'detected format: {fmt}; response MIME: {mime}; '
                                     f'required MIME: {expected_mime}; '
                                     f'allowed extensions: {", ".join(sorted(extensions))}; '
                                     f'supplied extension: {Path(filename).suffix}. '
                                     'No conversion or automatic renaming was performed.')
                width, height = image.size
                if width < 1 or height < 1 or width * height > MAX_PIXELS:
                    raise ValueError('Image exceeds the 40 megapixel limit')
                # is_animated only needs to detect a second frame; asking GIF
                # for its complete frame count would scan a hostile long file.
                if getattr(image, 'is_animated', False):
                    raise ValueError('Animated or multi-frame images are not supported')
                image.verify()
            # verify() alone does not decode JPEG pixels. Reopen and load all
            # pixels after verifying the single-frame container.
            with Image.open(io.BytesIO(raw)) as image:
                image.load()
            if fmt == 'JPEG' and not raw.endswith(b'\xff\xd9'):
                raise ValueError('Truncated JPEG ending')
            if fmt == 'PNG' and not raw.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82'):
                raise ValueError('Truncated PNG ending')
            if fmt == 'GIF' and not raw.endswith(b';'):
                raise ValueError('Truncated GIF ending')
            if fmt == 'WEBP' and (raw[:4] != b'RIFF' or int.from_bytes(raw[4:8], 'little') + 8 != len(raw)):
                raise ValueError('Truncated WebP container')
    except (OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError('Image bytes failed full verification/decoding') from exc
    return {'format': fmt, 'mime': expected_mime, 'width': width, 'height': height, 'frames': 1,
            'byte_size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


class ImageLibrary:
    """SQLite catalog and original files in one explicitly configured folder.

    Exceptions roll back this save's row/file. An abrupt process termination
    between file publication and DB commit can leave a complete uncatalogued
    file; subsequent saves refuse to overwrite it. This is not a filesystem/DB
    distributed transaction or an automatic orphan-recovery mechanism.
    """
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.catalog = self.directory / 'catalog.sqlite3'
        if self.catalog.is_symlink() or self.catalog.exists() and not self.catalog.is_file():
            raise ValueError('Image catalog must be a regular local file')
        with self._db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS image_assets (asset_id INTEGER PRIMARY KEY AUTOINCREMENT, '
                       'filename_key TEXT NOT NULL UNIQUE, metadata_json TEXT NOT NULL)')

    @contextmanager
    def _db(self):
        if self.catalog.is_symlink() or self.catalog.resolve().parent != self.directory:
            raise ValueError('Image catalog must remain inside its library')
        db = sqlite3.connect(self.catalog, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def _metadata(self, row):
        return self._catalog_receipt(json.loads(row[0]))

    def _catalog_receipt(self, metadata):
        # Derived evidence from a committed row, never model-authored metadata.
        # A save calls this only after its SQLite transaction has committed.
        return {**metadata, 'path': str(self.directory / _filename(metadata['filename'])),
                'catalog_path': str(self.catalog.resolve()), 'cataloged': True}

    def image_save(self, url, filename, description, source_page='', tags=None):
        _url(url)
        _filename(filename)
        _text(description, 'description', 2000)
        _text(source_page, 'source_page', 4096, empty=True)
        if source_page:
            _url(source_page)  # provenance only; never fetched here
        tags = [] if tags is None else tags
        if not isinstance(tags, list) or len(tags) > 20:
            raise ValueError('tags must be an array of at most 20 strings')
        for tag in tags:
            _text(tag, 'tag', 80)
        target = self.directory / filename
        with self._db() as db:
            if target.exists() or target.is_symlink() or db.execute('SELECT 1 FROM image_assets WHERE filename_key=?', (filename.casefold(),)).fetchone():
                raise FileExistsError('Image filename already exists; choose a new filename')
        raw, mime, fetched_url = _download(url)
        details = _verify(raw, filename, mime)
        metadata = {'filename': filename, 'description': description,
                    'source_page': source_page, 'tags': list(tags), 'original_url': url,
                    'fetched_url': fetched_url, 'saved_at': datetime.now(timezone.utc).isoformat(), **details}
        temporary = None
        published = False
        identity = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.directory, prefix='.image-', suffix='.part', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            with self._db() as db:
                db.execute('BEGIN IMMEDIATE')
                inserted = db.execute('INSERT INTO image_assets(filename_key,metadata_json) VALUES(?,?)',
                                      (filename.casefold(), json.dumps(metadata, ensure_ascii=False)))
                metadata['asset_id'] = inserted.lastrowid
                db.execute('UPDATE image_assets SET metadata_json=? WHERE asset_id=?',
                           (json.dumps(metadata, ensure_ascii=False), metadata['asset_id']))
                # Linking is atomic and exclusive; unlike replace(), it never
                # overwrites a pre-existing file or symlink, even in a race.
                os.link(temporary, target)
                published = True
                info = target.stat()
                identity = (info.st_dev, info.st_ino)
        except Exception:
            if published and target.exists():
                info = target.lstat()
                if (info.st_dev, info.st_ino) == identity:
                    target.unlink()
            raise
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return self._catalog_receipt(metadata)

    def image_search(self, query='', limit=20):
        _text(query, 'query', 500, empty=True)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError('limit must be an integer from 1 to 100')
        assets, total, used = [], 0, 0
        term = query.casefold()
        with self._db() as db:
            for row in db.execute('SELECT metadata_json FROM image_assets ORDER BY filename_key,asset_id'):
                item = self._metadata(row)
                text = '\n'.join([item['filename'], item['description'], *item['tags']]).casefold()
                if term not in text:
                    continue
                total += 1
                size = len(json.dumps(item, ensure_ascii=False))
                if len(assets) < limit and used + size <= SEARCH_BUDGET:
                    assets.append(item)
                    used += size
        return {'assets': assets, 'total': total, 'truncated': len(assets) < total}

    def image_open(self, asset_id):
        if isinstance(asset_id, bool) or not isinstance(asset_id, int) or asset_id < 1:
            raise ValueError('asset_id must be an existing image-library ID')
        with self._db() as db:
            row = db.execute('SELECT metadata_json FROM image_assets WHERE asset_id=?', (asset_id,)).fetchone()
        if row is None:
            raise ValueError('Image asset was not found in this library')
        metadata = self._metadata(row)
        path = Path(metadata['path'])
        info = path.lstat()  # missing file is an honest error, never a redownload
        if not stat.S_ISREG(info.st_mode) or path.is_symlink() or path.resolve().parent != self.directory:
            raise ValueError('Stored image must remain a regular file in its library')
        if info.st_size > MAX_BYTES:
            raise ValueError('Stored image exceeds its byte limit')
        with path.open('rb') as stream:
            raw = stream.read(MAX_BYTES + 1)
        if hashlib.sha256(raw).hexdigest() != metadata['sha256']:
            raise ValueError('Stored image SHA-256 does not match its catalog')
        verified = _verify(raw, metadata['filename'], metadata['mime'])
        if any(metadata.get(key) != value for key, value in verified.items()):
            raise ValueError('Stored image metadata does not match its decoded bytes')
        return {**metadata, 'verified': True}
