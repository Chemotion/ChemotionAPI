"""Live checks of the extended record tools (M8.3) against the test ELN.

Everything is created in a collection labelled ``zz_m8_records_*``, which is deleted afterwards.
"""
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp import catalog


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


@pytest.fixture()
def col(logged_in_instance):
    instance = logged_in_instance
    label = 'zz_m8_records_' + uuid.uuid4().hex[:8]
    root = instance.get_root_collection()
    root.add_collection(label)
    root.save()
    yield instance, instance.get_root_collection().get_collection(label)
    root = instance.get_root_collection()
    collection = root.get_collection(label)
    for reactions in (list(collection.get_reactions(per_page=100)),):
        if reactions:
            collection.delete_elements(*reactions, delete_subsamples=True)
    rest = list(collection.get_samples(per_page=100))
    if rest:
        collection.delete_elements(*rest)
    collection.delete()
    root.save()


def test_list_solvents(col):
    instance, _ = col
    names = run_tool('list_solvents', {}, instance)
    assert names and all(isinstance(n, str) for n in names)


def test_create_samples(col):
    instance, c = col
    solvent = run_tool('list_solvents', {}, instance)[0]
    result = run_tool('create_samples', {'collection_id': c.id, 'samples': [
        {'smiles': 'CCO', 'fields': {'name': 'ethanol', 'purity': 0.9}, 'amount': {'value': 2.0, 'unit': 'g'}},
        {'molfile': '\n  Ketcher\n\n  2  1  0  0  0  0  0  0  0  0999 V2000\n    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0\n'
                    '    1.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0\n  1  2  1  0  0  0  0\nM  END\n'},
        {'solvent': solvent}]}, instance)
    assert result['collection_id'] == c.id and len(result['samples']) == 3
    first = instance.get_sample(result['samples'][0]['id'])
    assert first.properties['name'] == 'ethanol' and first.properties['purity'] == 0.9
    assert first.properties['target_amount']['value'] == 2.0
    assert result['samples'][0]['inchikey'] == 'LFQSCWFLJHTTHZ-UHFFFAOYSA-N'
    assert {s.id for s in c.get_samples(per_page=100)} == {r['id'] for r in result['samples']}


def test_create_samples_failure_names_saved_ones(col):
    instance, c = col
    with pytest.raises(RuntimeError, match=r'Sample 1 was not created.*Saved before it: \d+'):
        run_tool('create_samples', {'collection_id': c.id, 'samples': [
            {'smiles': 'C'}, {'smiles': 'C', 'fields': {'solvent': [{'name': 'no such solvent'}]}}]}, instance)
    assert len(list(c.get_samples(per_page=100))) == 1


