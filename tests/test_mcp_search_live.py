"""Live checks of the search tools (M2.3): each snippet runs against the test ELN."""
import random
import string

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp.catalog import InvalidArguments


@pytest.fixture()
def ctx(instance_with_collection):
    return instance_with_collection['instance'], instance_with_collection['main_collection']


def _token() -> str:
    """A word nobody else uses: the ELN's text index matches words, so it is letters only."""
    return ''.join(random.choices(string.ascii_lowercase, k=14))


def _sample(collection, smiles='C', **properties):
    sample = collection.new_sample_smiles(smiles)
    for key, value in properties.items():
        sample.properties[key] = value
    sample.save()
    return sample


def _reaction(collection, name, **properties):
    reaction = collection.new_reaction()
    reaction.properties['name'] = name
    for key, value in properties.items():
        reaction.properties[key] = value
    reaction.save()
    return reaction


def _ids(result, kind):
    return {item['id'] for item in result.get(kind, {}).get('items', [])}


def test_search_elements_by_text_and_scope(ctx):
    instance, main = ctx
    token = _token()
    sample = _sample(main, name=f'{token} sample')
    reaction = _reaction(main, f'{token} reaction')
    plate = main.new_wellplate()
    plate.properties['name'] = f'{token} plate'
    plate.save()

    result = run_tool('search_elements', {'text': token.upper(), 'collection_id': main.id}, instance)
    assert sample.id in _ids(result, 'sample') and reaction.id in _ids(result, 'reaction')
    assert plate.id in _ids(result, 'wellplate')
    item = next(i for i in result['sample']['items'] if i['id'] == sample.id)
    assert item['name'] == f'{token} sample' and item['short_label']
    assert result['sample']['total'] >= 1

    only = run_tool('search_elements', {'text': token, 'collection_id': main.id, 'types': ['reaction']}, instance)
    assert set(only) == {'reaction'} and only['reaction']['items'][0]['id'] == reaction.id
    limited = run_tool('search_elements', {'text': token, 'collection_id': main.id, 'per_page': 1}, instance)
    assert all(len(v['items']) <= 1 for v in limited.values())
    unrelated = run_tool('search_elements', {'text': _token(), 'collection_id': main.id}, instance)
    assert sample.id not in _ids(unrelated, 'sample') and reaction.id not in _ids(unrelated, 'reaction')
    # another collection does not see them
    other = instance.get_root_collection().find(label='chemotion-repository.net')
    assert other and run_tool('search_elements', {'text': token, 'collection_id': other[0].id}, instance) == {}
    with pytest.raises(InvalidArguments):
        run_tool('search_elements', {'text': 'a', 'code': '123456'}, instance)
    with pytest.raises(InvalidArguments):
        run_tool('search_elements', {}, instance)
    with pytest.raises(InvalidArguments):
        run_tool('search_elements', {'code': '12ab'}, instance)


def test_search_elements_by_code(ctx):
    instance, main = ctx
    sample = _sample(main)
    reaction = _reaction(main, 'coded')
    for record, kind in ((sample, 'sample'), (reaction, 'reaction')):
        record.load()
        code = record.json_data['code_log']['value_sm']
        found = run_tool('search_elements', {'code': code}, instance)
        assert found['source'] == kind and found['source_id'] == record.id
        assert found['record']['id'] == record.id and found['record']['type'] == kind
        assert found['record']['short_label'] == record.short_label
    with pytest.raises(ValueError, match='No record'):
        run_tool('search_elements', {'code': '999999'}, instance)


def test_search_text_names_the_matching_field(ctx):
    instance, main = ctx
    token = _token()
    by_name = _sample(main, name=f'{token} named')
    by_description = _sample(main, 'CC', description=f'about {token}')
    reaction = _reaction(main, 'plain', conditions=f'{token} at rt')
    note_sample = _sample(main, 'CCC')
    note_sample.set_private_note(f'secret {token}')
    result = run_tool('search_text', {'text': token, 'collection_id': main.id}, instance)
    hits = {(h['type'], h['id']): h['matched_fields'] for h in result['hits']}
    assert hits[('sample', by_name.id)] == ['name']
    assert hits[('sample', by_description.id)] == ['description']
    assert hits[('reaction', reaction.id)] == ['conditions']
    assert hits[('sample', note_sample.id)] == ['private_note']
    assert result['not_searched'] == {}
    assert next(h for h in result['hits'] if h['id'] == by_name.id)['name'] == f'{token} named'

    only = run_tool('search_text', {'text': token, 'collection_id': main.id, 'types': ['reaction'],
                                    'fields': ['conditions', 'name']}, instance)
    assert [(h['type'], h['id']) for h in only['hits']] == [('reaction', reaction.id)]
    assert run_tool('search_text', {'text': _token(), 'collection_id': main.id}, instance)['hits'] == []
    capped = run_tool('search_text', {'text': token, 'collection_id': main.id, 'types': ['sample'],
                                      'fields': ['name', 'description', 'private_note'], 'limit': 1}, instance)
    assert len(capped['hits']) == 3  # one hit per field


