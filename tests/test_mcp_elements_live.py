"""Live checks of the record tools (M2.2): each snippet runs against the test ELN."""
import uuid
from datetime import datetime, timedelta

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp.catalog import InvalidArguments


@pytest.fixture()
def ctx(instance_with_collection):
    return instance_with_collection['instance'], instance_with_collection['main_collection']


def _name(prefix='mcp') -> str:
    return f'{prefix}-{uuid.uuid4().hex[:8]}'


def _samples(collection, count):
    out = []
    for smiles in ['C', 'CC', 'CCC', 'CCCC'][:count]:
        sample = collection.new_sample_smiles(smiles)
        sample.save()
        out.append(sample)
    return out


def _cell_line(collection):
    line = collection.new_cell_line(_name('line'), 'ATCC')
    line.properties.update({'amount': 1, 'unit': 'cells', 'passage': 1})
    line.save()
    return line


def test_list_elements_pages_and_filters(ctx):
    instance, main = ctx
    samples = _samples(main, 3)
    first = run_tool('list_elements', {'collection_id': main.id, 'type': 'sample', 'per_page': 2}, instance)
    assert (first['total'], first['page'], first['pages']) == (3, 1, 2) and len(first['items']) == 2
    second = run_tool('list_elements', {'collection_id': main.id, 'type': 'sample', 'per_page': 2, 'page': 2}, instance)
    assert second['page'] == 2 and len(second['items']) == 1
    ids = {i['id'] for i in first['items'] + second['items']}
    assert ids == {s.id for s in samples}
    item = first['items'][0]
    assert set(item) == {'id', 'short_label', 'name', 'element_type', 'updated_at'} and item['element_type'] == 'sample'
    assert item['short_label']
    with pytest.raises(IndexError):
        run_tool('list_elements', {'collection_id': main.id, 'type': 'sample', 'per_page': 2, 'page': 3}, instance)

    future = (datetime.now() + timedelta(days=1)).isoformat()
    past = (datetime.now() - timedelta(days=1)).isoformat()
    assert run_tool('list_elements', {'collection_id': main.id, 'type': 'sample', 'updated_from': future},
                    instance)['total'] == 0
    assert run_tool('list_elements', {'collection_id': main.id, 'type': 'sample', 'updated_from': past,
                                      'updated_to': future}, instance)['total'] == 3
    assert run_tool('list_elements', {'collection_id': main.id, 'type': 'sample', 'product_only': True},
                    instance)['total'] == 0
    assert run_tool('list_elements', {'collection_id': main.id, 'type': 'reaction'}, instance)['items'] == []
    with pytest.raises(ValueError, match='ISO'):
        run_tool('list_elements', {'collection_id': main.id, 'type': 'sample', 'updated_from': 'yesterday'}, instance)
    with pytest.raises(InvalidArguments, match='generic_name'):
        run_tool('list_elements', {'collection_id': main.id, 'type': 'generic'}, instance)


def test_list_elements_other_types(ctx):
    instance, main = ctx
    plate = main.new_wellplate()
    plate.save()
    assert [i['id'] for i in run_tool('list_elements', {'collection_id': main.id, 'type': 'wellplate'},
                                      instance)['items']] == [plate.id]
    line = _cell_line(main)
    assert [i['id'] for i in run_tool('list_elements', {'collection_id': main.id, 'type': 'cell_line',
                                                        'per_page': 50}, instance)['items']] == [line.id]
    template = instance.new_vessel_template(_name('flask'), vessel_type='flask', volume_amount=10, volume_unit='ml',
                                            material_type='glass').save()
    try:
        vessels = [main.new_vessel(template, name=f'v{i}') for i in range(3)]
        listing = run_tool('list_elements', {'collection_id': main.id, 'type': 'vessel', 'per_page': 2}, instance)
        assert listing['total'] == 3 and listing['pages'] == 2 and len(listing['items']) == 2
        page2 = run_tool('list_elements', {'collection_id': main.id, 'type': 'vessel', 'per_page': 2, 'page': 2},
                         instance)
        assert {i['id'] for i in listing['items'] + page2['items']} == {v.id for v in vessels}
    finally:
        for vessel in main.get_vessels():
            vessel.delete()
        template.delete()
    generic = main.new_generic('try')
    generic.save()
    found = run_tool('list_elements', {'collection_id': main.id, 'type': 'generic', 'generic_name': 'try'}, instance)
    assert [i['id'] for i in found['items']] == [generic.id] and found['items'][0]['element_type'] == 'try'


