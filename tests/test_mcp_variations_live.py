"""Live tests of the variation tools (M3.5) against the test ELN (4.0.x variations format)."""
import json

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp.catalog import InvalidArguments

ALD_MW, ALC_MW = 106.12, 108.14


def _reaction(ic):
    col = ic['main_collection']
    reaction = col.new_reaction()
    reaction.properties['name'] = 'screen'
    samples = []
    for smiles in ('O=Cc1ccccc1', 'CCO', 'OCc1ccccc1'):
        s = col.new_sample_smiles(smiles)
        s.save()
        samples.append(s)
    reaction.starting_materials.append(samples[0])
    reaction.reactants.append(samples[1])
    reaction.products.append(samples[2])
    sm, rg, pr = reaction.starting_materials[0], reaction.reactants[0], reaction.products[0]
    sm.set_amount(1.0, 'g')
    rg.set_amount(0.6, 'g')
    pr.set_amount(0.85, 'g')
    reaction.reference_sample = sm
    reaction.save()
    reaction = ic['instance'].get_reaction(reaction.id)
    return reaction, reaction.starting_materials[0].id, reaction.reactants[0].id, reaction.products[0].id


def test_design_experiments(instance_with_collection):
    ic = instance_with_collection
    reaction, ref, reagent, product = _reaction(ic)
    r = run_tool('design_experiments', {'reaction_id': reaction.id, 'factors': [
        {'factor': 'temperature', 'values': [25, 60]},
        {'factor': 'equivalent', 'sample_id': reagent, 'values': [1.0, 1.5, 2.0]}]}, ic['instance'])
    json.dumps(r)
    assert r['count'] == 6 and len(r['runs']) == 6 and r['design'] == 'full_factorial'
    assert r['runs'][4]['temperature'] == 60 and r['runs'][4]['equivalent'] == {str(reagent): 1.5}
    ofat = run_tool('design_experiments', {'reaction_id': reaction.id, 'design': 'one_factor_at_a_time', 'factors': [
        {'factor': 'temperature', 'values': [25, 60]}, {'factor': 'duration', 'values': [60, 120, 180]}]},
        ic['instance'])
    assert ofat['count'] == 4
    with pytest.raises(ValueError, match='not the reference'):
        run_tool('design_experiments', {'reaction_id': reaction.id, 'factors': [
            {'factor': 'equivalent', 'sample_id': ref, 'values': [1]}]}, ic['instance'])
    with pytest.raises(ValueError, match='more than max_runs=5'):
        run_tool('design_experiments', {'reaction_id': reaction.id, 'max_runs': 5, 'factors': [
            {'factor': 'temperature', 'values': [25, 60]}, {'factor': 'duration', 'values': [1, 2, 3]}]},
            ic['instance'])
    assert len(ic['instance'].get_reaction(reaction.id).variations) == 0         # designing writes nothing


