"""Verification matrix before implementation (provided-login plan).

Exact credential values / user: synthetic whitespace/Unicode values resolve
unchanged, bounds512/4096 and field/alias checks reject without echoing values.
Recipient origin / docs/browser-login-verification.md: HTTPS or loopback HTTP;
IDNA/IPv6/default-port canonical equality, unsafe URL components rejected.
Privacy / session contract: listing contains alias+origin only; repr/errors have
no values; raw/JSON/URL/HTML variants including short values redact longest first.
Observed Chromium snapshot boundary: trimmed username/password and their escaped
forms redact too; stored/fill values keep exact spaces; whitespace-only values
must not create an empty regex or match unrelated text.
Pinned Playwright coreBundle normalizeWhiteSpace (MCP0.0.84/core1.65.0-alpha-
2026-10-30): remove U+200B/U+00AD, collapse whitespace including U+FEFF and trim;
protect this nonempty rendered form and encodings, preserving stored originals.
Exact ECMAScript whitespace excludes Python's U+0085/U+001C..U+001F extras:
Node-confirmed interior/boundary cases retain those characters while collapsing
double ASCII spaces; redact the entire exact rendered value and its encodings.
Session lifetime / no vault: clear removes entries/redaction state; independent
instances cannot resolve each other's alias; no file/environment operations.
Clear-boundary privacy / browser-chat lifecycle: captured public redactor policy
continues masking known raw/rendered/escaped values after manager.clear(), while
aliases become unresolvable; policy retains no manager and acquires no new values.

Command: python -m pytest -q tests/test_browser_credentials.py -W error
Initial baseline: module is absent; collection must fail before implementation.
All credentials in these tests are synthetic. No browser/login/model/network use.
"""
import html
import gc
import json
import weakref
from urllib.parse import quote, quote_plus

import pytest

from ledger.browser_credentials import SessionCredentials, canonical_origin


@pytest.mark.parametrize('provided,expected', [
    ('https://EXAMPLE.test/', 'https://example.test'),
    ('https://example.test:443', 'https://example.test'),
    ('https://example.test:8443/', 'https://example.test:8443'),
    ('https://bücher.example/', 'https://xn--bcher-kva.example'),
    ('https://XN--BCHER-KVA.example', 'https://xn--bcher-kva.example'),
    ('https://[2001:0db8:0000:0000:0000:0000:0000:0001]:443/', 'https://[2001:db8::1]'),
    ('https://[2001:db8::1]:8443', 'https://[2001:db8::1]:8443'),
    ('http://LOCALHOST:80/', 'http://localhost'),
    ('http://localhost:8123', 'http://localhost:8123'),
    ('http://127.0.0.1/', 'http://127.0.0.1'),
    ('http://127.9.8.7:80', 'http://127.9.8.7'),
    ('http://[0:0:0:0:0:0:0:1]:80/', 'http://[::1]'),
    ('http://[::1]:8090', 'http://[::1]:8090'),
])
def test_origin_canonicalization(provided,expected):
    assert canonical_origin(provided)==expected


@pytest.mark.parametrize('origin', [
    'http://example.test', 'http://10.0.0.1', 'http://localhost.evil.test',
    'http://127.1', 'http://2130706433', 'ftp://example.test', 'file:///C:/login',
    'https://user:synthetic-secret@example.test', 'https://user@example.test',
    'https://example.test/login', 'https://example.test//',
    'https://example.test?next=login', 'https://example.test?',
    'https://example.test#login', 'https://example.test#',
    'https://example.test:0', 'https://example.test:65536',
    'https://example.test:synthetic-secret', 'https://example.test:',
    ' https://example.test', 'https://example.test ', 'https://exam\nple.test',
    'https://example.test\t', 'https://', 'https://[::1', 'https://[fe80::1%lo0]',
    'https://%65xample.test', 'https://example.test\\login',
    'https://faß.example',  # stdlib transitional IDNA would target fass.example
])
def test_invalid_origins_never_echo_supplied_data(origin):
    with pytest.raises(ValueError) as failure:canonical_origin(origin)
    assert 'synthetic-secret' not in str(failure.value)