def test_get_elements_json_fields_and_vessel(ctx):
    instance, main = ctx
    a, b = _samples(main, 2)
    full = run_tool('get_elements', {'type': 'sample', 'ids': [b.id, a.id]}, instance)
    assert [r['id'] for r in full] == [b.id, a.id] and full[0]['type'] == 'sample'
    assert full[0]['data']['id'] == b.id and 'molecule' in full[0]['data']
    part = run_tool('get_elements', {'type': 'sample', 'ids': [a.id], 'fields': ['name', 'nothing_here']}, instance)
    assert part[0]['data'] == {'name': a.properties['name'], 'nothing_here': None}

    plate = main.new_wellplate()
    plate.properties['name'] = 'plate-x'
    plate.save()
    got = run_tool('get_elements', {'type': 'wellplate', 'ids': [plate.id], 'fields': ['name']}, instance)
    assert got[0]['data'] == {'name': 'plate-x'}

    template = instance.new_vessel_template(_name('flask'), vessel_type='flask', volume_amount=10, volume_unit='ml',
                                            material_type='glass').save()
    vessel = main.new_vessel(template, name='vessel-x')
    try:
        data = run_tool('get_elements', {'type': 'vessel', 'ids': [vessel.id]}, instance)
        assert data[0]['data']['name'] == 'vessel-x' and data[0]['id'] == vessel.id
        assert run_tool('get_elements', {'type': 'vessel', 'ids': [vessel.id], 'fields': ['name']},
                        instance)[0]['data'] == {'name': 'vessel-x'}
    finally:
        vessel.delete()
        template.delete()
    generic = main.new_generic('wrk')
    generic.save()
    data = run_tool('get_elements', {'type': 'generic', 'generic_name': 'wrk', 'ids': [generic.id],
                                     'fields': ['Nr 1']}, instance)
    assert data[0]['data'] == {'Nr 1': {'name_one': None}}
    with pytest.raises(InvalidArguments):
        run_tool('get_elements', {'type': 'sample', 'ids': []}, instance)
    with pytest.raises(InvalidArguments):
        run_tool('get_elements', {'type': 'sample', 'ids': list(range(1, 27))}, instance)
    with pytest.raises(InvalidArguments):
        run_tool('get_elements', {'type': 'sample', 'ids': ['x']}, instance)


def test_create_elements_each_type(ctx):
    instance, main = ctx
    made = run_tool('create_elements', {'collection_id': main.id, 'type': 'wellplate',
                                        'fields': {'name': 'mcp plate'}}, instance)
    assert made['type'] == 'wellplate' and isinstance(made['id'], int)
    assert instance.get_wellplate(made['id']).properties['name'] == 'mcp plate'

    made = run_tool('create_elements', {'collection_id': main.id, 'type': 'screen',
                                        'fields': {'name': 'mcp screen', 'collaborator': 'Ada'}}, instance)
    screen = instance.get_screen(made['id'])
    assert (screen.properties['name'], screen.properties['collaborator']) == ('mcp screen', 'Ada')

    made = run_tool('create_elements', {'collection_id': main.id, 'type': 'research_plan',
                                        'fields': {'name': 'mcp plan'}}, instance)
    assert instance.get_research_plan(made['id']).name == 'mcp plan'

    made = run_tool('create_elements', {'collection_id': main.id, 'type': 'device_description',
                                        'fields': {'name': 'mcp device', 'serial_number': 'SN-9'}}, instance)
    device = instance.get_device_description(made['id'])
    assert (device.properties['name'], device.properties['serial_number']) == ('mcp device', 'SN-9')

    material = _name('line')
    made = run_tool('create_elements', {'collection_id': main.id, 'type': 'cell_line', 'material_name': material,
                                        'source': 'ATCC', 'fields': {'passage': 3, 'amount': 10, 'unit': 'cells'}},
                    instance)
    line = instance.get_cell_line(made['id'])
    assert line.material['name'] == material and line.properties['passage'] == 3

    made = run_tool('create_elements', {'collection_id': main.id, 'type': 'sequence_based_macromolecule_sample',
                                        'uniprot': 'P69905', 'fields': {'name': 'mcp hb'}}, instance)
    assert instance.get_sbmm_sample(made['id']).properties['name'] == 'mcp hb'

    made = run_tool('create_elements', {'collection_id': main.id, 'type': 'generic', 'klass': 'wrk',
                                        'fields': {'Nr 1': {'name_one': 'hello'}}}, instance)
    assert made['type'] == 'wrk' and instance.get_generic_by_name('wrk', made['id']).properties['Nr 1']['name_one'] == 'hello'

    template = instance.new_vessel_template(_name('flask'), vessel_type='flask', volume_amount=10, volume_unit='ml',
                                            material_type='glass').save()
    try:
        made = run_tool('create_elements', {'collection_id': main.id, 'type': 'vessel', 'template_id': template.id,
                                            'fields': {'name': 'mcp vessel', 'weight_amount': 1.5,
                                                       'weight_unit': 'g'}}, instance)
        vessel = instance.get_vessel(made['id'])
        assert (vessel.name, vessel.weight_amount) == ('mcp vessel', 1.5) and made['type'] == 'vessel'
    finally:
        for v in main.get_vessels():
            v.delete()
        template.delete()

    for bad in ({'type': 'cell_line'}, {'type': 'vessel'}, {'type': 'generic'},
                {'type': 'sequence_based_macromolecule_sample'}, {'type': 'sample'}):
        with pytest.raises(InvalidArguments):
            run_tool('create_elements', {'collection_id': main.id} | bad, instance)
    with pytest.raises(ValueError):  # the type's own validation on saving
        run_tool('create_elements', {'collection_id': main.id, 'type': 'wellplate',
                                     'fields': {'name': 3, 'no_such_property': 1}}, instance)