def test_create_reaction_and_edit_materials(col):
    instance, c = col
    existing = run_tool('create_samples', {'collection_id': c.id, 'samples': [{'smiles': 'CCO'}]}, instance)['samples'][0]
    created = run_tool('create_reaction', {
        'collection_id': c.id, 'fields': {'name': 'm8 reaction', 'description': 'd', 'status': 'Planned'},
        'materials': [
            {'role': 'starting_materials', 'sample_id': existing['id'], 'amount': {'value': 1.0, 'unit': 'g'},
             'reference': True},
            {'role': 'products', 'smiles': 'CC=O', 'amount': {'value': 0.5, 'unit': 'g'}}]}, instance)
    assert created['name'] == 'm8 reaction' and [m['role'] for m in created['materials']] == ['starting_materials', 'products']
    reaction = instance.get_reaction(created['id'])
    assert reaction.properties['name'] == 'm8 reaction'
    assert len(reaction.starting_materials) == 1 and len(reaction.products) == 1
    assert reaction.reference_sample is not None

    added = run_tool('edit_reaction_materials', {
        'reaction_id': created['id'], 'action': 'add', 'collection_id': c.id,
        'materials': [{'role': 'reactants', 'smiles': 'CCC', 'amount': {'value': 2.0, 'unit': 'g'}},
                      {'role': 'solvents', 'solvent': run_tool('list_solvents', {}, instance)[0]}]}, instance)
    assert [m['role'] for m in added['materials']] == ['reactants', 'solvents']
    reaction = instance.get_reaction(created['id'])
    assert len(reaction.reactants) == 1 and len(reaction.solvents) == 1

    reactant = reaction.reactants[0].id
    updated = run_tool('edit_reaction_materials', {
        'reaction_id': created['id'], 'action': 'update',
        'updates': [{'sample_id': reactant, 'amount': {'value': 3.0, 'unit': 'g'}}]}, instance)
    assert updated['materials'][0]['id'] == reactant and updated['materials'][0]['amount']['value'] == 3.0
    assert instance.get_reaction(created['id']).reactants[0].properties['target_amount']['value'] == 3.0
    by_equivalent = run_tool('edit_reaction_materials', {
        'reaction_id': created['id'], 'action': 'update', 'updates': [{'sample_id': reactant, 'equivalent': 2.0}]}, instance)
    assert by_equivalent['materials'][0]['equivalent'] == 2.0       # the ELN derives the amount from the reference
    with pytest.raises(ValueError, match='Nothing was changed'):
        run_tool('edit_reaction_materials', {'reaction_id': created['id'], 'action': 'update',
                                             'updates': [{'sample_id': existing['id'], 'waste': True}]}, instance)
    with pytest.raises(ValueError, match='needs a collection'):
        run_tool('edit_reaction_materials', {'reaction_id': created['id'], 'action': 'add',
                                             'materials': [{'role': 'reactants', 'smiles': 'C'}]}, instance)


def test_reaction_materials_regressions(col):
    """Review fixes: new materials report their saved ids, an equivalent before the reference entry is
    relative to it, `reference: false` clears the reference, and a product cannot become the reference."""
    instance, c = col
    created = run_tool('create_reaction', {
        'collection_id': c.id, 'fields': {'name': 'm8 order'},
        'materials': [
            {'role': 'reactants', 'smiles': 'CCC', 'equivalent': 2.0},
            {'role': 'starting_materials', 'smiles': 'CCO', 'amount': {'value': 1.0, 'unit': 'g'}, 'reference': True},
            {'role': 'products', 'smiles': 'CC=O'}]}, instance)
    ids = [m['id'] for m in created['materials']]
    assert all(isinstance(i, int) for i in ids)
    reaction = instance.get_reaction(created['id'])
    assert [reaction.reactants[0].id, reaction.starting_materials[0].id, reaction.products[0].id] == ids
    assert reaction.reference_sample.id == ids[1]
    assert reaction.reactants[0].properties['equivalent'] == 2.0
    with pytest.raises(ValueError, match='Only a starting material or reactant'):
        run_tool('edit_reaction_materials', {'reaction_id': created['id'], 'action': 'update',
                                             'updates': [{'sample_id': ids[2], 'reference': True}]}, instance)
    assert instance.get_reaction(created['id']).reference_sample.id == ids[1]
    run_tool('edit_reaction_materials', {'reaction_id': created['id'], 'action': 'update',
                                         'updates': [{'sample_id': ids[1], 'reference': False}]}, instance)
    assert instance.get_reaction(created['id']).reference_sample is None


def test_locate_record(col):
    instance, c = col
    sample = run_tool('create_samples', {'collection_id': c.id, 'samples': [{'smiles': 'C'}]}, instance)['samples'][0]
    found = run_tool('locate_record', {'type': 'sample', 'id': sample['id'], 'measurements': True}, instance)
    assert found['type'] == 'sample' and found['id'] == sample['id']
    assert found['url'].endswith(f"/sample/{sample['id']}") and '/mydb/collection/' in found['url']
    assert found['collection']['id'] in {c.id, instance.get_root_collection().id} or found['collection']['label']
    assert found['measurements'] == []
    assert 'measurements' not in run_tool('locate_record', {'type': 'sample', 'id': sample['id']}, instance)
