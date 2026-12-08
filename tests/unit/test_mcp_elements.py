"""Offline tests of the record tools (M2.2): schemas, rendering and the helpers behind the snippets."""
import ast
from types import SimpleNamespace

import pytest

from chemotion_api.collection import Collection
from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments
from chemotion_api.mcp.data import elements as data
from chemotion_api.mcp.tools.elements import TOOLS
from chemotion_api.utils import PropertyDict
from chemotion_api.vessels import Vessel

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '

ALL_VALID = [
    ('list_elements', {'collection_id': 5, 'type': 'sample'}),
    ('list_elements', {'collection_id': 5, 'type': 'vessel', 'page': 2, 'per_page': 100}),
    ('list_elements', {'collection_id': 5, 'type': 'generic', 'generic_name': 'wrk', 'updated_from': '2026-01-01',
                       'updated_to': '2026-12-01T10:00:00', 'product_only': True}),
    ('get_elements', {'type': 'sample', 'ids': [1, 2]}),
    ('get_elements', {'type': 'vessel', 'ids': ['6f1c4a2e-0000-4000-8000-000000000001'], 'fields': ['name']}),
    ('get_elements', {'type': 'generic', 'generic_name': 'wrk', 'ids': [3]}),
    ('create_elements', {'collection_id': 5, 'type': 'wellplate', 'fields': {'name': 'p'}}),
    ('create_elements', {'collection_id': 5, 'type': 'screen'}),
    ('create_elements', {'collection_id': 5, 'type': 'research_plan'}),
    ('create_elements', {'collection_id': 5, 'type': 'device_description', 'fields': {'name': 'd'}}),
    ('create_elements', {'collection_id': 5, 'type': 'cell_line', 'material_name': 'HeLa', 'source': 'ATCC'}),
    ('create_elements', {'collection_id': 5, 'type': 'sequence_based_macromolecule_sample', 'uniprot': 'P69905'}),
    ('create_elements', {'collection_id': 5, 'type': 'vessel', 'template_id': 'abc', 'fields': {'name': 'v'}}),
    ('create_elements', {'collection_id': 5, 'type': 'generic', 'klass': 'wrk', 'fields': {'Nr 1': {'a': 1}}}),
    ('update_records', {'type': 'wellplate', 'updates': [{'id': 1, 'fields': {'name': 'x'}}]}),
    ('update_records', {'type': 'vessel', 'updates': [{'id': 'u-1', 'fields': {'name': 'x'}}]}),
    ('update_records', {'type': 'generic', 'generic_name': 'wrk', 'updates': [{'id': 1, 'fields': {'a': {'b': 1}}}]}),
    ('split_elements', {'collection_id': 5, 'type': 'sample', 'ids': [1, 2]}),
    ('split_elements', {'collection_id': 5, 'type': 'cell_line', 'ids': [1]}),
    ('split_elements', {'collection_id': 5, 'type': 'generic', 'generic_name': 'wrk', 'ids': [1]}),
]

