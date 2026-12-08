"""chemotion_api.variations (G18): designs, row edits, analysis and series tables against the reference cases
of docs/mcp/inventory.md section 4."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_sample_properties import SEGMENTS, SESSION, _reaction, _sample  # noqa: E402

from chemotion_api import variations  # noqa: E402
from chemotion_api.elements.reaction import UnsupportedVariationsFormat  # noqa: E402

ALD, NABH4, ALCOHOL = 106.12, 37.83, 108.14


def _screen_reaction(label='API-R1'):
    ref = _sample(1, mw=ALD, target_amount_value=1.0, target_amount_unit='g')
    nabh4 = _sample(2, mw=NABH4, target_amount_value=0.6, target_amount_unit='g')
    reaction = _reaction([ref, nabh4])
    product = _sample(3, mw=ALCOHOL, real_amount_value=0.85, real_amount_unit='g')
    reaction.properties['products'].append_no_split(product)
    reaction.reference_sample = ref
    reaction.json_data['short_label'] = label
    reaction._short_label = label
    return reaction


def _q(**amounts):
    return {str(k): {'value': v, 'unit': 'g'} for k, v in amounts.items()}


RUNS = [
    {'quantity': {'1': {'value': 1.0, 'unit': 'g'}, '2': {'value': 0.6, 'unit': 'g'}, '3': {'value': 0.850, 'unit': 'g'}},
     'temperature': 25},
    {'quantity': {'1': {'value': 1.0, 'unit': 'g'}, '2': {'value': 0.6, 'unit': 'g'}, '3': {'value': 0.930, 'unit': 'g'}},
     'temperature': 60},
    {'quantity': {'1': {'value': 0.5, 'unit': 'g'}, '2': {'value': 0.3, 'unit': 'g'}, '3': {'value': 0.480, 'unit': 'g'}},
     'temperature': 25},
]


def _screened():
    reaction = _screen_reaction()
    assert variations.add_runs(reaction, RUNS) == [1, 2, 3]
    return reaction


# --- analysis: reference case 3 (3 rows) -----------------------------------------------------------

def test_row_numbers_follow_the_eln_formulas():
    reaction = _screened()
    row = variations.row_numbers(reaction, reaction.variations[0])
    mats = {m['sample_id']: m for m in row['materials']}
    assert row['name'] == 'API-R1-V#1' and row['reference'] == 1
    assert row['reference_mmol'] == pytest.approx(9.4233, rel=1e-4)
    assert mats[2]['equivalent'] == pytest.approx(1.6831, rel=1e-4)
    assert mats[3]['mmol'] == pytest.approx(7.8602, rel=1e-4)
    assert mats[3]['yield_percent'] == pytest.approx(83.412, rel=1e-4)
    assert mats[3]['mass_g'] == pytest.approx(0.850, rel=1e-6)


def test_analyze_summary_matches_the_reference_values():
    result = variations.analyze(_screened())
    assert [round(r['yield_percent'], 3) for r in result['rows']] == [83.412, 91.263, 94.207]
    s = result['summary']
    assert result['product'] == 3
    assert s['best']['name'] == 'API-R1-V#3' and s['best']['yield_percent'] == pytest.approx(94.207, abs=1e-3)
    assert s['worst']['name'] == 'API-R1-V#1' and s['worst']['yield_percent'] == pytest.approx(83.412, abs=1e-3)
    assert s['mean'] == pytest.approx(89.627, abs=1e-3)
    assert s['median'] == pytest.approx(91.263, abs=1e-3)
    assert s['range'] == pytest.approx(10.795, abs=1e-3)
    assert s['std_sample'] == pytest.approx(5.580, abs=1e-3)
    assert s['std_population'] == pytest.approx(4.556, abs=1e-3)
    assert s['count'] == 3 and s['groups'] == []


def test_analyze_caps_the_yield_and_flags_the_row():
    reaction = _screen_reaction()
    variations.add_runs(reaction, [{'quantity': {'1': {'value': 1.0, 'unit': 'g'}, '3': {'value': 1.2, 'unit': 'g'}}}])
    row = variations.analyze(reaction)['rows'][0]
    assert row['yield_percent'] == 100 and row['capped'] is True


def test_analyze_uses_the_coefficient_ratio():
    """Case 1.3: 2 A -> B; the old client showed 37.5 % for this row."""
    ref = _sample(1, mw=ALD, target_amount_value=2.0, target_amount_unit='g', coefficient=2)
    reaction = _reaction([ref])
    reaction.properties['products'].append_no_split(_sample(2, mw=212.25, real_amount_value=1.5, real_amount_unit='g'))
    reaction.reference_sample = ref
    variations.add_runs(reaction, [{'quantity': {'1': {'value': 2.0, 'unit': 'g'}, '2': {'value': 1.5, 'unit': 'g'}}}])
    assert variations.analyze(reaction)['rows'][0]['yield_percent'] == pytest.approx(75.0, rel=1e-3)


def test_analyze_replicate_groups():
    reaction = _screened()
    variations.add_runs(reaction, [{'quantity': {'1': {'value': 1.0, 'unit': 'g'}, '3': {'value': 0.870, 'unit': 'g'}}}])
    for v, group in zip(reaction.variations, [1, 2, 3, 1]):
        v._json_data['metadata']['group'] = {'group': group, 'subgroup': 0}
    groups = variations.analyze(reaction)['summary']['groups']
    assert len(groups) == 1 and groups[0]['row_ids'] == [1, 4]
    assert groups[0]['mean_yield_percent'] == pytest.approx(84.394, abs=1e-3)      # (83.412 + 85.375) / 2


def test_analyze_without_rows_or_with_a_wrong_product():
    reaction = _screen_reaction()
    assert variations.analyze(reaction)['summary'] is None
    with pytest.raises(ValueError, match='not a product'):
        variations.analyze(reaction, 1)


# --- series table: cases 4.1 and 4.2 ----------------------------------------------------------------

def test_series_table_of_one_reaction_lists_varying_columns_first():
    table = variations.series_table([_screened()])
    assert table['kind'] == 'variations'
    rows = table['rows']
    assert [r['row'] for r in rows] == ['API-R1-V#1', 'API-R1-V#2', 'API-R1-V#3']
    assert rows[1]['temperature_c'] == 60
    label_ref = next(c for c in table['columns'] if c.endswith(' g') and 'S-1' in c)
    assert [round(r[label_ref], 3) for r in rows] == [1.0, 1.0, 0.5]
    yield_col = next(c for c in table['columns'] if c.endswith('yield_%'))
    assert [round(r[yield_col], 2) for r in rows] == [83.41, 91.26, 94.21]
    eq_col = next(c for c in table['columns'] if c.endswith(' eq') and 'S-2' in c)
    assert eq_col not in table['varying'] and {round(r[eq_col], 3) for r in rows} == {1.683}
    assert 'temperature_c' in table['varying'] and table['columns'][0] == 'row'
    assert table['columns'].index('temperature_c') < table['columns'].index(eq_col)


def _scope_reaction(sample_id, mw_ald, mw_alc, product_g):
    ref = _sample(sample_id, mw=mw_ald, target_amount_value=5.0e-3 * mw_ald, target_amount_unit='g')
    nabh4 = _sample(sample_id + 1, mw=NABH4, target_amount_value=7.5e-3 * NABH4, target_amount_unit='g')
    reaction = _reaction([ref, nabh4])
    reaction.properties['products'].append_no_split(
        _sample(sample_id + 2, mw=mw_alc, real_amount_value=product_g, real_amount_unit='g'))
    reaction.reference_sample = ref
    return reaction


def test_series_table_of_a_substrate_scope():
    reactions = [_scope_reaction(10, 106.12, 108.14, 0.480), _scope_reaction(20, 136.15, 138.17, 0.560),
                 _scope_reaction(30, 140.57, 142.58, 0.600)]
    table = variations.series_table(reactions)
    assert table['kind'] == 'reactions'
    assert [round(r['yield_%'], 2) for r in table['rows']] == [88.77, 81.06, 84.16]
    assert [round(r['reference mmol'], 3) for r in table['rows']] == [5.0, 5.0, 5.0]
    assert [r['reference g'] for r in table['rows']] == pytest.approx([0.5306, 0.6808, 0.7029], abs=1e-4)
    eq_columns = [c for c in table['columns'] if c.startswith('eq ')]
    assert len(eq_columns) == 3
    assert [round(r['product mmol'], 4) for r in table['rows']] == [4.4387, 4.0530, 4.2082]


def test_series_table_keeps_materials_that_share_a_short_label():
    """The ELN labels every reactant 'reactant': keyed by short label alone, the second one's columns
    overwrote the first one's."""
    def two_reactants(offset):
        ref = _sample(offset + 1, mw=ALD, target_amount_value=1.0, target_amount_unit='g')
        reactants = [_sample(offset + i, mw=NABH4, target_amount_value=0.6, target_amount_unit='g',
                             short_label='reactant') for i in (2, 4)]
        reaction = _reaction([ref], reactants=reactants)
        reaction.properties['products'].append_no_split(_sample(offset + 3, mw=ALCOHOL, real_amount_value=0.85,
                                                                real_amount_unit='g'))
        reaction.reference_sample = ref
        return reaction

    reaction = two_reactants(0)
    variations.add_runs(reaction, [{'temperature': 25}, {'temperature': 60}])
    columns = variations.series_table([reaction])['columns']
    assert {'reactant #2 eq', 'reactant #4 eq', 'reactant #2 g', 'reactant #4 g'} <= set(columns)
    eq_columns = [c for c in variations.series_table([two_reactants(0), two_reactants(10)])['columns']
                  if c.startswith('eq ')]
    assert {'eq reactant #2', 'eq reactant #4', 'eq reactant #12', 'eq reactant #14'} <= set(eq_columns)


