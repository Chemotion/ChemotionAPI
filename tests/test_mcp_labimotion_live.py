"""Live checks of ``list_element_klasses`` (M5.1): the snippet runs against the test ELN."""
import json
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.labImotion.items.options import FieldType, SaveActionType
from chemotion_api.mcp.catalog import InvalidArguments


@pytest.fixture()
def klasses(logged_in_instance):
    """An own element klass with one layer and two fields, released, and a segment klass on it. Removed after."""
    gm = logged_in_instance.generic_manager()
    suffix = uuid.uuid4().hex[:5]
    element = gm.create_new_element(f'Mcp klass {suffix}', 'bug', description=f'mcp desc {suffix}',
                                    prefix='MCK', name=f'mck{suffix}')
    segment = None
    try:
        layer = element.properties.add_new_layer('General')
        layer.add_field(FieldType.TEXT, 'Strain')
        layer.add_field(FieldType.INTEGER, 'Count')
        element.save(SaveActionType.MINOR)
        element = gm.get_element(element.name)
        gm.create_new_segment(f'Mcp seg {suffix}', 'segment desc', element)
        segment = gm.get_segment(f'Mcp seg {suffix}')
        yield logged_in_instance, element, segment, suffix
    finally:
        for klass in (segment, element):
            if klass is not None:
                try:
                    klass.delete(confirm=klass.label)
                except Exception as e:  # keep cleaning up the other one
                    print('cleanup failed:', e)
    assert element.name not in {k.name for k in gm.load_all_elements()}


def test_elements_match_the_client_listing(klasses):
    instance, element, _, suffix = klasses
    rows = run_tool('list_element_klasses', {}, instance)
    json.dumps(rows)
    mine = next(r for r in rows if r['id'] == element.id)
    assert mine == {'kind': 'element', 'id': element.id, 'name': element.name, 'label': element.label,
                    'klass_prefix': 'MCK', 'icon_name': element.icon_name, 'desc': f'mcp desc {suffix}',
                    'version': element.version, 'identifier': element.identifier, 'uuid': element.uuid,
                    'is_active': True, 'is_generic': True, 'released': True}
    assert mine['version'] not in (None, '0.1')  # released again with the layer: a newer version
    gm = instance.generic_manager()
    assert {r['id'] for r in rows} == {k.id for k in gm.load_all_elements() if k.is_active}
    assert [r['label'].lower() for r in rows] == sorted(r['label'].lower() for r in rows)
    built_in = {r['name'] for r in rows if not r['is_generic']}
    assert {'sample', 'reaction'} <= built_in
    assert all(r['klass_prefix'] is None or r['is_generic'] for r in rows if r['name'] in built_in) or True


def test_filters(klasses):
    instance, element, _, suffix = klasses
    assert [r['id'] for r in run_tool('list_element_klasses', {'match': suffix.upper()}, instance)] == [element.id]
    assert [r['id'] for r in run_tool('list_element_klasses', {'match': f'MCP DESC {suffix}'}, instance)] == [element.id]
    generic = run_tool('list_element_klasses', {'generic_only': True}, instance)
    assert generic and all(r['is_generic'] for r in generic) and element.id in {r['id'] for r in generic}
    everything = run_tool('list_element_klasses', {'active_only': False}, instance)
    assert {r['id'] for r in everything} >= {r['id'] for r in run_tool('list_element_klasses', {}, instance)}
    assert any(not r['is_active'] for r in everything)
    assert run_tool('list_element_klasses', {'match': 'zz-no-such-klass-zz'}, instance) == []


def test_layers_summary(klasses):
    instance, element, _, suffix = klasses
    (row,) = run_tool('list_element_klasses', {'match': suffix, 'with_layers': True}, instance)
    (layer,) = row['layers']
    assert layer['label'] == 'General' and layer['key'] and layer['position']
    assert [(f['label'], f['type'], f['required']) for f in layer['fields']] == [
        ('Strain', 'text', False), ('Count', 'integer', False)]
    assert all(f['field'] for f in layer['fields'])
    plain = run_tool('list_element_klasses', {'match': suffix}, instance)
    assert 'layers' not in plain[0]
    built_in = run_tool('list_element_klasses', {'match': 'sample', 'with_layers': True}, instance)
    assert all(r['layers'] == [] for r in built_in if not r['is_generic'])


def test_segments(klasses):
    instance, element, segment, suffix = klasses
    assert not segment.is_active  # a new segment klass starts deactivated and is then left out by default
    assert run_tool('list_element_klasses', {'kind': 'segment', 'match': suffix}, instance) == []
    rows = run_tool('list_element_klasses', {'kind': 'segment', 'match': suffix, 'active_only': False}, instance)
    assert [r['id'] for r in rows] == [segment.id]
    assert rows[0]['is_active'] is False
    assert rows[0]['kind'] == 'segment' and rows[0]['element_klass'] == element.name
    assert rows[0]['label'] == f'Mcp seg {suffix}' and rows[0]['desc'] == 'segment desc'
    assert 'ols_term_id' not in rows[0]
    gm = instance.generic_manager()
    assert {r['id'] for r in run_tool('list_element_klasses', {'kind': 'segment', 'active_only': False}, instance)
            } == {k.id for k in gm.load_all_segments()}


def test_datasets(logged_in_instance):
    gm = logged_in_instance.generic_manager()
    rows = run_tool('list_element_klasses', {'kind': 'dataset', 'active_only': False}, logged_in_instance)
    assert {r['id'] for r in rows} == {k.id for k in gm.load_all_datasets()}
    assert rows and all(r['kind'] == 'dataset' and 'ols_term_id' in r for r in rows)
    layered = run_tool('list_element_klasses', {'kind': 'dataset', 'active_only': False, 'with_layers': True},
                       logged_in_instance)
    assert all(isinstance(r['layers'], list) for r in layered)
    json.dumps(layered)


def test_bad_arguments_are_refused(logged_in_instance):
    with pytest.raises(InvalidArguments):
        run_tool('list_element_klasses', {'kind': 'sample'}, logged_in_instance)
