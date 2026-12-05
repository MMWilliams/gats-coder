"""The wire format must not rely on anyOf beside properties: llama.cpp's
grammar converter then drops the object's own required fields."""
from copy import deepcopy

from ledger.browser import grammar_format, json_tool_schema

BASE = {'type': 'object', 'additionalProperties': False, 'required': ['summary', 'next_step'],
        'properties': {'summary': {'type': 'string'}, 'next_step': {'type': 'string'},
                       'record_keys': {'type': 'array', 'maxItems': 20},
                       'source_ids': {'type': 'array', 'maxItems': 20}}}
CHOICE = [{'required': [key], 'properties': {key: {'type': 'array', 'minItems': 1}}}
          for key in ('record_keys', 'source_ids')]


def siblings(node):
    """Objects that still carry a choice beside their own fields."""
    if isinstance(node, list):
        return [hit for item in node for hit in siblings(item)]
    if not isinstance(node, dict):
        return []
    here = [node] if {'anyOf', 'oneOf'} & node.keys() and {'properties', 'required'} & node.keys() else []
    return here + [hit for value in node.values() for hit in siblings(value)]


def test_choice_beside_fields_is_folded_into_full_objects():
    schema = {**deepcopy(BASE), 'anyOf': deepcopy(CHOICE)}
    untouched = deepcopy(schema)
    wire = grammar_format(schema)
    assert schema == untouched
    assert set(wire) == {'anyOf'} and not siblings(wire)
    first, second = wire['anyOf']
    assert first['required'] == ['summary', 'next_step', 'record_keys']
    assert second['required'] == ['summary', 'next_step', 'source_ids']
    assert first['properties']['record_keys'] == {'type': 'array', 'maxItems': 20, 'minItems': 1}
    assert first['properties']['source_ids'] == {'type': 'array', 'maxItems': 20}
    assert first['additionalProperties'] is False and first['type'] == 'object'


def test_nested_tool_arguments_are_folded_and_plain_tools_are_identical():
    def tool(name, parameters):
        return {'type': 'function', 'function': {'name': name, 'description': name, 'parameters': parameters}}
    plain = tool('look', {'type': 'object', 'properties': {'q': {'type': 'string'}},
                          'required': ['q'], 'additionalProperties': False})
    checkpoint = tool('save', {**deepcopy(BASE), 'anyOf': deepcopy(CHOICE)})
    declared = json_tool_schema([plain, checkpoint])
    wire = grammar_format(declared)
    assert wire['oneOf'][0] == declared['oneOf'][0] and wire['oneOf'][2] == declared['oneOf'][2]
    assert not siblings(wire)
    assert [branch['required'][:2] for branch in wire['oneOf'][1]['properties']['arguments']['anyOf']] == [
        ['summary', 'next_step']]*2
    only_plain = json_tool_schema([plain])
    assert grammar_format(only_plain) == only_plain


def test_branch_that_disagrees_drops_the_choice_on_the_wire():
    clash = [{'required': ['record_keys'], 'properties': {'record_keys': {'type': 'string'}}}]
    assert grammar_format({**deepcopy(BASE), 'oneOf': clash}) == BASE
    assert grammar_format({**deepcopy(BASE), 'anyOf': [{'not': {'required': ['summary']}}]}) == BASE