def test_add_runs_removes_its_rows_when_a_run_fails():
    reaction = _screened()
    with pytest.raises(ValueError):
        variations.add_runs(reaction, [{'temperature': 30}, {'quantity': {'99': {'value': 1.0, 'unit': 'g'}}}])
    assert [v.id for v in reaction.variations] == [1, 2, 3]


def test_edit_rows_refuses_an_unknown_action_before_changing_anything():
    reaction = _screened()
    with pytest.raises(ValueError, match='Nothing was changed'):
        variations.edit_rows(reaction, [{'row_id': 1, 'action': 'delete'}, {'row_id': 2, 'action': 'move'}])
    assert [v.id for v in reaction.variations] == [1, 2, 3]


def test_series_table_refuses_no_reaction_and_an_empty_screen():
    with pytest.raises(ValueError, match='at least one'):
        variations.series_table([])
    with pytest.raises(ValueError, match='no variation rows'):
        variations.series_table([_screen_reaction()])


# --- gas rows: case 4.3 ----------------------------------------------------------------------------

def _gas_screen(ppms):
    feed = _sample(1, mw=28.0, target_amount_value=1.0, target_amount_unit='mol', gas_type='feedstock')
    cat = _sample(2, mw=500.0, target_amount_value=1.0e-6, target_amount_unit='mol', gas_type='catalyst')
    reaction = _reaction([feed, cat])
    reaction.properties['gaseous'] = True
    reaction.properties['vessel_size'] = {'amount': 25, 'unit': 'ml'}
    gas = _sample(3, mw=28.0, gas_type='gas', real_amount_unit='mol')
    reaction.properties['products'].append_no_split(gas)
    gas.properties['gas_phase_data'] = {'time': {'unit': 'h', 'value': 2}, 'temperature': {'unit': '°C', 'value': 25},
                                        'part_per_million': 5000}
    reaction.reference_sample = feed
    reaction._short_label = 'API-G'
    for ppm in ppms:
        variations.add_runs(reaction, [{'temperature': 25, 'duration': 7200}])
        product = reaction.variations[-1].products[0]
        product.values['concentration']['value'] = ppm
        product.values['temperature']['value'] = 25
        product.values['duration']['value'] = 7200
    return reaction