def test_add_listing_exact_resolution_and_separate_instances():
    credentials=SessionCredentials()
    username='  élève.user@example.test  '
    password='  synthetic p@ss \\"<&\n末尾  '
    credentials.add('work-login','https://EXAMPLE.test:443/',username,password)
    credentials.add('local','http://[::1]:8123','other-user','other-password')
    assert credentials.resolve('work-login','username')==('https://example.test',username)
    assert credentials.resolve('work-login','password')==('https://example.test',password)
    assert credentials.listing()=={'credentials':[
        {'alias':'local','origin':'http://[::1]:8123'},
        {'alias':'work-login','origin':'https://example.test'}]}
    assert username not in repr(credentials) and password not in repr(credentials)
    assert len(credentials)==2 and bool(credentials)
    other=SessionCredentials()
    assert not other and other.listing()=={'credentials':[]}
    with pytest.raises(ValueError):other.resolve('work-login','password')


@pytest.mark.parametrize('alias',['','a'*41,'space alias','slash/alias',r'back\alias','é','a:b','a\n'])
def test_alias_constraints(alias):
    credentials=SessionCredentials()
    with pytest.raises(ValueError):credentials.add(alias,'https://example.test','user','secret')
    assert not credentials


def test_allowed_alias_boundary_and_duplicate_does_not_retarget():
    credentials=SessionCredentials();alias='A0_.-'+'z'*35
    credentials.add(alias,'https://example.test','exact-user','exact-password')
    with pytest.raises(ValueError):credentials.add(alias,'https://different.test','new-user','new-password')
    assert len(credentials)==1
    assert credentials.resolve(alias,'password')==('https://example.test','exact-password')


def test_value_bounds_spaces_and_validation_atomicity():
    credentials=SessionCredentials()
    credentials.add('boundary','https://example.test','u'*512,'p'*4096)
    credentials.add('spaces','https://example.test',' ','  ')
    assert credentials.resolve('spaces','username')[1]==' '
    assert credentials.resolve('spaces','password')[1]=='  '
    for user,password in [('', 'pass'),('user',''),('u'*513,'pass'),('user','p'*4097),(None,'pass'),('user',42)]:
        with pytest.raises(ValueError):credentials.add('invalid','https://example.test',user,password)
        assert len(credentials)==2
    for field in ['secret','PASSWORD','origin','',None]:
        with pytest.raises(ValueError):credentials.resolve('boundary',field)


def test_listing_returns_fresh_metadata_only():
    credentials=SessionCredentials();credentials.add('main','https://example.test','synthetic-user','synthetic-password')
    snapshot=credentials.listing();snapshot['credentials'][0]['origin']='https://changed.test'
    snapshot['credentials'].append({'alias':'injected','origin':'https://evil.test'})
    assert credentials.listing()=={'credentials':[{'alias':'main','origin':'https://example.test'}]}
    assert set(credentials.listing()['credentials'][0])=={'alias','origin'}


def encoded_variants(value):
    return {value,json.dumps(value,ensure_ascii=True)[1:-1],json.dumps(value,ensure_ascii=False)[1:-1],
            quote(value,safe=''),quote_plus(value,safe=''),html.escape(value),html.escape(value,quote=False)}


def test_redacts_raw_json_url_plus_html_without_modifying_other_text():
    credentials=SessionCredentials()
    username='  élève+one@example.test  '
    password='mock-秘密 "<&\n\\終'
    credentials.add('main','https://example.test',username,password)
    variants=encoded_variants(username)|encoded_variants(password)
    text='prefix|'+ '|'.join(sorted(variants))+'|suffix'
    redacted=credentials.redact(text)
    assert redacted.startswith('prefix|') and redacted.endswith('|suffix')
    assert all(value not in redacted for value in variants)
    assert 'prefix' in redacted and 'suffix' in redacted
    assert credentials.resolve('main','password')[1]==password
    assert credentials.redact('Unrelated public page text')=='Unrelated public page text'


