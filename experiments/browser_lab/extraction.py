"""Shared exact-field guidance and literal span evidence for Ledger memory.

Span evidence is derived from immutable observed text, never supplied by the
model. It proves literal support and preserves ambiguity; it does not decide
which punctuation semantically belongs to a requested field. Stored values
must not be normalized or silently repaired here.
"""
from __future__ import annotations


EXTRACTION_CONTRACT = '''Exact field extraction for remember:
Choose the requested field's value before copying it. For an address, name,
email or identifier, store the field fragment, not the surrounding explanation
or a sentence separator that only closes that explanation. Keep that surrounding
label/clause in source_quote so the value's boundaries can be checked in context.
Before calling remember, inspect the text immediately before and after your
candidate. A prose sentence's closing punctuation is not automatically part of
an address or other field fragment. Keep punctuation that belongs to the value,
including abbreviation periods such as St. or U.S., internal punctuation,
accents, line breaks and meaningful spaces. Do not trim punctuation globally.
For a sentence-valued preference, note or instruction, preserve the sentence's
own punctuation. Extract only the requested preference or note, not the other
customer details in the same message. Prefer an actually observed labeled field
value when one is available, while retaining its exact supporting source.
If the boundary is uncertain, inspect the full source or leave it unresolved;
do not invent a normalized value. Memory returns exact source spans and nearby
text for review; literal support alone does not prove correct field extraction.
'''


VALUE_KINDS = ('field_fragment', 'sentence_text')
PUNCTUATION_ROLES = ('none', 'part_of_value', 'outside_value')

MEMORY_REVIEW_CONTRACT = '''Memory writes use a candidate followed by your explicit review:
remember proposes a candidate; it does not store a fact. Its result contains the
exact candidate, supporting quote, and source text immediately before and after
the selected span. Inspect this evidence before calling commit_memory.
For commit_memory, supply candidate_id and your final exact value. Decide whether
the requested value is a field_fragment or sentence_text. Classify punctuation
at the value's ending as none, part_of_value, or outside_value, and give a brief
reason explaining the boundary in the source. This classification is your
judgment, not a verified conclusion from the storage tool. If the candidate
included surrounding prose or its separator, choose the narrower literal value;
if punctuation belongs to an abbreviation or the requested sentence, keep it.
The final value must still be an exact substring of that candidate's original
supporting quote. No tool trims or repairs your value. Only commit_memory stores
it as a fact. cancel_memory abandons an unresolved candidate without storing it.
After successful commits, do not propose or commit the same facts again. Pending
candidates are not completed memory writes. Completion remains your decision.
'''


def _positions(text, part):
    start = 0
    while True:
        position = text.find(part, start)
        if position < 0:
            return
        yield position
        start = position + 1


def describe_extraction(source_text, source_quote, value, *, limit=4, context_chars=80):
    """Return bounded, exact value spans supported by the quoted source text.

    Offsets count Unicode code points, as Python string slicing does. Repeated
    identical values keep distinct source positions rather than choosing one
    silently. ``matches_truncated`` signals additional distinct matches. No
    returned offset or adjacent context is model-generated.
    """
    if not isinstance(source_text, str):
        raise ValueError('Source text must be a string')
    if not isinstance(source_quote, str) or not source_quote.strip() or source_quote not in source_text:
        raise ValueError('Source quote must be an exact part of the cited incoming message')
    if not isinstance(value, str) or not value.strip() or value not in source_quote:
        raise ValueError('Fact value must have literal support in the exact source quote')
    if type(limit) is not int or not 1 <= limit <= 16:
        raise ValueError('Extraction match limit must be between 1 and 16')
    if type(context_chars) is not int or not 0 <= context_chars <= 256:
        raise ValueError('Extraction context size must be between 0 and 256')
    matches = []
    seen = set()
    truncated = False
    for quote_start in _positions(source_text, source_quote):
        for relative_start in _positions(source_quote, value):
            start = quote_start + relative_start
            end = start + len(value)
            if (start, end) in seen:
                continue
            seen.add((start, end))
            if len(matches) == limit:
                truncated = True
                break
            matches.append({'value_start': start, 'value_end': end,
                            'quote_start': quote_start, 'quote_end': quote_start + len(source_quote),
                            'before': source_text[max(0, start-context_chars):start],
                            'after': source_text[end:end+context_chars]})
        if truncated:
            break
    return {'offset_unit': 'unicode_code_points', 'matches': matches,
            'ambiguous': len(matches) > 1 or truncated, 'matches_truncated': truncated}