@pytest.mark.parametrize('index, ppm, yield_, ton, tof', [(0, 5000, 0.4930, 5.107, 2.553), (1, 10000, 0.9861, 10.213, 5.107)])
def test_gas_rows(index, ppm, yield_, ton, tof):
    reaction = _gas_screen([5000, 10000])
    row = variations.row_numbers(reaction, reaction.variations[index])
    gas = next(m for m in row['materials'] if m['role'] == 'products')
    assert gas['ppm'] == ppm
    assert gas['yield_percent'] == pytest.approx(yield_, rel=2e-3)
    assert gas['turnover_number'] == pytest.approx(ton, rel=2e-3)
    assert gas['turnover_frequency'] == pytest.approx(tof, rel=2e-3)


# --- design ----------------------------------------------------------------------------------------

def test_full_factorial_design():
    reaction = _screen_reaction()
    runs = variations.design_runs(reaction, [{'factor': 'temperature', 'values': [25, 60]},
                                             {'factor': 'equivalent', 'sample_id': 2, 'values': [1.0, 1.5, 2.0]}])
    assert len(runs) == 6
    assert [r['temperature'] for r in runs] == [25, 25, 25, 60, 60, 60]
    assert [r['equivalent']['2'] for r in runs] == [1.0, 1.5, 2.0] * 2
    assert runs[0]['run'] == 1 and runs[4]['label'] == 'temperature=60, equivalent[2]=1.5'


