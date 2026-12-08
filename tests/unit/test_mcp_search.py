"""Offline tests of the search tools (M2.3): schemas, rendering, helpers, and the client additions
(``search_elements``, ``find_by_code``, ``search_advanced``, ``find_reactions_by_structure``)."""
import ast
import json
from types import SimpleNamespace

import pytest

from chemotion_api import Instance
from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments
from chemotion_api.mcp.data import search as data
from chemotion_api.mcp.tools.search import ADVANCED_TYPES, TOOLS
from chemotion_api.search.advanced import ADVANCED_FIELDS, AdvancedSearcher
from chemotion_api.search.all import find_by_code, search_elements
from chemotion_api.search.reaction import ReactionSearcher
from chemotion_api.search.sample import SampleSearcher
from chemotion_api.search.structure import StructureSearcher, find_reactions_by_structure, parse_search_result
from chemotion_api.search.utils import EnumConnector, EnumMatch

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '

ALL_VALID = [
    ('search_elements', {'text': 'benz'}),
    ('search_elements', {'text': 'benz', 'collection_id': 3, 'types': ['sample', 'wellplate'], 'per_page': 5}),
    ('search_elements', {'code': '123456'}),
    ('search_text', {'text': 'rt', 'collection_id': 3}),
    ('search_text', {'text': 'rt', 'collection_id': 3, 'types': ['reaction'], 'fields': ['conditions'], 'limit': 3}),
    ('search_advanced', {'collection_id': 3, 'type': 'sample', 'conditions': [{'field': 'name', 'value': 'x'}]}),
    ('search_advanced', {'collection_id': 3, 'type': 'reaction', 'limit': 5, 'conditions': [
        {'field': 'temperature_in_c', 'value': '30', 'match': 'bigger_than'},
        {'field': 'status', 'value': 'Done', 'match': 'exact', 'connector': 'or'}]}),
    ('search_advanced', {'collection_id': 3, 'type': 'cell_line', 'conditions': [
        {'field': 'material_name', 'value': 'HeLa', 'match': 'not_like'}]}),
    ('search_structure', {'structure': 'c1ccccc1', 'mode': 'substructure'}),
    ('search_structure', {'structure': 'c1ccccc1', 'mode': 'similar', 'threshold': 0.5, 'collection_id': 3,
                          'limit': 10}),
    ('find_similar_reactions', {'structure': 'CCO'}),
    ('find_similar_reactions', {'structure': 'CCO', 'role': 'product', 'mode': 'similar', 'threshold': 0.9,
                                'collection_id': 4, 'limit': 5}),
]

INVALID = [
    ('search_elements', {}),
    ('search_elements', {'text': 'a', 'code': '123456'}),
    ('search_elements', {'text': ''}),
    ('search_elements', {'text': 'a' * 201}),
    ('search_elements', {'code': '12345'}),
    ('search_elements', {'code': '1' * 41}),
    ('search_elements', {'code': 'abcdefg'}),
    ('search_elements', {'text': 'a', 'types': ['vessel']}),
    ('search_elements', {'text': 'a', 'per_page': 0}),
    ('search_text', {'text': 'a'}),
    ('search_text', {'collection_id': 3}),
    ('search_text', {'text': 'a', 'collection_id': 3, 'types': ['wellplate']}),
    ('search_text', {'text': 'a', 'collection_id': 3, 'fields': ['cas']}),
    ('search_text', {'text': 'a', 'collection_id': 3, 'limit': 101}),
    ('search_advanced', {'collection_id': 3, 'type': 'sample', 'conditions': []}),
    ('search_advanced', {'collection_id': 3, 'type': 'vessel', 'conditions': [{'field': 'name', 'value': 'x'}]}),
    ('search_advanced', {'collection_id': 3, 'type': 'sample', 'conditions': [{'field': 'status', 'value': 'x'}]}),
    ('search_advanced', {'collection_id': 3, 'type': 'wellplate', 'conditions': [{'field': 'cas', 'value': 'x'}]}),
    ('search_advanced', {'collection_id': 3, 'type': 'sample', 'conditions': [{'field': 'name', 'value': 'x',
                                                                              'match': 'regex'}]}),
    ('search_advanced', {'collection_id': 3, 'type': 'sample', 'conditions': [{'field': 'name', 'value': 'x'}] * 11}),
    ('search_advanced', {'collection_id': 3, 'type': 'sample', 'conditions': [{'field': 'name'}]}),
    ('search_advanced', {'collection_id': 3, 'type': 'sample', 'conditions': [{'field': 'name', 'value': 'x',
                                                                              'connector': 'xor'}]}),
    ('search_advanced', {'type': 'sample', 'conditions': [{'field': 'name', 'value': 'x'}]}),
    ('search_structure', {'structure': 'C'}),
    ('search_structure', {'structure': 'C', 'mode': 'exact'}),
    ('search_structure', {'structure': 'C', 'mode': 'similar', 'threshold': 1.5}),
    ('search_structure', {'structure': '', 'mode': 'similar'}),
    ('search_structure', {'structure': 'C', 'mode': 'similar', 'limit': 101}),
    ('find_similar_reactions', {}),
    ('find_similar_reactions', {'structure': 'C', 'role': 'solvent'}),
    ('find_similar_reactions', {'structure': 'C', 'mode': 'exact'}),
]