def test_update_records(ctx):
    instance, main = ctx
    plates = [main.new_wellplate() for _ in range(2)]
    for plate in plates:
        plate.save()
    result = run_tool('update_records', {'type': 'wellplate', 'updates': [
        {'id': plates[0].id, 'fields': {'name': 'renamed 1'}}, {'id': plates[1].id, 'fields': {'name': 'renamed 2'}}]},
        instance)
    assert result == {'type': 'wellplate', 'saved': [plates[0].id, plates[1].id]}
    assert instance.get_wellplate(plates[1].id).properties['name'] == 'renamed 2'

    sample = _samples(main, 1)[0]
    run_tool('update_records', {'type': 'sample', 'updates': [{'id': sample.id, 'fields': {'name': 'mcp sample',
                                                                                          'description': 'text'}}]}, instance)
    again = instance.get_sample(sample.id)
    assert (again.properties['name'], again.properties['description']) == ('mcp sample', 'text')

    generic = main.new_generic('wrk')
    generic.save()
    run_tool('update_records', {'type': 'generic', 'generic_name': 'wrk', 'updates': [
        {'id': generic.id, 'fields': {'Nr 1': {'name_one': 'x1'}}}]}, instance)
    assert instance.get_generic_by_name('wrk', generic.id).properties['Nr 1']['name_one'] == 'x1'

    template = instance.new_vessel_template(_name('flask'), vessel_type='flask', volume_amount=10, volume_unit='ml',
                                            material_type='glass').save()
    vessel = main.new_vessel(template, name='before')
    try:
        run_tool('update_records', {'type': 'vessel', 'updates': [{'id': vessel.id, 'fields': {'name': 'after'}}]},
                 instance)
        assert instance.get_vessel(vessel.id).name == 'after'
        with pytest.raises(ValueError, match='no field'):
            run_tool('update_records', {'type': 'vessel', 'updates': [{'id': vessel.id, 'fields': {'colour': 'x'}}]},
                     instance)
    finally:
        vessel.delete()
        template.delete()
    with pytest.raises(ValueError, match='short label|short_label'):
        run_tool('update_records', {'type': 'sample', 'updates': [{'id': sample.id, 'fields': {'short_label': 'X-1'}}]},
                 instance)
    with pytest.raises(InvalidArguments):
        run_tool('update_records', {'type': 'sample', 'updates': []}, instance)


def test_split_elements(ctx):
    instance, main = ctx
    sample = _samples(main, 1)[0]
    parent_label = instance.get_sample(sample.id).short_label
    out = run_tool('split_elements', {'collection_id': main.id, 'type': 'sample', 'ids': [sample.id]}, instance)
    assert len(out) == 1 and out[0]['type'] == 'sample' and out[0]['id'] != sample.id
    assert instance.get_sample(out[0]['id']).short_label.startswith(parent_label + '-')

    plate = main.new_wellplate()
    plate.save()
    out = run_tool('split_elements', {'collection_id': main.id, 'type': 'wellplate', 'ids': [plate.id]}, instance)
    assert out[0]['type'] == 'wellplate' and out[0]['id'] != plate.id

    device = main.new_device_description()
    device.properties['name'] = 'splittable'
    device.save()
    out = run_tool('split_elements', {'collection_id': main.id, 'type': 'device_description', 'ids': [device.id]},
                   instance)
    assert out[0]['id'] != device.id

    line = _cell_line(main)
    out = run_tool('split_elements', {'collection_id': main.id, 'type': 'cell_line', 'ids': [line.id]}, instance)
    assert out[0]['type'] == 'cell_line' and out[0]['id'] != line.id
    assert instance.get_cell_line(out[0]['id']).material['name'] == line.material['name']

    sbmm = main.new_sbmm_sample('P69905')
    sbmm.properties['name'] = 'split me'
    sbmm.save()
    out = run_tool('split_elements', {'collection_id': main.id, 'type': 'sequence_based_macromolecule_sample',
                                      'ids': [sbmm.id]}, instance)
    assert out[0]['id'] != sbmm.id

    generic = main.new_generic('wrk')
    generic.save()
    out = run_tool('split_elements', {'collection_id': main.id, 'type': 'generic', 'generic_name': 'wrk',
                                      'ids': [generic.id]}, instance)
    assert out[0]['id'] != generic.id
    with pytest.raises(InvalidArguments):
        run_tool('split_elements', {'collection_id': main.id, 'type': 'reaction', 'ids': [1]}, instance)