def test_one_factor_at_a_time_design():
    reaction = _screen_reaction()
    runs = variations.design_runs(reaction, [{'factor': 'temperature', 'values': [25, 60, 80]},
                                             {'factor': 'duration', 'values': [3600, 7200]},
                                             {'factor': 'notes', 'values': ['a']}], design='one_factor_at_a_time')
    assert [(r['temperature'], r['duration'], r['notes']) for r in runs] == [
        (25, 3600, 'a'), (60, 3600, 'a'), (80, 3600, 'a'), (25, 7200, 'a')]


@pytest.mark.parametrize('factors, match', [
    ([], '1 to 6'),
    ([{'factor': 'pressure', 'values': [1]}], 'Unknown factor'),
    ([{'factor': 'temperature', 'values': []}], 'no values'),
    ([{'factor': 'temperature', 'values': [1]}, {'factor': 'temperature', 'values': [2]}], 'twice'),
    ([{'factor': 'equivalent', 'sample_id': 1, 'values': [1]}], 'not the reference'),      # the reference
    ([{'factor': 'equivalent', 'sample_id': 3, 'values': [1]}], 'starting material or reactant'),   # a product
    ([{'factor': 'equivalent', 'sample_id': 99, 'values': [1]}], 'not a material'),
    ([{'factor': 'quantity', 'sample_id': 1, 'values': [1]}], 'needs unit'),
])
def test_design_refuses(factors, match):
    with pytest.raises(ValueError, match=match):
        variations.design_runs(_screen_reaction(), factors)


def test_design_respects_max_runs():
    factors = [{'factor': 'temperature', 'values': list(range(10))}, {'factor': 'duration', 'values': list(range(10))}]
    assert len(variations.design_runs(_screen_reaction(), factors, max_runs=100)) == 100
    with pytest.raises(ValueError, match='more than max_runs=99'):
        variations.design_runs(_screen_reaction(), factors, max_runs=99)
    with pytest.raises(ValueError, match='design must be'):
        variations.design_runs(_screen_reaction(), factors, design='latin_square')


# --- add_runs / edit_rows --------------------------------------------------------------------------

def test_add_runs_sets_equivalents_from_the_rows_reference_and_appends_after_existing_rows():
    reaction = _screened()
    ids = variations.add_runs(reaction, [{'quantity': {'1': {'value': 2.0, 'unit': 'g'}}, 'equivalent': {'2': 1.5},
                                          'notes': 'x', 'duration': 3600, 'temperature': 70}])
    assert ids == [4] and [v.id for v in reaction.variations] == [1, 2, 3, 4]
    row = variations.row_numbers(reaction, reaction.variations[3])
    mats = {m['sample_id']: m for m in row['materials']}
    assert mats[2]['equivalent'] == pytest.approx(1.5)
    assert mats[2]['mmol'] == pytest.approx(1.5 * 2.0 / ALD * 1000, rel=1e-4)       # relative to the new reference amount
    assert (row['temperature'], row['duration'], row['notes']) == (70, 3600, 'x')