INVALID = [
    ('list_elements', {'collection_id': 5}),
    ('list_elements', {'collection_id': 5, 'type': 'sample', 'page': 0}),
    ('list_elements', {'collection_id': 5, 'type': 'sample', 'per_page': 101}),
    ('list_elements', {'collection_id': 5, 'type': 'generic'}),
    ('list_elements', {'collection_id': 5, 'type': 'wrk'}),
    ('list_elements', {'collection_id': 5, 'type': 'generic', 'generic_name': 'a b'}),
    ('get_elements', {'type': 'sample', 'ids': []}),
    ('get_elements', {'type': 'sample', 'ids': list(range(1, 27))}),
    ('get_elements', {'type': 'sample', 'ids': ['1']}),
    ('get_elements', {'type': 'vessel', 'ids': [1]}),
    ('get_elements', {'type': 'sample', 'ids': [1, 1]}),
    ('get_elements', {'type': 'sample', 'ids': [1], 'fields': []}),
    ('create_elements', {'collection_id': 5, 'type': 'sample'}),
    ('create_elements', {'collection_id': 5, 'type': 'reaction'}),
    ('create_elements', {'collection_id': 5, 'type': 'cell_line', 'material_name': 'HeLa'}),
    ('create_elements', {'collection_id': 5, 'type': 'sequence_based_macromolecule_sample'}),
    ('create_elements', {'collection_id': 5, 'type': 'vessel'}),
    ('create_elements', {'collection_id': 5, 'type': 'generic'}),
    ('create_elements', {'collection_id': 5, 'type': 'wellplate', 'fields': 'name'}),
    ('update_records', {'type': 'sample', 'updates': []}),
    ('update_records', {'type': 'sample', 'updates': [{'id': 1, 'fields': {}}]}),
    ('update_records', {'type': 'sample', 'updates': [{'id': 'x', 'fields': {'a': 1}}]}),
    ('update_records', {'type': 'vessel', 'updates': [{'id': 1, 'fields': {'a': 1}}]}),
    ('update_records', {'type': 'sample', 'updates': [{'id': 1, 'fields': {'a': 1}}] * 26}),
    ('update_records', {'type': 'generic', 'updates': [{'id': 1, 'fields': {'a': 1}}]}),
    ('split_elements', {'collection_id': 5, 'type': 'reaction', 'ids': [1]}),
    ('split_elements', {'collection_id': 5, 'type': 'vessel', 'ids': [1]}),
    ('split_elements', {'collection_id': 5, 'type': 'sample', 'ids': []}),
    ('split_elements', {'collection_id': 5, 'type': 'generic', 'ids': [1]}),
    ('split_elements', {'type': 'sample', 'ids': [1]}),
]

HOSTILE_ARGS = [
    ('list_elements', {'collection_id': 5, 'type': 'sample', 'updated_from': HOSTILE}),
    ('get_elements', {'type': 'sample', 'ids': [1], 'fields': [HOSTILE]}),
    ('get_elements', {'type': 'vessel', 'ids': [HOSTILE]}),
    ('create_elements', {'collection_id': 5, 'type': 'cell_line', 'material_name': HOSTILE, 'source': HOSTILE,
                         'fields': {HOSTILE: HOSTILE}}),
    ('create_elements', {'collection_id': 5, 'type': 'sequence_based_macromolecule_sample', 'uniprot': HOSTILE}),
    ('create_elements', {'collection_id': 5, 'type': 'vessel', 'template_id': HOSTILE, 'fields': {'name': HOSTILE}}),
    ('update_records', {'type': 'wellplate', 'updates': [{'id': 1, 'fields': {HOSTILE: [HOSTILE, {'a': HOSTILE}]}}]}),
]


def test_module_exports_the_m2_2_tools():
    assert [t.name for t in TOOLS] == ['list_elements', 'get_elements', 'create_elements', 'update_records',
                                       'split_elements']
    assert {t.work_package for t in TOOLS} == {'M2.2'}
    assert {t.name: t.effect for t in TOOLS} == {'list_elements': 'read', 'get_elements': 'read',
                                                 'create_elements': 'write', 'update_records': 'write',
                                                 'split_elements': 'write'}
    registry = catalog.registry()
    assert all(registry[t.name] is t for t in TOOLS)
    assert all(t.description.strip().endswith('.') and t.input_schema['additionalProperties'] is False for t in TOOLS)


@pytest.mark.parametrize('name, args', ALL_VALID)
def test_valid_arguments_render_conformant_source(name, args):
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert source == catalog.call(name, args)
    assert f' {name} (' in source.splitlines()[0]


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments_are_rejected(name, args):
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


@pytest.mark.parametrize('name, args', HOSTILE_ARGS)
def test_hostile_strings_stay_inside_literals(name, args):
    try:
        source = catalog.call(name, args)
    except InvalidArguments:  # a pattern or type may refuse the string outright: also safe
        return
    tree = ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert all((n.module or '').startswith('chemotion_api') for n in tree.body if isinstance(n, ast.ImportFrom))
    assert not any(isinstance(n, ast.Import) for n in tree.body)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert 'os' not in names and 'system' not in names
    assert [ln for ln in source.splitlines() if ln.startswith('#')] == [source.splitlines()[0]]


