"""Offline tests of ``list_element_klasses`` (M5.1): schema, rendering and the row helper."""
import ast
from types import SimpleNamespace

import pytest

from chemotion_api.labImotion.items.options import FieldType
from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments
from chemotion_api.mcp.data import labimotion as data
from chemotion_api.mcp.tools.labimotion import TOOLS

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '

VALID = [
    {},
    {'kind': 'segment'},
    {'kind': 'dataset', 'active_only': False},
    {'kind': 'element', 'generic_only': True, 'match': 'work', 'with_layers': True},
]
INVALID = [
    {'kind': 'sample'}, {'kind': 1}, {'active_only': 'yes'}, {'match': ''}, {'match': 'x' * 101},
    {'with_layers': 1}, {'extra': 1},
]


def test_module_exports_the_m5_1_tool():
    (tool,) = TOOLS
    assert (tool.name, tool.effect, tool.work_package) == ('list_element_klasses', 'read', 'M5.1')
    assert catalog.registry()['list_element_klasses'] is tool
    assert tool.description.startswith('List the generic element types (LabIMotion klasses), segment klasses or '
                                       'dataset klasses you may read.')


@pytest.mark.parametrize('args', VALID)
def test_valid_arguments_render_conformant_source(args):
    source = catalog.call('list_element_klasses', args)
    ast.parse(source)
    assert catalog.undeclared_calls(TOOLS[0], source) == set()
    assert source == catalog.call('list_element_klasses', args)
    assert 'list_element_klasses (read)' in source.splitlines()[0]


@pytest.mark.parametrize('args', INVALID)
def test_invalid_arguments_are_rejected(args):
    with pytest.raises(InvalidArguments):
        catalog.call('list_element_klasses', args)


def test_hostile_match_stays_inside_one_literal():
    source = catalog.call('list_element_klasses', {'match': HOSTILE})
    tree = ast.parse(source)
    assert catalog.undeclared_calls(TOOLS[0], source) == set()
    assert [n for n in tree.body if isinstance(n, ast.Expr)] == []
    assert sum(1 for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value == HOSTILE) == 1


def test_snippet_reads_as_described():
    assert catalog.call('list_element_klasses', {'kind': 'segment', 'with_layers': True}).splitlines()[1:] == [
        'from chemotion_api.mcp.data import labimotion',
        "result = labimotion.klass_rows(instance, 'segment', active_only=True, generic_only=False, "
        "with_layers=True)"]


# ---- the helper behind the snippet

def _field(name, kind=FieldType.TEXT, required=False):
    return SimpleNamespace(field=name, label=name.title(), field_type=kind, required=required)


def _klass(id_, label, name=None, active=True, generic=True, released=True, layers=True, desc=''):
    props = SimpleNamespace(layers=[SimpleNamespace(key='main', label='Main', position=1, cols=2,
                                                    fields=[_field('size', FieldType.INTEGER, True), _field('note')])]
                            ) if (generic and layers) else None
    return SimpleNamespace(id=id_, label=label, name=name, klass_prefix='K' if name else None, icon_name='icon',
                           desc=desc, version='1.0' if released else None, identifier='ident', uuid=f'u{id_}',
                           is_active=active, is_generic=generic, release=object() if released else None,
                           properties=props, element_klass=SimpleNamespace(name='sample'), ols_term_id='CHMO:1')


class _Manager:
    def __init__(self):
        self.elements = [_klass(1, 'Zeta', 'zeta', desc='Workflow things'), _klass(2, 'alpha', 'alpha', active=False),
                         _klass(3, 'Sample', 'sample', generic=False), _klass(4, 'Beta', 'beta', released=False)]
        self.segments = [_klass(5, 'Seg')]
        self.datasets = [_klass(6, 'NMR')]

    def load_all_elements(self): return self.elements
    def load_all_segments(self): return self.segments
    def load_all_datasets(self): return self.datasets


INSTANCE = SimpleNamespace(generic_manager=lambda: _Manager())


def test_rows_are_sorted_active_and_summarised():
    rows = data.klass_rows(INSTANCE, 'element')
    assert [r['label'] for r in rows] == ['Beta', 'Sample', 'Zeta']
    zeta = rows[2]
    assert zeta == {'kind': 'element', 'id': 1, 'name': 'zeta', 'label': 'Zeta', 'klass_prefix': 'K',
                    'icon_name': 'icon', 'desc': 'Workflow things', 'version': '1.0', 'identifier': 'ident',
                    'uuid': 'u1', 'is_active': True, 'is_generic': True, 'released': True}
    assert rows[0]['released'] is False and rows[0]['version'] is None
    assert rows[1]['is_generic'] is False


def test_filters_inactive_generic_and_match():
    assert [r['id'] for r in data.klass_rows(INSTANCE, 'element', active_only=False)] == [2, 4, 3, 1]
    assert [r['id'] for r in data.klass_rows(INSTANCE, 'element', generic_only=True)] == [4, 1]
    assert [r['id'] for r in data.klass_rows(INSTANCE, 'element', match='WORKFLOW')] == [1]
    assert [r['id'] for r in data.klass_rows(INSTANCE, 'element', match='bet')] == [4]
    assert data.klass_rows(INSTANCE, 'element', match='nothing') == []


def test_layers_only_when_asked():
    assert 'layers' not in data.klass_rows(INSTANCE, 'element')[0]
    rows = data.klass_rows(INSTANCE, 'element', with_layers=True)
    assert rows[1]['layers'] == []  # a built-in type has no template
    assert rows[2]['layers'] == [{'key': 'main', 'label': 'Main', 'position': 1, 'cols': 2, 'fields': [
        {'field': 'size', 'label': 'Size', 'type': 'integer', 'required': True},
        {'field': 'note', 'label': 'Note', 'type': 'text', 'required': False}]}]


def test_segment_and_dataset_rows_carry_their_extras():
    (seg,) = data.klass_rows(INSTANCE, 'segment')
    assert seg['element_klass'] == 'sample' and 'ols_term_id' not in seg
    (ds,) = data.klass_rows(INSTANCE, 'dataset')
    assert ds['ols_term_id'] == 'CHMO:1' and 'element_klass' not in ds


def test_a_release_copy_that_does_not_parse_does_not_fail_the_listing():
    class Broken(SimpleNamespace):
        @property
        def release(self):
            raise KeyError('old template')

    klass = Broken(**{k: v for k, v in vars(_klass(9, 'Old', 'old')).items() if k != 'release'})
    assert data.klass_row('element', klass)['released'] is True
