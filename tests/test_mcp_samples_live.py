"""Live tests of the sample tools (M3.1) against the test ELN."""
import pytest
from tests.mcp_helpers import run_tool


def _sample(ic, smiles='CCO', **props):
    s = ic['main_collection'].new_sample_smiles(smiles)
    for k, v in props.items():
        s.properties[k] = v
    s.save()
    return s


def test_get_sample(instance_with_collection):
    ic = instance_with_collection
    s = _sample(ic, name='ethanol', purity=0.96)
    s.set_amount(5.0, 'g')
    s.save()
    r = run_tool('get_sample', {'id': s.id}, ic['instance'])
    assert r['id'] == s.id and r['name'] == 'ethanol' and r['purity'] == 0.96
    assert r['molecule']['inchikey'] == 'LFQSCWFLJHTTHZ-UHFFFAOYSA-N'
    assert r['molecule']['sum_formular'] == 'C2H6O'
    assert r['amounts']['target_amount'] == {'unit': 'g', 'value': 5.0}
    assert r['amounts']['gram'] == pytest.approx(5.0)
    assert r['amounts']['mol'] == pytest.approx(5.0 * 0.96 / r['molecule']['molecular_weight'])
    assert r['structure_svg'].lstrip().startswith(('<?xml', '<svg'))
    assert r['reactions'] == [] and r['components'] == []
    assert r['collections']                                  # in the fixture's collection


def test_get_sample_parts_and_reaction(instance_with_collection):
    ic = instance_with_collection
    reaction = ic['main_collection'].new_reaction()
    sm = _sample(ic)
    reaction.starting_materials.append(sm)
    reaction.save()
    child = reaction.starting_materials[0]
    r = run_tool('get_sample', {'id': child.id, 'parts': ['reactions']}, ic['instance'])
    assert 'molecule' not in r and 'structure_svg' not in r
    assert r['reactions'] == [{'id': reaction.id, 'short_label': reaction.short_label, 'name': reaction.name,
                               'role': 'starting_materials'}]


def test_update_sample(instance_with_collection):
    ic = instance_with_collection
    s = _sample(ic)
    r = run_tool('update_sample', {
        'id': s.id,
        'fields': {'name': 'renamed', 'description': 'd', 'location': 'shelf 3', 'purity': 0.9, 'density': 0.789,
                   'boiling_point_lowerbound': 77, 'boiling_point_upperbound': 79, 'is_top_secret': True,
                   'stereo': {'abs': 'any', 'rel': 'any'}, 'solvent': [{'name': 'CDCl3'}, {'smiles': 'CO'}]},
        'amount': {'value': 2.0, 'unit': 'g'}}, ic['instance'])
    assert r['id'] == s.id and 'amount' in r['changed'] and 'purity' in r['changed']
    again = ic['instance'].get_sample(s.id)
    p = again.properties
    assert (p['name'], p['description'], p['location'], p['purity'], p['density']) == ('renamed', 'd', 'shelf 3', 0.9, 0.789)
    assert p['boiling_point_lowerbound'] == 77 and p['is_top_secret'] is True
    assert p['target_amount']['value'] == 2.0 and p['target_amount']['unit'] == 'g'
    assert [x['smiles'] for x in p['solvent']][0] == '[2H]C(Cl)(Cl)Cl'
    assert len(p['solvent']) == 2


def test_update_sample_refused_value_saves_nothing(instance_with_collection):
    ic = instance_with_collection
    s = _sample(ic, name='keep')
    with pytest.raises(ValueError):
        run_tool('update_sample', {'id': s.id, 'fields': {'name': 'lost'}, 'amount': {'value': 1, 'unit': 'l'}},
                 ic['instance'])
    assert ic['instance'].get_sample(s.id).properties['name'] == 'keep'


def test_change_sample_structure(instance_with_collection):
    ic = instance_with_collection
    s = _sample(ic, name='was ethanol')
    old = s.molecule['inchikey']
    r = run_tool('change_sample_structure', {'id': s.id, 'smiles': 'CCCO'}, ic['instance'])
    assert r['old_inchikey'] == old and r['inchikey'] != old and r['sum_formular'] == 'C3H8O'
    again = ic['instance'].get_sample(s.id)
    assert again.molecule['inchikey'] == r['inchikey'] and again.properties['name'] == 'was ethanol'
    # the structure image is the new one, and molfile works as well
    molfile = ic['instance'].molecule().create_molecule_by_smiles('CC').get('molfile')
    r2 = run_tool('change_sample_structure', {'id': s.id, 'molfile': molfile}, ic['instance'])
    assert r2['sum_formular'] == 'C2H6' and r2['old_inchikey'] == r['inchikey']
    assert run_tool('get_sample', {'id': s.id, 'parts': ['structure']}, ic['instance'])['structure_svg']