def test_chromium_trimmed_input_echoes_and_escapes_are_redacted_without_changing_values():
    credentials=SessionCredentials()
    username=' private-snapshot-user@example.test '
    password='  private-snapshot-quote-"-backslash-\\-unicode-ä  '
    credentials.add('main','https://example.test',username,password)
    trimmed_variants=encoded_variants(username.strip())|encoded_variants(password.strip())
    echo='prefix|'+ '|'.join(sorted(trimmed_variants))+'|suffix'
    redacted=credentials.redact(echo)
    assert all(value not in redacted for value in trimmed_variants)
    assert redacted.startswith('prefix|') and redacted.endswith('|suffix')
    assert credentials.resolve('main','username')[1]==username
    assert credentials.resolve('main','password')[1]==password


def test_whitespace_only_credentials_do_not_add_empty_redaction_pattern():
    credentials=SessionCredentials()
    credentials.add('space-only','https://example.test',' ','\t  \n')
    assert credentials.redact('public-text')=='public-text'
    assert credentials.redact('')==''
    assert credentials.resolve('space-only','username')[1]==' '
    assert credentials.resolve('space-only','password')[1]=='\t  \n'


@pytest.mark.parametrize('username,password,rendered_user,rendered_password', [
    (' private  snapshot@example.test ', '  private  snapshot  password  ',
     'private snapshot@example.test', 'private snapshot password'),
    (' private\u200b  snapshot@example.test ', '  private\u200b  snap\u00adshot\ufeff  password  ',
     'private snapshot@example.test', 'private snapshot password'),
])
def test_accessibility_normalized_input_echoes_redact_all_escaped_forms(
        username,password,rendered_user,rendered_password):
    credentials=SessionCredentials();credentials.add('main','https://example.test',username,password)
    rendered_variants=encoded_variants(rendered_user)|encoded_variants(rendered_password)
    echo='prefix|'+ '|'.join(sorted(rendered_variants))+'|suffix'
    redacted=credentials.redact(echo)
    assert all(value not in redacted for value in rendered_variants)
    assert redacted.startswith('prefix|') and redacted.endswith('|suffix')
    assert credentials.resolve('main','username')[1]==username
    assert credentials.resolve('main','password')[1]==password


def test_accessibility_normalized_empty_value_does_not_match_unrelated_text():
    credentials=SessionCredentials()
    username=' \u200b\u00ad\ufeff\t '
    password='\u200b\u00ad\ufeff'
    credentials.add('invisible','https://example.test',username,password)
    assert credentials.redact('public-text')=='public-text'
    assert credentials.redact('')==''
    assert credentials.resolve('invisible','username')[1]==username
    assert credentials.resolve('invisible','password')[1]==password


@pytest.mark.parametrize('extra',['\u0085','\u001c','\u001f'])
@pytest.mark.parametrize('location',['interior','boundary'])
def test_exact_javascript_whitespace_preserves_non_js_characters_in_redacted_variant(extra,location):
    # Expected values independently confirmed using the pinned serializer's
    # transformation in Node, not computed with Python's broader whitespace.
    if location=='interior':
        original='private'+extra+'  password'
        rendered='private'+extra+' password'
    else:
        original=extra+'private  password'+extra
        rendered=extra+'private password'+extra
    credentials=SessionCredentials()
    credentials.add('main','https://example.test','unrelated-synthetic-user',original)
    variants=encoded_variants(rendered)
    redacted=credentials.redact('prefix|'+'|'.join(sorted(variants))+'|suffix')
    assert all(value not in redacted for value in variants)
    # Matching only the inner Python-normalized words would leave part of the
    # actual credential at its boundaries; redact the complete rendered form.
    assert all(fragment not in redacted for fragment in encoded_variants(extra))
    assert redacted.startswith('prefix|') and redacted.endswith('|suffix')
    assert credentials.resolve('main','password')[1]==original