def test_add_runs_refuses_foreign_samples_and_a_reference_equivalent():
    reaction = _screen_reaction()
    with pytest.raises(ValueError, match='not a material'):
        variations.add_runs(reaction, [{'equivalent': {'99': 1.0}}])
    with pytest.raises(ValueError, match='reference'):
        variations.add_runs(reaction, [{'equivalent': {'1': 1.0}}])


def test_edit_rows_set_and_delete():
    reaction = _screened()
    done = variations.edit_rows(reaction, [
        {'row_id': 1, 'action': 'set', 'temperature': 99, 'quantity': {'3': {'value': 90, 'unit': 'yield'}}},
        {'row_id': 2, 'action': 'delete'}])
    assert done == {'updated': [1], 'deleted': [2]}
    assert [v.id for v in reaction.variations] == [1, 3]
    row = variations.row_numbers(reaction, reaction.variations[0])
    assert row['temperature'] == 99
    assert next(m for m in row['materials'] if m['sample_id'] == 3)['yield_percent'] == pytest.approx(90.0)
    with pytest.raises(ValueError, match=r'\[7\]. Nothing was changed'):
        variations.edit_rows(reaction, [{'row_id': 1, 'action': 'delete'}, {'row_id': 7, 'action': 'set'}])
    assert [v.id for v in reaction.variations] == [1, 3]


# --- format check (decision 9) ---------------------------------------------------------------------

def test_the_diff_list_format_of_newer_elns_gives_a_clear_error():
    from chemotion_api.elements.reaction import Reaction
    uuid_row = {'id': '3f1c8f6e-0000-4000-8000-000000000000', 'idx': 1, 'group': [1, 0], 'analyses': [], 'notes': '',
                'data': {}}
    reaction = Reaction(SEGMENTS, SESSION, json_data={'id': 1, 'type': 'reaction', 'name': '', 'starting_materials': [],
                                                       'reactants': [], 'products': [], 'solvents': [],
                                                       'purification_solvents': [], 'variations': [uuid_row]})
    with pytest.raises(UnsupportedVariationsFormat, match='diff-list format.*4.0.x'):
        reaction.variations


# --- review fixes of PR 82 -------------------------------------------------------------------------

def test_a_failed_variations_parse_leaves_no_empty_variations_behind():
    # A caught UnsupportedVariationsFormat must not leave an empty Variations object that the next
    # save would send as variations=[] (wiping the newer-format rows on the server).
    from chemotion_api.elements.reaction import Reaction
    uuid_row = {'id': '3f1c8f6e-0000-4000-8000-000000000000', 'idx': 1, 'group': [1, 0], 'analyses': [],
                'notes': '', 'data': {}}
    reaction = Reaction(SEGMENTS, SESSION, json_data={'id': 1, 'type': 'reaction', 'name': '', 'starting_materials': [],
                                                       'reactants': [], 'products': [], 'solvents': [],
                                                       'purification_solvents': [], 'variations': [uuid_row]})
    with pytest.raises(UnsupportedVariationsFormat):
        reaction.variations
    assert reaction._variations is None


def test_get_reaction_data_counts_newer_format_rows_without_parsing_them():
    from chemotion_api.elements.reaction import Reaction
    from chemotion_api.mcp.data.reactions import reaction_data
    uuid_row = {'id': '3f1c8f6e-0000-4000-8000-000000000000', 'idx': 1, 'group': [1, 0], 'analyses': [],
                'notes': '', 'data': {}}
    reaction = Reaction(SEGMENTS, SESSION, json_data={'id': 1, 'type': 'reaction', 'name': '', 'starting_materials': [],
                                                       'reactants': [], 'products': [], 'solvents': [],
                                                       'purification_solvents': [], 'variations': [uuid_row]})
    assert reaction_data(reaction)['variations'] == 1


def test_edit_rows_refuses_a_row_edited_twice():
    reaction = _screened()
    with pytest.raises(ValueError, match=r'\[3\] are edited more than once'):
        variations.edit_rows(reaction, [{'row_id': 3, 'action': 'delete'},
                                        {'row_id': 3, 'action': 'set', 'temperature': 80}])
    assert [v.id for v in reaction.variations] == [1, 2, 3]