HOSTILE_ARGS = [
    ('search_elements', {'text': HOSTILE}),
    ('search_text', {'text': HOSTILE, 'collection_id': 3}),
    ('search_advanced', {'collection_id': 3, 'type': 'sample', 'conditions': [{'field': 'name', 'value': HOSTILE}]}),
    ('search_advanced', {'collection_id': 3, 'type': 'screen', 'conditions': [{'field': 'result', 'value': HOSTILE}]}),
    ('search_structure', {'structure': HOSTILE, 'mode': 'similar'}),
    ('find_similar_reactions', {'structure': HOSTILE}),
]


def test_module_exports_the_m2_3_tools():
    assert [t.name for t in TOOLS] == ['search_elements', 'search_text', 'search_advanced', 'search_structure',
                                       'find_similar_reactions']
    assert {t.work_package for t in TOOLS} == {'M2.3'} and {t.effect for t in TOOLS} == {'read'}
    registry = catalog.registry()
    assert all(registry[t.name] is t for t in TOOLS)
    assert all(t.description.strip().endswith('.') and t.input_schema['additionalProperties'] is False for t in TOOLS)


def test_every_advanced_field_is_offered_and_renders():
    for kind, fields in ADVANCED_TYPES.items():
        for field in fields:
            source = catalog.call('search_advanced', {'collection_id': 1, 'type': kind,
                                                      'conditions': [{'field': field, 'value': 'v'}]})
            assert catalog.undeclared_calls(catalog.registry()['search_advanced'], source) == set()
    assert set(ADVANCED_TYPES) == {'sample', 'reaction', *ADVANCED_FIELDS}


@pytest.mark.parametrize('name, args', ALL_VALID)
def test_valid_arguments_render_conformant_source(name, args):
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert source == catalog.call(name, args)
    assert f' {name} (read)' in source.splitlines()[0]


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments_are_rejected(name, args):
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