def test_create_and_analyze_screen(instance_with_collection):
    ic = instance_with_collection
    instance = ic['instance']
    reaction, ref, reagent, product = _reaction(ic)
    runs = [
        {'temperature': 25, 'duration': 3600, 'notes': 'first', 'quantity': {
            str(ref): {'value': 1.0, 'unit': 'g'}, str(reagent): {'value': 0.6, 'unit': 'g'},
            str(product): {'value': 0.850, 'unit': 'g'}}},
        {'temperature': 60, 'quantity': {str(ref): {'value': 1.0, 'unit': 'g'}, str(reagent): {'value': 0.6, 'unit': 'g'},
                                         str(product): {'value': 0.930, 'unit': 'g'}}},
        {'temperature': 25, 'quantity': {str(ref): {'value': 0.5, 'unit': 'g'}, str(product): {'value': 0.480, 'unit': 'g'}},
         'equivalent': {str(reagent): 1.5}}]
    made = run_tool('create_variation_screen', {'reaction_id': reaction.id, 'runs': runs}, instance)
    assert made['row_ids'] == [1, 2, 3] and made['rows_total'] == 3
    again = instance.get_reaction(reaction.id)
    assert [v.id for v in again.variations] == [1, 2, 3]
    assert again.variations[0].properties['temperature']['value'] == 25 and again.variations[0].notes == 'first'
    # more rows are appended after the existing ones
    more = run_tool('create_variation_screen', {'reaction_id': reaction.id, 'runs': [{'temperature': 99}]}, instance)
    assert more['row_ids'] == [4] and more['rows_total'] == 4

    result = run_tool('analyze_screen', {'reaction_id': reaction.id}, instance)
    json.dumps(result)
    rows = {r['row_id']: r for r in result['rows']}
    assert result['product'] == product and rows[1]['name'] == f'{reaction.short_label}-V#1'
    assert rows[1]['yield_percent'] == pytest.approx(0.850 / ALC_MW / (1.0 / ALD_MW) * 100, rel=1e-3)
    assert rows[2]['yield_percent'] == pytest.approx(91.263, abs=0.02)
    assert rows[3]['yield_percent'] == pytest.approx(94.207, abs=0.02)
    row3 = {m['sample_id']: m for m in rows[3]['materials']}
    assert row3[reagent]['equivalent'] == pytest.approx(1.5, rel=1e-3)
    assert row3[reagent]['mmol'] == pytest.approx(1.5 * 0.5 / ALD_MW * 1000, rel=1e-3)
    s = result['summary']
    assert s['best']['row_id'] == 3 and s['count'] == 4          # row 4 starts with the reaction's amounts

    table = run_tool('reaction_series_table', {'reaction_ids': [reaction.id]}, instance)
    json.dumps(table)
    assert table['kind'] == 'variations' and len(table['rows']) == 4 and 'temperature_c' in table['varying']


def test_edit_variation_rows(instance_with_collection):
    ic = instance_with_collection
    instance = ic['instance']
    reaction, ref, reagent, product = _reaction(ic)
    run_tool('create_variation_screen', {'reaction_id': reaction.id, 'runs': [{'temperature': 25}, {'temperature': 30},
                                                                              {'temperature': 35}]}, instance)
    done = run_tool('edit_variation_rows', {'reaction_id': reaction.id, 'edits': [
        {'row_id': 2, 'action': 'set', 'temperature': 80, 'notes': 'hot',
         'quantity': {str(product): {'value': 90, 'unit': 'yield'}}}]}, instance)
    assert done['updated'] == [2] and done['deleted'] == [] and done['rows_total'] == 3
    again = instance.get_reaction(reaction.id)
    assert again.variations[1].properties['temperature']['value'] == 80 and again.variations[1].notes == 'hot'
    row = run_tool('analyze_screen', {'reaction_id': reaction.id}, instance)['rows'][1]
    assert row['yield_percent'] == pytest.approx(90.0, rel=1e-3)
    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('edit_variation_rows', {'reaction_id': reaction.id, 'edits': [{'row_id': 1, 'action': 'delete'}]},
                 instance)
    done = run_tool('edit_variation_rows', {'reaction_id': reaction.id, 'confirm': True,
                                            'edits': [{'row_id': 1, 'action': 'delete'}]}, instance)
    assert done['deleted'] == [1] and done['rows_total'] == 2
    assert [v.id for v in instance.get_reaction(reaction.id).variations] == [2, 3]
    with pytest.raises(ValueError, match='Nothing was changed'):
        run_tool('edit_variation_rows', {'reaction_id': reaction.id, 'edits': [{'row_id': 99, 'action': 'set'}]}, instance)


def test_reaction_series_table_of_several_reactions(instance_with_collection):
    ic = instance_with_collection
    instance = ic['instance']
    first = _reaction(ic)[0]
    second = _reaction(ic)[0]
    table = run_tool('reaction_series_table', {'reaction_ids': [first.id, second.id]}, instance)
    assert table['kind'] == 'reactions' and [r['row'] for r in table['rows']] == [first.short_label, second.short_label]
    assert table['rows'][0]['yield_%'] == pytest.approx(83.41, abs=0.1)
    assert table['rows'][0]['reference mmol'] == pytest.approx(9.4233, rel=1e-3)
