"""Deterministic repair of malformed local-model tool calls.

Open models often send the right call in the wrong shape: a trailing comma, a
number as a string, a single value where a list belongs. Re-asking costs a
full model round trip, so the decoder reshapes what the model sent when the
schema makes the fix unambiguous. Nothing here invents a value, and the caller
accepts a repair only if the result passes the full original validation
(after Command Code, Hermes Agent and opencode; see HARNESS_STUDY.md).
"""
import json
import re

_CONTROL_ESCAPES = {'\n': '\\n', '\r': '\\r', '\t': '\\t'}
_NUMBER = re.compile(r'-?(0|[1-9]\d*)(\.\d+)?([eE][-+]?\d+)?')
_AUTOLINK = re.compile(r'\[([^\[\]]+)\]\(([^()\s]+)\)')


def _strict(text):
    def no_duplicates(pairs):
        if len({key for key, _ in pairs}) != len(pairs):
            raise ValueError('Duplicate JSON object key')
        return dict(pairs)
    def no_constant(value):
        raise ValueError('Nonfinite JSON number')
    return json.loads(text, object_pairs_hook=no_duplicates, parse_constant=no_constant)


def repair_text(content):
    """(value, notes) for JSON text that fails a strict parse only on syntax
    noise, else None.

    Escapes raw control characters inside strings, drops trailing commas and
    trims text after the first complete object. Output that ends inside a
    string or an open object was cut off, and closing it would invent the
    rest, so it is never repaired.
    """
    text = content.strip()
    if not text.startswith('{'):
        return None
    out, notes = [], set()
    depth, in_string, escaped, end = 0, False, False, None
    for index, char in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                in_string = False
            elif ord(char) < 0x20:
                char = _CONTROL_ESCAPES.get(char, f'\\u{ord(char):04x}')
                notes.add('escaped a raw control character inside a string')
            out.append(char)
            continue
        if char == '"':
            in_string = True
        elif char in '{[':
            depth += 1
        elif char in '}]':
            trimmed = ''.join(out).rstrip()
            if trimmed.endswith(','):
                out = list(trimmed[:-1])
                notes.add('removed a trailing comma')
            depth -= 1
        out.append(char)
        if depth == 0:
            end = index + 1
            break
    if in_string or end is None:
        return None
    if text[end:].strip():
        notes.add('removed text after the JSON object')
    try:
        value = _strict(''.join(out))
    except ValueError:
        return None
    return (value, sorted(notes)) if notes else None


def _types(schema):
    kind = schema.get('type') if isinstance(schema, dict) else None
    return set(kind if isinstance(kind, list) else [kind] if kind else [])


def _has_type(value, kinds):
    checks = {'object': lambda v: isinstance(v, dict), 'array': lambda v: isinstance(v, list),
              'string': lambda v: isinstance(v, str), 'boolean': lambda v: type(v) is bool,
              'null': lambda v: v is None,
              'number': lambda v: type(v) in (int, float),
              'integer': lambda v: type(v) is int or (type(v) is float and v.is_integer())}
    return any(checks[k](value) for k in kinds if k in checks)


def _coerce(value, schema):
    """(new value, note) for one argument whose JSON type is wrong, else None."""
    kinds = _types(schema)
    if not kinds or _has_type(value, kinds):
        if 'string' in kinds and isinstance(value, str):
            link = _AUTOLINK.fullmatch(value)
            if link and link.group(2) in (link.group(1), 'mailto:' + link.group(1)):
                return link.group(1), 'markdown link -> plain text'
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if kinds & {'object', 'array'} and stripped[:1] in '{[':
            try:
                parsed = _strict(stripped)
            except ValueError:
                parsed = None
            if parsed is not None and _has_type(parsed, kinds):
                return parsed, 'JSON string -> ' + ('object' if isinstance(parsed, dict) else 'array')
            return None  # meant as JSON but broken: wrapping it would change its meaning
        if kinds & {'number', 'integer'} and _NUMBER.fullmatch(stripped):
            number = float(stripped) if any(c in stripped for c in '.eE') else int(stripped)
            if _has_type(number, kinds):
                return number, 'number string -> number'
        if 'boolean' in kinds and stripped in ('true', 'false'):
            return stripped == 'true', 'boolean string -> boolean'
    if 'array' in kinds and not isinstance(value, list) and value is not None:
        item = schema.get('items')
        if not isinstance(item, dict) or not _types(item) or _has_type(value, _types(item)):
            return [value], 'single value -> one-item list'
    return None


def repair_call(value, tools):
    """(call, notes) for a JSON tool call reshaped toward its offered tool's
    schema, else None. The caller must validate the result in full."""
    if not isinstance(value, dict) or set(value) != {'tool', 'arguments'}:
        return None
    functions = {tool['function']['name']: tool['function'] for tool in tools}
    name, arguments, notes = value['tool'], value['arguments'], []
    if not isinstance(name, str):
        return None
    if name not in functions:
        key = re.sub(r'[\s\-]+', '_', name.strip()).lower()
        matches = [offered for offered in functions if offered.lower() == key]
        if len(matches) != 1:
            return None
        notes.append(f'tool name {name!r} -> {matches[0]!r}')
        name = matches[0]
    if isinstance(arguments, str):
        try:
            arguments = _strict(arguments)
        except ValueError:
            return None
        notes.append('arguments JSON string -> object')
    if not isinstance(arguments, dict):
        return None
    schema = functions[name].get('parameters') or {}
    properties, required = schema.get('properties', {}), set(schema.get('required', []))
    repaired = {}
    for key, argument in arguments.items():
        field = properties.get(key)
        if argument is None and key not in required and 'null' not in _types(field):
            notes.append(f'{name}.{key}: dropped null optional argument')
            continue
        fixed = _coerce(argument, field) if isinstance(field, dict) else None
        if fixed is not None:
            argument = fixed[0]
            notes.append(f'{name}.{key}: {fixed[1]}')
        repaired[key] = argument
    return ({'tool': name, 'arguments': repaired}, notes) if notes else None