def test_search_advanced_sample_and_reaction(ctx):
    instance, main = ctx
    token = _token()
    a = _sample(main, name=f'{token}-alpha', external_label='EXT-A')
    b = _sample(main, 'CC', name=f'{token}-beta')
    r = _reaction(main, f'{token} reaction', status='Planned', temperature={'userText': '45', 'valueUnit': '°C'})

    found = run_tool('search_advanced', {'collection_id': main.id, 'type': 'sample', 'conditions': [
        {'field': 'name', 'value': token}]}, instance)
    assert {i['id'] for i in found['items']} == {a.id, b.id} and found['total'] == 2
    assert found['items'][0]['short_label']

    either = run_tool('search_advanced', {'collection_id': main.id, 'type': 'sample', 'conditions': [
        {'field': 'name', 'value': 'alpha'}, {'field': 'name', 'value': 'beta', 'connector': 'or'}]}, instance)
    assert {i['id'] for i in either['items']} >= {a.id, b.id}
    both = run_tool('search_advanced', {'collection_id': main.id, 'type': 'sample', 'conditions': [
        {'field': 'name', 'value': token}, {'field': 'external_label', 'value': 'EXT-A', 'match': 'exact'}]}, instance)
    assert [i['id'] for i in both['items']] == [a.id]
    nots = run_tool('search_advanced', {'collection_id': main.id, 'type': 'sample', 'conditions': [
        {'field': 'name', 'value': token}, {'field': 'name', 'value': 'beta', 'match': 'not_like'}]}, instance)
    assert [i['id'] for i in nots['items']] == [a.id]
    limited = run_tool('search_advanced', {'collection_id': main.id, 'type': 'sample', 'limit': 1, 'conditions': [
        {'field': 'name', 'value': token}]}, instance)
    assert len(limited['items']) == 1 and limited['total'] == 2

    rx = run_tool('search_advanced', {'collection_id': main.id, 'type': 'reaction', 'conditions': [
        {'field': 'name', 'value': token}, {'field': 'status', 'value': 'Planned', 'match': 'exact'}]}, instance)
    assert [i['id'] for i in rx['items']] == [r.id]
    hot = run_tool('search_advanced', {'collection_id': main.id, 'type': 'reaction', 'conditions': [
        {'field': 'name', 'value': token}, {'field': 'temperature_in_c', 'value': '30', 'match': 'bigger_than'}]},
        instance)
    assert [i['id'] for i in hot['items']] == [r.id]
    cold = run_tool('search_advanced', {'collection_id': main.id, 'type': 'reaction', 'conditions': [
        {'field': 'name', 'value': token}, {'field': 'temperature_in_c', 'value': '30', 'match': 'less_than'}]},
        instance)
    assert cold['items'] == []
    with pytest.raises(InvalidArguments):
        run_tool('search_advanced', {'collection_id': main.id, 'type': 'sample', 'conditions': [
            {'field': 'status', 'value': 'x'}]}, instance)