def test_snippets_read_as_described():
    create = catalog.call('create_elements', {'collection_id': 5, 'type': 'wellplate', 'fields': {'name': 'p'}})
    assert create.splitlines()[1:] == [
        'from chemotion_api.mcp.data import collections, elements',
        'root = instance.get_root_collection()',
        'collection = collections.find_own(root, id=5)',
        'record = collection.new_wellplate()',
        "elements.set_fields(record, {'name': 'p'})",
        'record.save()',
        'result = elements.written(record)']
    update = catalog.call('update_records', {'type': 'sample', 'updates': [{'id': 1, 'fields': {'name': 'n'}}]})
    assert "for update in [{'id': 1, 'fields': {'name': 'n'}}]:" in update and update.count('record.save()') == 1
    split = catalog.call('split_elements', {'collection_id': 5, 'type': 'cell_line', 'ids': [3]})
    assert 'collection.split_cell_lines(*records)' in split
    assert "{'type': 'generic', 'id': 3, 'generic_name': 'wrk'}" in catalog.call(
        'get_elements', {'type': 'generic', 'generic_name': 'wrk', 'ids': [3]})


# ---- helpers

def test_get_dispatches_by_type():
    seen = []

    class Fake:
        def __getattr__(self, name):
            return lambda *a: seen.append((name, a)) or name

    fake = Fake()
    assert data.get(fake, 'sample', 4) == 'get_sample'
    assert data.get(fake, 'sequence_based_macromolecule_sample', 5) == 'get_sbmm_sample'
    assert data.get(fake, 'vessel', 'u-1') == 'get_vessel'
    assert data.get(fake, 'generic', 6, 'wrk') == 'get_generic_by_name'
    assert seen[-2:] == [('get_vessel', ('u-1',)), ('get_generic_by_name', ('wrk', 6))]
    with pytest.raises(ValueError, match='generic_name'):
        data.get(fake, 'generic', 6)
    with pytest.raises(ValueError, match='Unknown'):
        data.get(fake, 'nope', 1)
    assert [r for r in data.get_many(fake, [{'type': 'sample', 'id': 1}, {'type': 'reaction', 'id': 2}])] == [
        'get_sample', 'get_reaction']
    assert set(data.BUILTIN_TYPES) == {'sample', 'reaction', 'research_plan', 'wellplate', 'screen',
                                       'device_description', 'cell_line', 'sequence_based_macromolecule_sample'}


class _Set(list):
    """Stands in for an ElementSet: items, a total, pages."""

    def __init__(self, rows, total, pages=1):
        super().__init__(SimpleNamespace(id=r['id'], json_data=r, name=r.get('name'),
                                         short_label=r.get('short_label')) for r in rows)
        self.total, self.max_page, self.page_set = total, pages, 1

    def __len__(self):
        return self.total

    @property
    def page(self):
        return self.page_set

    @page.setter
    def page(self, n):
        self.page_set = n


def test_list_elements_builds_compact_rows_and_pages():
    rows = [{'id': 1, 'name': 'a', 'short_label': 'A-1', 'updated_at': '2026-01-01T00:00:00Z'}, {'id': 2}]
    calls = []
    collection = SimpleNamespace(
        get_samples=lambda *a: calls.append(('get_samples', a)) or _Set(rows, 7, 4),
        get_wellplates=lambda *a: calls.append(('get_wellplates', a)) or _Set([], 0, 0),
        get_generics_by_name=lambda *a: calls.append(('generic', a)) or _Set(rows[:1], 1, 1))
    out = data.list_elements(collection, 'sample', page=3, per_page=2, product_only=True,
                             updated_from='2026-01-01T00:00:00', updated_to='2026-02-01')
    assert (out['total'], out['page'], out['pages']) == (7, 3, 4)
    assert out['items'][0] == {'id': 1, 'short_label': 'A-1', 'name': 'a', 'element_type': 'sample',
                               'updated_at': '2026-01-01T00:00:00Z'}
    assert out['items'][1]['name'] is None
    (name, (per_page, to_date, from_date, product_only)), = calls
    assert (per_page, product_only) == (2, True) and from_date.year == 2026 and to_date.month == 2
    assert data.list_elements(collection, 'wellplate')['items'] == []
    assert data.list_elements(collection, 'generic', generic_name='wrk')['items'][0]['element_type'] == 'wrk'
    with pytest.raises(ValueError, match='generic_name'):
        data.list_elements(collection, 'generic')
    with pytest.raises(ValueError, match='Unknown'):
        data.list_elements(collection, 'nope')
    with pytest.raises(ValueError, match='ISO'):
        data.list_elements(collection, 'sample', updated_from='soon')