def test_redacts_percent_escape_hex_case_and_html_numeric_quotes():
    credentials=SessionCredentials();value="mock '<& secret"
    credentials.add('main','https://example.test','separate-user',value)
    lowered=quote(value,safe='').replace('%3C','%3c').replace('%26','%26')
    html_decimal=html.escape(value).replace('&#x27;','&#39;')
    assert lowered not in credentials.redact(lowered)
    assert html_decimal not in credentials.redact(html_decimal)


def test_url_path_quoting_with_preserved_slash_is_redacted():
    credentials=SessionCredentials();value='mock/user name+segment'
    credentials.add('main','https://example.test','another-synthetic-user',value)
    encoded=quote(value)  # common stdlib default keeps the path slash literal
    assert encoded not in credentials.redact('echo='+encoded)


def test_longest_first_redaction_does_not_leave_password_suffix():
    credentials=SessionCredentials();credentials.add('main','https://example.test','overlap','overlap-password-tail')
    result=credentials.redact('overlap-password-tail / overlap')
    assert 'overlap' not in result and 'password-tail' not in result


@pytest.mark.parametrize('short',['x','R','[','*','"','\\',' '])
def test_short_values_are_not_exempt_even_inside_placeholder(short):
    credentials=SessionCredentials();credentials.add('main','https://example.test','long-synthetic-user',short)
    result=credentials.redact('before'+short+'after')
    assert short not in result
    assert short not in repr(credentials)


def test_clear_removes_entries_and_redaction_state():
    credentials=SessionCredentials();credentials.add('main','https://example.test','synthetic-user','synthetic-password')
    credentials.clear();credentials.clear()
    assert len(credentials)==0 and not credentials
    assert credentials.listing()=={'credentials':[]}
    assert credentials.redact('synthetic-user synthetic-password')=='synthetic-user synthetic-password'
    with pytest.raises(ValueError):credentials.resolve('main','username')


def test_invalid_redaction_input_does_not_coerce_or_reveal_objects():
    credentials=SessionCredentials()
    with pytest.raises(ValueError):credentials.redact({'password':'synthetic'})


def test_redactor_snapshot_survives_clear_without_retaining_resolvable_manager():
    credentials=SessionCredentials()
    username='  private\u200b  snapshot@example.test  '
    password=' \u0085private  snap\u00adshot\ufeff  password\u0085 '
    credentials.add('main','https://example.test',username,password)
    credentials.add('short','https://example.test','other-synthetic-user','R')
    forms={username,username.strip(),'private snapshot@example.test',
           password,password.strip(),'\u0085private snapshot password\u0085','private snapshot password'}
    variants={variant for form in forms for variant in encoded_variants(form)}
    text='prefix|'+'|'.join(sorted(variants))+'|R|suffix'
    mask=credentials.redactor()
    credentials.clear()
    assert credentials.listing()=={'credentials':[]}
    with pytest.raises(ValueError):credentials.resolve('main','password')
    assert credentials.redact(text)==text  # manager itself no longer holds policy
    masked=mask(text)
    assert all(value not in masked for value in variants) and 'R' not in masked
    assert masked.startswith('prefix|') and masked.endswith('|suffix')
    credentials.add('later','https://example.test','new-synthetic-user','fresh-synthetic-password')
    assert mask('fresh-synthetic-password')=='fresh-synthetic-password'
    reference=weakref.ref(credentials)
    del credentials
    gc.collect()
    assert reference() is None, 'Snapshot policy must not keep the credential manager alive'
    assert mask(text)==masked


def test_empty_redactor_snapshot_is_independent_of_later_credentials():
    credentials=SessionCredentials();mask=credentials.redactor()
    credentials.add('later','https://example.test','new-synthetic-user','fresh-synthetic-password')
    assert mask('fresh-synthetic-password')=='fresh-synthetic-password'
    assert credentials.redact('fresh-synthetic-password')!='fresh-synthetic-password'
    with pytest.raises(ValueError):mask({'password':'synthetic'})