def test_search_advanced_other_types(ctx):
    instance, main = ctx
    token = _token()
    plate = main.new_wellplate()
    plate.properties['name'] = f'{token} plate'
    plate.save()
    screen = main.new_screen()
    screen.properties.update({'name': f'{token} screen', 'conditions': f'{token} cond'})
    screen.save()
    plan = main.new_research_plan()
    plan.name = f'{token} plan'
    plan.save()
    device = main.new_device_description()
    device.properties.update({'name': f'{token} device', 'serial_number': f'SN-{token}'})
    device.save()
    line = main.new_cell_line(f'{token} material', 'ATCC')
    line.properties.update({'amount': 1, 'unit': 'cells', 'passage': 1})
    line.save()
    sbmm = main.new_sbmm_sample('P69905')
    sbmm.properties['name'] = f'{token} protein'
    sbmm.save()

    cases = [('wellplate', 'name', plate), ('screen', 'name', screen), ('screen', 'conditions', screen),
             ('research_plan', 'name', plan), ('device_description', 'name', device),
             ('device_description', 'serial_number', device), ('cell_line', 'material_name', line),
             ('sequence_based_macromolecule_sample', 'name', sbmm)]
    for kind, field, record in cases:
        found = run_tool('search_advanced', {'collection_id': main.id, 'type': kind, 'conditions': [
            {'field': field, 'value': token}]}, instance)
        assert [i['id'] for i in found['items']] == [record.id], (kind, field)
        assert found['total'] == 1
    none = run_tool('search_advanced', {'collection_id': main.id, 'type': 'wellplate', 'conditions': [
        {'field': 'name', 'value': _token()}]}, instance)
    assert none == {'total': 0, 'items': []}


def test_search_structure_modes_and_limits(ctx):
    instance, main = ctx
    phenol = _sample(main, 'c1ccccc1O', name='mcp phenol')
    benzene = _sample(main, 'c1ccccc1', name='mcp benzene')
    methane = _sample(main, 'C', name='mcp methane')
    sub = run_tool('search_structure', {'structure': 'c1ccccc1', 'mode': 'substructure',
                                        'collection_id': main.id}, instance)
    assert _ids(sub, 'sample') == {phenol.id, benzene.id} and sub['sample']['total'] == 2
    assert methane.id not in _ids(sub, 'sample')
    similar = run_tool('search_structure', {'structure': 'c1ccccc1', 'mode': 'similar', 'threshold': 0.99,
                                            'collection_id': main.id}, instance)
    assert _ids(similar, 'sample') == {benzene.id}
    limited = run_tool('search_structure', {'structure': 'c1ccccc1', 'mode': 'substructure', 'limit': 1,
                                            'collection_id': main.id}, instance)
    assert len(limited['sample']['items']) == 1 and limited['sample']['total'] == 2
    molfile = benzene.molfile if hasattr(benzene, 'molfile') else None
    if molfile:
        by_molfile = run_tool('search_structure', {'structure': molfile, 'mode': 'similar', 'threshold': 0.99,
                                                   'collection_id': main.id}, instance)
        assert benzene.id in _ids(by_molfile, 'sample')
    assert run_tool('search_structure', {'structure': 'c1ccccc1', 'mode': 'substructure'}, instance)['sample']['total'] >= 2
    with pytest.raises(InvalidArguments):
        run_tool('search_structure', {'structure': 'C', 'mode': 'similar', 'threshold': 2}, instance)


def test_find_similar_reactions_by_role(ctx):
    instance, main = ctx
    reaction = main.new_reaction()
    reaction.properties['name'] = 'mcp roles'
    reaction.properties['starting_materials'].append(_sample(main, 'c1ccccc1'))
    reaction.properties['reactants'].append(_sample(main, 'CCO'))
    reaction.properties['products'].append(_sample(main, 'c1ccccc1O'))
    reaction.save()

    def run(**args):
        return run_tool('find_similar_reactions', {'structure': 'c1ccccc1', 'collection_id': main.id} | args, instance)

    anyrole = run()
    assert [h['id'] for h in anyrole] == [reaction.id]
    assert set(anyrole[0]['matched_roles']) == {'starting_material', 'product'}
    assert set(anyrole[0]) == {'id', 'short_label', 'name', 'status', 'matched_roles'} and anyrole[0]['name'] == 'mcp roles'
    assert run(role='product')[0]['matched_roles'] == ['product']
    assert run(role='starting_material')[0]['matched_roles'] == ['starting_material']
    assert run(role='reactant') == []
    assert [h['id'] for h in run(structure='CCO', role='reactant')] == [reaction.id]
    assert run(structure='CCO', role='product') == []
    exact = run(mode='similar', threshold=0.99, role='starting_material')
    assert [h['id'] for h in exact] == [reaction.id]
    assert run(mode='similar', threshold=0.99, role='product', structure='c1ccccc1') == []
    assert len(run(limit=1)) <= 1
