"""Live tests of the reaction tools (M3.2) against the test ELN."""
import json

import pytest
from tests.mcp_helpers import run_tool

ALDEHYDE, ALCOHOL = 'O=Cc1ccccc1', 'OCc1ccccc1'


def _make_reaction(ic, product_g=0.850):
    col = ic['main_collection']
    instance = ic['instance']
    reaction = col.new_reaction()
    reaction.properties['name'] = 'reduction'
    ref = col.new_sample_smiles(ALDEHYDE)
    ref.save()
    reagent = col.new_sample_smiles('CCO')
    reagent.save()
    prod = col.new_sample_smiles(ALCOHOL)
    prod.save()
    reaction.starting_materials.append(ref)
    reaction.reactants.append(reagent)
    reaction.products.append(prod)
    solvent = col.new_solvent('CDCl3')
    solvent.save()
    reaction.solvents.append(solvent)
    sm, rg, pr, sv = (reaction.starting_materials[0], reaction.reactants[0], reaction.products[0],
                      reaction.solvents[0])
    sm.set_amount(1.0, 'g')
    rg.set_amount(0.6, 'g')
    pr.set_amount(product_g, 'g')
    reaction.reference_sample = sm
    reaction.save()
    return instance.get_reaction(reaction.id)


def test_get_reaction_plain_data(instance_with_collection):
    ic = instance_with_collection
    reaction = _make_reaction(ic)
    r = run_tool('get_reaction', {'id': reaction.id}, ic['instance'])
    json.dumps(r)                                              # plain data
    assert r['id'] == reaction.id and r['name'] == 'reduction' and r['short_label'] == reaction.short_label
    sm = r['starting_materials'][0]
    assert sm['reference'] is True and sm['equivalent'] == 1
    assert sm['gram'] == pytest.approx(1.0) and sm['molecule']['sum_formular'] == 'C7H6O'
    assert r['reference_sample_id'] == sm['id']
    assert len(r['reactants']) == 1 and len(r['products']) == 1 and len(r['solvents']) == 1
    assert r['products'][0]['role'] == 'products'
    assert r['products'][0]['real_amount']['value'] == pytest.approx(0.85)


def test_calculate_stoichiometry(instance_with_collection):
    ic = instance_with_collection
    reaction = _make_reaction(ic)
    r = run_tool('calculate_stoichiometry', {'reaction_id': reaction.id}, ic['instance'])
    json.dumps(r)
    rows = {m['role']: m for m in r['materials']}
    mw_ald, mw_alc = 106.12, 108.14
    assert rows['starting_materials']['mol'] == pytest.approx(1.0 / mw_ald, rel=2e-3)
    assert rows['products']['yield_percent'] == pytest.approx(83.41, abs=0.1)
    assert rows['products']['max_amount_g'] == pytest.approx(1.0 / mw_ald * mw_alc, rel=2e-3)
    # an override is local: product above the theoretical maximum is capped, nothing is saved
    ids = {m['role']: m['id'] for m in r['materials']}
    r2 = run_tool('calculate_stoichiometry', {'reaction_id': reaction.id, 'overrides': [
        {'sample_id': ids['products'], 'amount': {'value': 1.2, 'unit': 'g'}}]}, ic['instance'])
    assert {m['role']: m for m in r2['materials']}['products']['yield_percent'] == 100
    again = ic['instance'].get_reaction(reaction.id)
    assert again.products[0].properties['real_amount']['value'] == pytest.approx(0.85)


def test_remove_materials(instance_with_collection):
    ic = instance_with_collection
    reaction = _make_reaction(ic)
    reagent_id = reaction.reactants[0].id
    solvent_id = reaction.solvents[0].id
    r = run_tool('remove_materials', {'reaction_id': reaction.id, 'sample_ids': [reagent_id, solvent_id],
                                      'confirm': True}, ic['instance'])
    assert {x['id'] for x in r['removed']} == {reagent_id, solvent_id}
    again = ic['instance'].get_reaction(reaction.id)
    assert again.reactants == [] and again.solvents == []
    assert len(again.starting_materials) == 1 and len(again.products) == 1
    with pytest.raises(ValueError, match='Nothing was removed'):
        run_tool('remove_materials', {'reaction_id': reaction.id, 'sample_ids': [again.products[0].id, 99999999],
                                      'confirm': True}, ic['instance'])
    assert len(ic['instance'].get_reaction(reaction.id).products) == 1


@pytest.mark.parametrize('by', ['factor', 'target'])
def test_scale_reaction(instance_with_collection, by):
    ic = instance_with_collection
    instance = ic['instance']
    reaction = _make_reaction(ic)
    reaction.solvents[0].set_amount(0.005, 'l')
    reaction.save()
    reaction = instance.get_reaction(reaction.id)
    args = {'reaction_id': reaction.id, 'collection_id': ic['main_collection'].id}
    if by == 'factor':
        args['factor'] = 2.5
    else:
        args['target'] = {'material_id': reaction.starting_materials[0].id, 'value': 2.5, 'unit': 'g'}
    r = run_tool('scale_reaction', args, instance)
    assert r['source_id'] == reaction.id and r['factor'] == pytest.approx(2.5)
    new = instance.get_reaction(r['id'])
    assert new.id != reaction.id and new.properties['name'] == 'reduction'
    assert new.starting_materials[0].properties['target_amount']['value'] == pytest.approx(2.5)
    assert new.reactants[0].properties['target_amount']['value'] == pytest.approx(1.5)
    assert new.reactants[0].properties['equivalent'] == pytest.approx(reaction.reactants[0].properties['equivalent'])
    assert new.starting_materials[0].properties['reference'] is True
    assert new.starting_materials[0].id != reaction.starting_materials[0].id          # a split
    assert new.products[0].properties['real_amount']['value'] in (None, 0, 0.0)
    assert new.solvents[0].properties['target_amount']['value'] == pytest.approx(0.0125)
    # the source is unchanged
    old = instance.get_reaction(reaction.id)
    assert old.starting_materials[0].properties['target_amount']['value'] == pytest.approx(1.0)


def test_scale_reaction_with_expected_products(instance_with_collection):
    ic = instance_with_collection
    reaction = _make_reaction(ic)
    r = run_tool('scale_reaction', {'reaction_id': reaction.id, 'collection_id': ic['main_collection'].id,
                                    'factor': 2.0, 'include_products': True}, ic['instance'])
    new = ic['instance'].get_reaction(r['id'])
    assert new.products[0].properties['real_amount']['value'] == pytest.approx(1.7)