@pytest.mark.parametrize('name, args', HOSTILE_ARGS)
def test_hostile_strings_stay_inside_literals(name, args):
    source = catalog.call(name, args)
    tree = ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert not any(isinstance(n, ast.Import) for n in tree.body)
    assert all((n.module or '').split('.')[0] == 'chemotion_api' for n in tree.body if isinstance(n, ast.ImportFrom))
    assert 'os' not in {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert any('os.system' in n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    assert [ln for ln in source.splitlines() if ln.startswith('#')] == [source.splitlines()[0]]


def test_snippets_read_as_described():
    assert catalog.call('search_advanced', {'collection_id': 3, 'type': 'wellplate', 'limit': 4, 'conditions': [
        {'field': 'name', 'value': 'a'}, {'field': 'private_note', 'value': 'b', 'match': 'exact',
                                          'connector': 'or'}]}).splitlines()[1:] == [
        'from chemotion_api.mcp.data import search',
        'from chemotion_api.search.utils import EnumConnector, EnumMatch',
        "searcher = instance.search_advanced('wellplate')",
        'searcher.in_collection(3)', 'searcher.find_max(4)',
        "searcher.add_search_condition(EnumMatch.LIKE, EnumConnector.AND, **{'name': 'a'})",
        "searcher.add_search_condition(EnumMatch.EXACT, EnumConnector.OR, **{'private_note': 'b'})",
        'found = searcher.request()', 'result = search.advanced_hits(searcher, found)']
    assert 'instance.search_sample()' in catalog.call('search_advanced', {
        'collection_id': 3, 'type': 'sample', 'conditions': [{'field': 'cas', 'value': '64-17-5'}]})
    assert 'search.find_code(instance, ' in catalog.call('search_elements', {'code': '123456'})
    assert 'searcher.similar(' in catalog.call('search_structure', {'structure': 'C', 'mode': 'similar'})


# ---- helpers behind the snippets

def _row(i, **kw):
    return SimpleNamespace(id=i, json_data={'name': f'n{i}', 'short_label': f'S-{i}'} | kw)


def test_hit_rows_and_structure_hits():
    found = [_row(1), _row(2)]
    assert data.rows(found) == [{'id': 1, 'short_label': 'S-1', 'name': 'n1'},
                                {'id': 2, 'short_label': 'S-2', 'name': 'n2'}]
    result = SimpleNamespace(types=['sample', 'weird'], total=lambda t: {'sample': 7, 'weird': 2}[t],
                             __getitem__=None)

    class Result:
        types = ['sample', 'weird']

        def total(self, t):
            return {'sample': 7, 'weird': 2}[t]

        def __getitem__(self, t):
            return {'sample': found}[t]

    assert data.structure_hits(Result()) == {'sample': {'total': 7, 'items': data.rows(found)},
                                             'weird': {'total': 2, 'items': []}}
    assert result.types


def test_advanced_hits_and_reaction_hits():
    assert data.advanced_hits(SimpleNamespace(total=9), [_row(1)]) == {
        'total': 9, 'items': [{'id': 1, 'short_label': 'S-1', 'name': 'n1'}]}
    reaction = _row(4, status='Done')
    reaction.matched_roles = ['product']
    assert data.reaction_hits([reaction]) == [{'id': 4, 'short_label': 'S-4', 'name': 'n4', 'status': 'Done',
                                               'matched_roles': ['product']}]


class _Searcher:
    """Records the conditions of one field search and answers from a table keyed by field."""

    def __init__(self, answers, calls):
        self.answers, self.calls, self.field = answers, calls, None

    def in_collection(self, cid):
        self.calls.append(('in', cid))
        return self

    def find_max(self, n):
        self.calls.append(('max', n))
        return self

    def add_search_condition(self, match, connector, **fields):
        (self.field, value), = fields.items()
        self.calls.append((match, connector, self.field, value))
        return self

    def request(self):
        answer = self.answers.get(self.field, [])
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_search_text_collects_matched_fields_and_skipped_fields():
    calls = []
    answers = {'name': [_row(1)], 'description': [_row(1), _row(2)], 'private_note': PermissionError('level')}
    instance = SimpleNamespace(search_sample=lambda: _Searcher(answers, calls),
                               search_reaction=lambda: _Searcher({'conditions': [_row(9)]}, calls))
    out = data.search_text(instance, 'rt', 3, ['sample', 'reaction'], limit=7)
    hits = {(h['type'], h['id']): h['matched_fields'] for h in out['hits']}
    assert hits == {('sample', 1): ['name', 'description'], ('sample', 2): ['description'], ('reaction', 9): ['conditions']}
    assert out['not_searched'] == {'sample.private_note': 'level'}
    assert ('max', 7) in calls and ('in', 3) in calls
    assert (EnumMatch.LIKE, EnumConnector.AND, 'name', 'rt') in calls
    only = data.search_text(instance, 'rt', 3, ['sample'], ['name'])
    assert [h['id'] for h in only['hits']] == [1] and only['not_searched'] == {}


def test_find_code_resolves_to_the_record(monkeypatch):
    from chemotion_api.mcp.data import elements
    instance = SimpleNamespace(find_by_code=lambda code: {'source': 'sample', 'source_id': 6})
    monkeypatch.setattr(elements, 'get', lambda inst, kind, i: SimpleNamespace(id=i, name='N', short_label='S-6'))
    assert data.find_code(instance, '123456') == {
        'code': '123456', 'source': 'sample', 'source_id': 6,
        'record': {'type': 'sample', 'id': 6, 'name': 'N', 'short_label': 'S-6'}}
    analysis = SimpleNamespace(find_by_code=lambda code: {'source': 'container', 'source_id': 3})
    assert data.find_code(analysis, '12345678')['record'] is None


# ---- client additions

class _Res:
    def __init__(self, status, payload=None, text=''):
        self.status_code, self._payload, self.text = status, payload, text or json.dumps(payload)
        self.url, self.reason = 'http://eln.test', 'x'

    def json(self):
        return self._payload


class _Connection:
    schema_manager = SimpleNamespace(generate_model_type=lambda element_type, version: f'chemotion:{element_type}')
    _host_url = 'http://eln.test'
    host_url = _host_url

    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, **kw):
        self.calls.append(('post', url, kw))
        return self.responses.pop(0)

    def get(self, url, **kw):
        if url == '/api/v1/segments/klasses.json':  # asked by every element built from a row
            return _Res(200, {'klass': []})
        self.calls.append(('get', url, kw))
        return self.responses.pop(0)


EMPTY_MATERIALS = {k: [] for k in ('starting_materials', 'reactants', 'products', 'solvents', 'purification_solvents')}
CLASSES = {'sample': {'name': 'sample', 'is_generic': False}, 'reaction': {'name': 'reaction', 'is_generic': False},
           'wellplate': {'name': 'wellplate', 'is_generic': False},
           'cell_line': {'name': 'cell_line', 'is_generic': False},
           'wrk': {'name': 'wrk', 'is_generic': True, 'label': 'Workflow'}}
MANAGER = SimpleNamespace(all_classes=CLASSES)

ANSWER = {'samples': {'elements': [{'id': 1, 'short_label': 'S-1', 'name': 'a', 'molecule': {'id': 11}}],
                      'totalElements': 3},
          'reactions': {'elements': [{'id': 2, 'name': 'r'} | EMPTY_MATERIALS], 'totalElements': 1},
          'wellplates': {'elements': [], 'totalElements': 0},
          'cell_lines': {'elements': [{'id': 7}], 'totalElements': 1},
          'wrks': {'elements': [], 'totalElements': 4}}


def test_parse_search_result_keys_by_type():
    result = parse_search_result(_Connection(), MANAGER, 5, ANSWER)
    assert result.types == ['sample', 'reaction', 'cell_line', 'wrk']
    assert list(list.__iter__(result['wrk'])) == [] and result.total('wrk') == 4 and result.total('sample') == 3
    assert [e.id for e in list.__iter__(result.samples)] == [1] and result.total('wellplate') == 0
    assert [e.id for e in list.__iter__(result['cell_line'])] == [7]


def test_search_elements_request_and_filter():
    connection = _Connection(_Res(201, ANSWER), _Res(201, ANSWER))
    result = search_elements(connection, MANAGER, 'benz', 5, per_page=4, page=2)
    method, url, kw = connection.calls[0]
    assert (method, url) == ('post', '/api/v1/search/all')
    assert kw['data'] == {'selection': {'elementType': 'all', 'search_by_method': 'substring', 'name': 'benz',
                                        'page_size': 4}, 'collection_id': '5', 'page': 2, 'per_page': 4,
                          'molecule_sort': False, 'is_public': False}
    assert result.types == ['sample', 'reaction', 'cell_line', 'wrk']
    only = search_elements(connection, MANAGER, 'benz', 5, element_types=['reaction'])
    assert only.types == ['reaction'] and only.total('sample') == 0


def test_search_elements_refuses_before_sending():
    connection = _Connection()
    for kw in ({'term': ''}, {'term': '  '}, {'term': 'a', 'per_page': 0}, {'term': 'a', 'page': 0},
               {'term': 'a', 'element_types': ['nope']}):
        with pytest.raises(ValueError):
            search_elements(connection, MANAGER, collection_id=1, **kw)
    assert connection.calls == []
    with pytest.raises(ConnectionError):
        search_elements(_Connection(_Res(500, None, 'boom')), MANAGER, 'a', 1)


def test_find_by_code():
    log = {'id': 'x', 'value': '0123', 'source': 'sample', 'source_id': 6, 'root_code': {}, 'value_sm': '0373603065'}
    connection = _Connection(_Res(200, {'code_log': log}))
    assert find_by_code(connection, '373603065') == log
    assert connection.calls == [('get', '/api/v1/code_logs/generic', {'params': {'code': '373603065'}})]
    for bad in ('12345', 'abcdef', '1' * 41, ''):
        with pytest.raises(ValueError, match='6 to 40 digits'):
            find_by_code(_Connection(), bad)
    with pytest.raises(ValueError, match='No record'):
        find_by_code(_Connection(_Res(404, {'error': 'not found'})), '12345678')
    # the ELN answers 500 for an unknown 6-digit code (checked on 4.0.2)
    with pytest.raises(ValueError, match='No record'):
        find_by_code(_Connection(_Res(500, None, 'oops')), '123456')
    with pytest.raises(ConnectionError):
        find_by_code(_Connection(_Res(500, None, 'oops')), '12345678')


def _advanced(kind):
    return AdvancedSearcher(_Connection(), MANAGER, 1, kind)


def test_advanced_searcher_builds_the_eln_payload():
    searcher = _advanced('screen')
    searcher.in_collection(9).find_max(5)
    searcher.add_search_condition(EnumMatch.LIKE, EnumConnector.AND, conditions='RT', result=None)
    searcher.add_search_condition(EnumMatch.NOT_LIKE, EnumConnector.OR, name='x')
    first, second = searcher._payload['selection']['advanced_params']
    assert first['link'] == '' and second['link'] == 'OR'
    assert first['table'] == 'screens' and first['match'] == 'ILIKE' and second['match'] == 'NOT ILIKE'
    assert first['field']['column'] == 'conditions' and first['value'] == 'RT'
    assert searcher.fields == ['name', 'collaborator', 'requirements', 'conditions', 'result', 'description',
                               'private_note']
    cell = _advanced('cell_line')
    cell.add_search_condition(EnumMatch.EXACT, EnumConnector.AND, material_name='HeLa', sample_name='s1')
    material, sample = cell._payload['selection']['advanced_params']
    assert (material['table'], material['field']['table'], material['field']['column']) == (
        'cell_lines', 'cellline_materials', 'name')
    assert (sample['field']['table'], sample['field']['column']) == ('cellline_samples', 'name')
    assert material['match'] == '='


def test_advanced_searcher_rejects_unknown_fields_and_types():
    with pytest.raises(ValueError, match='no advanced search field'):
        _advanced('wellplate').add_search_condition(EnumMatch.LIKE, EnumConnector.AND, cas='x')
    with pytest.raises(ValueError, match='No advanced search'):
        _advanced('sample')
    with pytest.raises(ValueError, match='No advanced search'):
        _advanced('wrk')


def test_advanced_search_request_returns_elements_and_total():
    answer = {'wellplates': {'elements': [{'id': 3, 'name': 'p'}], 'totalElements': 12}}
    searcher = AdvancedSearcher(_Connection(_Res(201, answer)), MANAGER, 1, 'wellplate')
    found = searcher.add_search_condition(EnumMatch.LIKE, EnumConnector.AND, name='p').find_max(1).request()
    assert [e.id for e in list.__iter__(found)] == [3] and searcher.total == 12
    method, url, kw = searcher._connection.calls[0]
    assert url == '/api/v1/search/advanced' and kw['json']['per_page'] == 1
    blocked = AdvancedSearcher(_Connection(_Res(201, {'wellplates': {'error': 'not allowed'}})), MANAGER, 1, 'wellplate')
    with pytest.raises(PermissionError):
        blocked.add_search_condition(EnumMatch.LIKE, EnumConnector.AND, name='p').request()


def test_sample_and_reaction_searchers_gain_text_fields():
    sample = SampleSearcher(_Connection(), MANAGER, 1)
    sample.add_search_condition(EnumMatch.LIKE, EnumConnector.AND, description='d')
    (cond,) = sample._payload['selection']['advanced_params']
    assert cond['table'] == 'samples' and cond['field']['column'] == 'description'
    reaction = ReactionSearcher(_Connection(), MANAGER, 1)
    reaction.add_search_condition(EnumMatch.LIKE, EnumConnector.AND, description='d', observation='o')
    d, o = reaction._payload['selection']['advanced_params']
    assert (d['field']['column'], o['field']['column']) == ('plain_text_description', 'plain_text_observation')
    assert d['table'] == 'reactions'


def test_instance_search_methods_delegate():
    instance = Instance.__new__(Instance)
    instance._con = _Connection(_Res(201, ANSWER))
    instance._root_col = SimpleNamespace(id=1)
    instance.get_root_collection = lambda reload=True: SimpleNamespace(id=1)
    instance.element_manager = MANAGER
    assert isinstance(instance.search_advanced('screen'), AdvancedSearcher)
    with pytest.raises(ValueError):
        instance.search_advanced('sample')
    result = instance.search_elements('x', collection=SimpleNamespace(id=4), element_types=['sample'])
    assert result.types == ['sample'] and instance._con.calls[0][2]['data']['collection_id'] == '4'


STRUCTURE_ANSWER = {
    'samples': {'totalElements': 2, 'elements': [
        {'id': 1, 'molecule': {'id': 11}}, {'id': 2, 'molecule': {'id': 12}}]},
    'reactions': {'totalElements': 3, 'elements': [{'id': i} | EMPTY_MATERIALS for i in (21, 22, 23)]}}

REACTIONS = {21: {'starting_materials': [{'id': 31, 'molecule': {'id': 11}}], 'reactants': [], 'products': []},
             22: {'starting_materials': [], 'reactants': [{'id': 32, 'molecule': {'id': 99}}],
                  'products': [{'id': 33, 'molecule': {'id': 12}}]},
             23: {'starting_materials': [{'id': 34, 'molecule': {'id': 98}}], 'reactants': [], 'products': []}}


class _LoadingReaction:
    """Takes the full material lists on load(), as a reaction loaded from the server does."""

    def __init__(self, element, *a, **kw):
        self.id = element['id']
        self.json_data = dict(element)


def _searcher(monkeypatch):
    searcher = StructureSearcher(_Connection(_Res(201, STRUCTURE_ANSWER)), MANAGER, 1)
    monkeypatch.setattr(StructureSearcher, '_molfile', lambda self: 'MOLFILE')
    import chemotion_api.search.structure as module
    original = module.ElementSet.new_element

    def new_element(self, json_data, **kw):
        element = original(self, json_data, **kw)
        if json_data['id'] in REACTIONS:
            element.load = lambda: element.json_data.update(REACTIONS[json_data['id']])
        return element

    monkeypatch.setattr(module.ElementSet, 'new_element', new_element)
    return searcher


@pytest.mark.parametrize('role, expected', [
    ('any', {21: ['starting_material'], 22: ['product']}),
    ('product', {22: ['product']}),
    ('starting_material', {21: ['starting_material']}),
    ('reactant', {}),
])
def test_find_reactions_by_structure_filters_by_role(monkeypatch, role, expected):
    searcher = _searcher(monkeypatch)
    found = find_reactions_by_structure(searcher, 'c1ccccc1', role=role)
    assert {r.id: r.matched_roles for r in found} == expected
    body = searcher._connection.calls[0][2]['data']
    assert body['selection']['search_type'] == 'sub' and body['per_page'] == 50


def test_find_reactions_by_structure_uses_every_matching_sample_id(monkeypatch):
    # The page holds samples 1 and 2 only; material 32 (reactant of 22) matches on a later page, which
    # only the block's full `ids` list shows. Its molecule 99 is in no returned sample.
    answer = {'samples': dict(STRUCTURE_ANSWER['samples'], ids=[1, 2, 31, 32, 33]),
              'reactions': STRUCTURE_ANSWER['reactions']}
    monkeypatch.setitem(globals(), 'STRUCTURE_ANSWER', answer)
    found = find_reactions_by_structure(_searcher(monkeypatch), 'c1ccccc1', role='reactant')
    assert {r.id: r.matched_roles for r in found} == {22: ['reactant']}


def test_find_reactions_by_structure_options(monkeypatch):
    searcher = _searcher(monkeypatch)
    find_reactions_by_structure(searcher, 'C', mode='similar', threshold=0.9, collection_id=4, limit=5)
    body = searcher._connection.calls[0][2]['data']
    assert body['selection']['search_type'] == 'similar' and body['selection']['tanimoto_threshold'] == 0.9
    assert body['collection_id'] == '4' and body['per_page'] == 5
    with pytest.raises(ValueError, match='role'):
        find_reactions_by_structure(searcher, 'C', role='solvent')
    with pytest.raises(ValueError, match='mode'):
        find_reactions_by_structure(searcher, 'C', mode='exact')
