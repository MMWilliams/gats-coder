"""Exact-origin credentials held only in a browser session's process memory.

This is not a credential vault or secure-memory-erasure facility. Redaction
covers known literal and common encoded forms, not arbitrary transformations.
No file, environment, network, model, browser or password-store access occurs.
"""
from __future__ import annotations

import html
import ipaddress
import json
import re
import unicodedata
from urllib.parse import quote, quote_plus, urlsplit


_ALIAS = re.compile(r'[A-Za-z0-9_.-]{1,40}\Z')
_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z')
_JS_WHITESPACE = re.compile(r'[\u0009-\u000d\u0020\u00a0\u1680\u2000-\u200a'
                            r'\u2028\u2029\u202f\u205f\u3000\ufeff]+')
_ORIGIN_ERROR = 'Use an exact HTTPS origin, or HTTP on a literal loopback address or localhost'


def canonical_origin(origin):
    """Canonicalize an origin only, without DNS or lossy hostname aliases.

    HTTPS may address any explicit host. Plain HTTP is restricted to localhost
    or literal loopback IPs. Paths other than /, URL credentials, query strings
    and fragments are forbidden. IDNA mappings must round-trip; the stdlib's
    transitional conversion of a different Unicode hostname is rejected.
    """
    if (not isinstance(origin, str) or not origin or len(origin) > 2048
            or any(ord(ch) <= 32 or ord(ch) == 127 for ch in origin)
            or any(ch in origin for ch in ('?', '#', '\\'))):
        raise ValueError(_ORIGIN_ERROR)
    try:
        parts = urlsplit(origin)
        if (parts.scheme not in ('https', 'http') or not parts.netloc or not parts.hostname
                or parts.username is not None or parts.password is not None
                or parts.path not in ('', '/') or parts.query or parts.fragment
                or parts.netloc.endswith(':') or '%' in parts.hostname):
            raise ValueError
        port = parts.port
        if port is not None and not 1 <= port <= 65535:
            raise ValueError
        host = parts.hostname
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            # Browsers interpret short/hex integer hosts as IPv4. Do not bind
            # a credential to a differently rendered numeric hostname.
            if re.fullmatch(r'(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*', host):
                raise ValueError
            unicode_host = unicodedata.normalize('NFC', host).lower()
            host = unicode_host.encode('idna').decode('ascii').lower()
            decoded = host.encode('ascii').decode('idna').lower()
            if any(ord(ch) > 127 for ch in unicode_host) and decoded != unicode_host:
                raise ValueError
            labels = host[:-1].split('.') if host.endswith('.') else host.split('.')
            if len(host) > 254 or not labels or any(not _LABEL.fullmatch(label) for label in labels):
                raise ValueError
            loopback = host == 'localhost'
            rendered_host = host
        else:
            mapped = getattr(address, 'ipv4_mapped', None)
            loopback = address.is_loopback or bool(mapped and mapped.is_loopback)
            rendered_host = f'[{address.compressed}]' if address.version == 6 else str(address)
        if parts.scheme == 'http' and not loopback:
            raise ValueError
        default_port = 443 if parts.scheme == 'https' else 80
        suffix = f':{port}' if port is not None and port != default_port else ''
        return f'{parts.scheme}://{rendered_host}{suffix}'
    except (ValueError, UnicodeError):
        # urllib/IDNA exceptions may echo the original hostname or port. Never
        # propagate their text into UI errors for a credential API.
        raise ValueError(_ORIGIN_ERROR) from None


def _alias(alias):
    if not isinstance(alias, str) or not _ALIAS.fullmatch(alias):
        raise ValueError('Credential alias must use 1 to 40 ASCII letters, digits, _, . or -')


def _value(value, field, maximum):
    if not isinstance(value, str) or not value or len(value) > maximum:
        raise ValueError(f'Credential {field} must be nonempty text of at most {maximum} characters')