def _Vessel(id, name=None, short_label=None, weight_amount=None, raw=None):
    return Vessel(id=id, name=name, short_label=short_label, weight_amount=weight_amount, raw=raw or {})


def test_list_elements_pages_vessels_locally():
    vessels = [_Vessel(f'u{i}', name=f'v{i}') for i in range(5)]
    collection = SimpleNamespace(get_vessels=lambda: vessels)
    out = data.list_elements(collection, 'vessel', page=2, per_page=2)
    assert (out['total'], out['page'], out['pages']) == (5, 2, 3) and [i['id'] for i in out['items']] == ['u2', 'u3']
    assert [i['element_type'] for i in out['items']] == ['vessel', 'vessel']
    with pytest.raises(IndexError):
        data.list_elements(collection, 'vessel', page=4, per_page=2)
    assert data.list_elements(SimpleNamespace(get_vessels=lambda: []), 'vessel')['pages'] == 1


def test_summary_and_read_cover_vessels_and_elements():
    vessel = _Vessel('u1', name='flask', weight_amount=2.0, raw={'big': 1})
    assert data.summary(vessel) == {'type': 'vessel', 'id': 'u1', 'name': 'flask', 'short_label': None}
    read = data.read(vessel)
    assert read['data'] == {'id': 'u1', 'short_label': None, 'name': 'flask', 'description': None, 'bar_code': None,
                            'qr_code': None, 'weight_amount': 2.0, 'weight_unit': None}
    assert data.read(vessel, ['name', 'nope'])['data'] == {'name': 'flask', 'nope': None}

    element = _Element({'name': 'x', 'n': 1})
    full = data.read(element)
    assert full['data'] == {'id': 4, 'name': 'x'} and element.loaded == 1
    assert data.read(element, ['n', 'missing'])['data'] == {'n': 1, 'missing': None}
    assert data.summaries([vessel, element])[1]['type'] == 'plan'


class _Element:
    element_type = 'plan'
    id = 4
    short_label = 'P-4'

    def __init__(self, props):
        self.json_data = {'id': 4, 'name': 'x'}
        self._props = PropertyDict(lambda *a: True, props)
        self.loaded = 0
        self._name = 'x'

    name = property(lambda self: self._name, lambda self, v: setattr(self, '_name', v))

    @property
    def properties(self):
        return self._props

    def load(self):
        self.loaded += 1


def test_set_fields_merges_nested_dicts_and_handles_name():
    element = _Element({'layer': {'a': 1, 'b': 2}, 'flat': 0})
    data.set_fields(element, {'layer': {'a': 5}, 'flat': 9, 'name': 'new name'})
    assert element.properties['layer']['a'] == 5 and element.properties['layer']['b'] == 2
    assert element.properties['flat'] == 9 and element.name == 'new name'
    assert 'name' not in element.properties  # kept outside the properties, as research plans do
    named = _Element({'name': 'x'})
    data.set_fields(named, {'name': 'y'})
    assert named.properties['name'] == 'y'


def test_set_fields_on_vessel_only_takes_vessel_fields():
    vessel = _Vessel('u1', name='a')
    data.set_fields(vessel, {'name': 'b', 'weight_amount': 3})
    assert (vessel.name, vessel.weight_amount) == ('b', 3)
    with pytest.raises(ValueError, match='no field'):
        data.set_fields(vessel, {'colour': 'red'})
    assert not hasattr(vessel, 'colour')


def test_create_vessel_passes_the_fields_to_the_client():
    seen = []
    collection = SimpleNamespace(new_vessel=lambda template, **fields: seen.append((template, fields)) or 'v')
    assert data.create_vessel(collection, 'tpl', {'name': 'n'}) == 'v' and seen == [('tpl', {'name': 'n'})]
    assert data.written(_Vessel('u1', name='n'))['id'] == 'u1'
