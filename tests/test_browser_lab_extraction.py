"""Shared extraction contract and immutable literal-span evidence checks.

Acceptance is defined in docs/browser-extraction-verification.md. These tests
verify the source/persistence boundary, not model semantic accuracy. In
particular, literal support may hold for two different candidate field spans;
the unchanged model probe must decide whether extraction itself is correct.
"""
from pathlib import Path

import pytest

from experiments.browser_lab.extraction import EXTRACTION_CONTRACT, describe_extraction
from experiments.browser_lab.memory import MemoryStore


SITE = 'http://127.0.0.1:8877'
TASK = 'extraction-test'
HANDLE = 'sam.west'


def test_field_fragment_span_exposes_actual_surrounding_sentence_punctuation():
    source = 'Address: 18 Oak Road. Preference: Leave it at reception.'
    quote = 'Address: 18 Oak Road.'
    value = '18 Oak Road'
    result = describe_extraction(source, quote, value)
    assert result['offset_unit'] == 'unicode_code_points'
    assert result['ambiguous'] is False and result['matches_truncated'] is False
    match = result['matches'][0]
    assert source[match['value_start']:match['value_end']] == value
    assert source[match['quote_start']:match['quote_end']] == quote
    assert match['before'] == 'Address: '
    assert match['after'] == '. Preference: Leave it at reception.'


def test_literal_evidence_does_not_silently_repair_or_claim_semantic_boundaries():
    source = 'Address: 18 Oak Road. Preference: Leave it at reception.'
    # Both are literal source spans; source support cannot adjudicate this
    # semantic boundary, and must not silently strip the model's final period.
    for candidate in ('18 Oak Road', '18 Oak Road.'):
        result = describe_extraction(source, source, candidate)
        match = result['matches'][0]
        assert source[match['value_start']:match['value_end']] == candidate
        assert 'semantic_verified' not in result


@pytest.mark.parametrize('key,value', [
    ('Address', '42 St. James St.'),
    ('Organization', 'A.B. Tools, Inc.'),
    ('Country abbreviation', 'U.S.'),
    ('Delivery preference', 'Please ring once.'),
    ('Notes', 'Keep “blue” seal intact.\nEntrée côté cour\t(two spaces  here)'),
])
def test_meaningful_punctuation_and_unicode_survive_store_and_reopen(tmp_path,key,value):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    text = f'{key}: {value} Keep this value with the current contact.'
    source = store.observe_message(SITE,TASK,HANDLE,'source-1',text,sender='Sam Park')
    saved = store.remember(SITE,TASK,HANDLE,key,value,source['id'],text)
    retrieved = MemoryStore(store.path).retrieve(SITE,HANDLE,query=key,task_id=TASK)['facts'][0]
    assert saved['value'].encode('utf-8') == retrieved['value'].encode('utf-8') == value.encode('utf-8')
    assert saved['source_quote'] == retrieved['source_quote'] == text
    assert saved['extraction'] == retrieved['extraction']
    for match in retrieved['extraction']['matches']:
        assert text[match['value_start']:match['value_end']] == value
        assert text[match['quote_start']:match['quote_end']] == text


def test_unicode_offsets_are_code_points_and_context_is_exact():
    value = '6 Allée Ω, Québec'
    prefix = '👤 Coordonnées: '
    source = prefix + value + '. Next sentence.'
    result = describe_extraction(source,source,value,context_chars=5)
    match = result['matches'][0]
    assert match['value_start'] == len(prefix)
    assert match['value_end'] == len(prefix + value)
    assert match['before'] == prefix[-5:]
    assert match['after'] == '. Nex'


def test_repeated_literal_values_are_explicit_and_a_broader_quote_disambiguates():
    source = 'Earlier: West gate. Updated: West gate.'
    repeated = describe_extraction(source,'West gate','West gate')
    assert repeated['ambiguous'] is True
    assert [m['value_start'] for m in repeated['matches']] == [9,29]
    narrowed = describe_extraction(source,'Updated: West gate.','West gate')
    assert narrowed['ambiguous'] is False
    assert narrowed['matches'][0]['value_start'] == 29


def test_overlapping_supporting_quotes_do_not_duplicate_the_same_value_position():
    result = describe_extraction('aaaa','aaa','aa')
    assert [(m['value_start'],m['value_end']) for m in result['matches']] == [(0,2),(1,3),(2,4)]
    assert result['ambiguous'] is True and result['matches_truncated'] is False


def test_repeated_source_matches_are_bounded_with_explicit_truncation():
    source = 'West gate; ' * 2000
    result = describe_extraction(source,'West gate','West gate',limit=3,context_chars=20)
    assert len(result['matches']) == 3
    assert result['ambiguous'] is True and result['matches_truncated'] is True
    assert all(len(m['before']) <= 20 and len(m['after']) <= 20 for m in result['matches'])


@pytest.mark.parametrize('quote,value,error', [
    ('Invented quote','West gate','quote'),
    ('Deliver to West gate.','Invented value','literal'),
    ('','West gate','quote'),
    ('Deliver to West gate.','','literal'),
])
def test_unsupported_quote_or_value_cannot_produce_span_evidence(quote,value,error):
    with pytest.raises(ValueError,match=error):
        describe_extraction('Deliver to West gate.',quote,value)


def test_memory_rejects_unsupported_fact_before_committing_any_row(tmp_path):
    store = MemoryStore(tmp_path / 'memory.sqlite3')
    source = store.observe_message(SITE,TASK,HANDLE,'s1','Deliver to West gate.')
    with pytest.raises(ValueError,match='literal'):
        store.remember(SITE,TASK,HANDLE,'Address','North gate',source['id'],source['text'])
    assert store.retrieve(SITE,HANDLE)['facts'] == []


def test_browser_worker_and_probe_use_the_identical_shared_contract():
    from experiments.browser_lab import prompt_only, reliable
    from experiments import browser_memory_recall
    assert reliable.SYSTEM.count(EXTRACTION_CONTRACT) == 1
    assert prompt_only.protocol().count(EXTRACTION_CONTRACT) == 1
    assert browser_memory_recall.SYSTEM.count(EXTRACTION_CONTRACT) == 1
    # The helper changes a live dependency: the probe must freeze it too.
    assert any(Path(path).name == 'extraction.py' for path in browser_memory_recall.fingerprint())