def _variants(value):
    forms = {value}
    # Chromium/MCP text snapshots can trim displayed input values even though
    # the actual form receives the original spaces. Protect those echoes too.
    # Never add an empty alternative for an all-whitespace credential.
    trimmed = value.strip()
    if trimmed:
        forms.add(trimmed)
    # Pinned Playwright removes zero-width spaces/soft hyphens, then trims and
    # collapses EXACT ECMAScript whitespace. Python \s/strip also remove U+0085
    # and U+001C..U+001F, which JavaScript retains even at the value's boundaries.
    visible = re.sub(r'[\u200b\u00ad]', '', value)
    accessible = _JS_WHITESPACE.sub(' ', visible).strip(' ')
    python_accessible = re.sub(r'[\s\ufeff]+', ' ', visible).strip()
    forms.update(form for form in (accessible, python_accessible) if form)
    variants = set()
    for form in forms:
        escaped = html.escape(form, quote=True)
        variants.update({form, json.dumps(form, ensure_ascii=True)[1:-1],
                         json.dumps(form, ensure_ascii=False)[1:-1],
                         quote(form, errors='surrogatepass'),
                         quote(form, safe='', errors='surrogatepass'),
                         quote_plus(form, safe='', errors='surrogatepass'),
                         escaped, html.escape(form, quote=False),
                         escaped.replace('&#x27;', '&#39;').replace('&quot;', '&#34;')})
    return variants


def _literal_pattern(value):
    # Percent-escape hex digits are case-insensitive, while the secret's
    # ordinary text remains case-sensitive.
    return re.sub(r'%([a-fA-F0-9]{2})',
                  lambda match: '%' + ''.join(f'[{ch.lower()}{ch.upper()}]' if ch.isalpha() else ch
                                               for ch in match.group(1)), re.escape(value))


def _redact_with_pattern(pattern, text):
    if not isinstance(text, str):
        raise ValueError('Credential redaction accepts text only')
    if pattern is None:
        return text
    # Even a one-character credential must not reappear in the marker.
    marker = next((candidate for candidate in ('[REDACTED]', '<hidden>', '***', '')
                   if not pattern.search(candidate)), '')
    result = pattern.sub(lambda match: marker, text)
    # A marker/boundary can accidentally form another known value. Removal
    # strictly shortens the output, so this cleanup always terminates.
    while pattern.search(result):
        result = pattern.sub('', result)
    return result


class SessionCredentials:
    """Aliases expose destinations; only the trusted fill path resolves values."""
    def __init__(self):
        self._entries = {}
        self._redaction = None

    def add(self, alias, origin, username, password):
        _alias(alias)
        if alias in self._entries:
            raise ValueError('Credential alias already exists in this session')
        _value(username, 'username', 512)
        _value(password, 'password', 4096)
        canonical = canonical_origin(origin)
        # Construct everything before mutation, so an invalid add cannot leave
        # a partially installed credential or redaction policy.
        entries = {**self._entries, alias: (canonical, username, password)}
        variants = {variant for _, user, secret in entries.values()
                    for value in (user, secret) for variant in _variants(value)}
        redaction = re.compile('|'.join(_literal_pattern(value)
                                       for value in sorted(variants, key=lambda value: (-len(value), value))))
        self._entries = entries
        self._redaction = redaction

    def listing(self):
        return {'credentials': [{'alias': alias, 'origin': self._entries[alias][0]}
                                for alias in sorted(self._entries)]}

    def resolve(self, alias, field):
        _alias(alias)
        if field not in ('username', 'password'):
            raise ValueError('Credential field must be username or password')
        if alias not in self._entries:
            raise ValueError('Credential alias is unavailable in this session')
        entry = self._entries[alias]
        return entry[0], entry[1 if field == 'username' else 2]

    def redact(self, text):
        return _redact_with_pattern(self._redaction, text)

    def redactor(self):
        """Snapshot the current masking policy without retaining this manager.

        The caller may keep this callable across clear() to mask old echoed or
        pasted values. It retains only the compiled policy, not aliases, origin
        bindings or a resolver; its owner must discard it at session shutdown.
        """
        pattern = self._redaction
        def mask(text):
            return _redact_with_pattern(pattern, text)
        return mask

    def clear(self):
        self._entries.clear()
        self._redaction = None

    def __len__(self):
        return len(self._entries)

    def __repr__(self):
        return self.redact(f'<SessionCredentials entries={len(self)}>')
