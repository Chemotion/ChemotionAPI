"""Offline tests of the reaction tools (M3.2)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mcp_m3_helpers import check, rejects  # noqa: E402
from test_sample_properties import _reaction, _sample  # noqa: E402

from chemotion_api.mcp import catalog  # noqa: E402
from chemotion_api.mcp.data import reactions as data  # noqa: E402


def test_registered():
    reg = catalog.registry()
    assert [reg[n].effect for n in ("get_reaction", "remove_materials", "calculate_stoichiometry", "scale_reaction")] \
        == ["read", "destructive", "read", "write"]
    assert all(reg[n].work_package == "M3.2" for n in ("get_reaction", "remove_materials", "calculate_stoichiometry",
                                                       "scale_reaction"))


def test_get_reaction():
    assert "reactions.reaction_data(reaction)" in check("get_reaction", {"id": 4})
    rejects("get_reaction", {"id": 0})
    rejects("get_reaction", {})


def test_remove_materials_needs_confirm():
    args = {"reaction_id": 3, "sample_ids": [5, 6]}
    rejects("remove_materials", args)
    rejects("remove_materials", args | {"confirm": False})
    source = check("remove_materials", args | {"confirm": True})
    assert source.splitlines()[1].startswith("# Effect: removes the materials with sample ids 5, 6 from reaction 3")
    rejects("remove_materials", {"reaction_id": 3, "sample_ids": [], "confirm": True})
    rejects("remove_materials", {"reaction_id": 3, "sample_ids": [1, 1], "confirm": True})
    rejects("remove_materials", {"reaction_id": 3, "sample_ids": list(range(1, 52)), "confirm": True})


def test_calculate_stoichiometry():
    check("calculate_stoichiometry", {"reaction_id": 2})
    source = check("calculate_stoichiometry", {"reaction_id": 2, "overrides": [
        {"sample_id": 9, "amount": {"value": 1.5, "unit": "Equivalent"}}]})
    assert "1.5" in source
    rejects("calculate_stoichiometry", {"reaction_id": 2, "overrides": [{"sample_id": 9, "amount": {"value": 1}}]})
    rejects("calculate_stoichiometry", {"reaction_id": 2, "overrides": [{"sample_id": 9, "amount": {"value": 1, "unit": "mg"}}]})


def test_scale_reaction_factor_and_target():
    s = check("scale_reaction", {"reaction_id": 1, "collection_id": 2, "factor": 2.5})
    assert "factor = 2.5" in s and "include_products=False" in s
    t = check("scale_reaction", {"reaction_id": 1, "collection_id": 2, "include_products": True,
                                 "target": {"material_id": 3, "value": 0.5, "unit": "g"}})
    assert "source.scale_factor({'material_id': 3" in t and "include_products=True" in t


@pytest.mark.parametrize("args", [
    {"reaction_id": 1, "collection_id": 2},
    {"reaction_id": 1, "collection_id": 2, "factor": 0},
    {"reaction_id": 1, "collection_id": 2, "factor": 1001},
    {"reaction_id": 1, "collection_id": 2, "factor": 2, "target": {"material_id": 3, "value": 1, "unit": "g"}},
    {"reaction_id": 1, "collection_id": 2, "target": {"material_id": 3, "value": 1, "unit": "Equivalent"}},
    {"reaction_id": 1, "factor": 2},
])
def test_scale_reaction_rejects(args):
    rejects("scale_reaction", args)


# --- data helpers on offline reactions ----------------------------------------------------------

def _reduction():
    ref = _sample(1, mw=106.12, target_amount_value=1.0, target_amount_unit='g')
    nabh4 = _sample(2, mw=37.83, target_amount_value=0.6, target_amount_unit='g')
    reaction = _reaction([ref, nabh4])
    product = _sample(3, mw=108.14, real_amount_value=0.85, real_amount_unit='g')
    reaction.properties['products'].append_no_split(product)
    reaction.reference_sample = ref
    reaction.update_equivalent()
    return reaction


def test_stoichiometry_reference_case():
    reaction = _reduction()
    result = data.stoichiometry(reaction)
    rows = {r['id']: r for r in result['materials']}
    assert result['reference'] == 1
    assert rows[2]['equivalent'] == pytest.approx(1.6831, rel=1e-4)
    assert rows[3]['yield_percent'] == pytest.approx(83.412, rel=1e-4)
    assert rows[3]['max_amount_g'] == pytest.approx(1.01904, rel=1e-4)
    assert rows[1]['mol'] == pytest.approx(9.4233e-3, rel=1e-4)


def test_stoichiometry_override_is_local_and_moves_the_others():
    reaction = _reduction()
    result = data.stoichiometry(reaction, [{'sample_id': 3, 'amount': {'value': 1.2, 'unit': 'g'}},
                                           {'sample_id': 2, 'amount': {'value': 1.5, 'unit': 'Equivalent'}}])
    rows = {r['id']: r for r in result['materials']}
    assert rows[3]['yield_percent'] == 100                      # capped
    assert rows[2]['gram'] == pytest.approx(0.5347, rel=1e-3)
    with pytest.raises(ValueError, match='not a material'):
        data.stoichiometry(reaction, [{'sample_id': 99, 'amount': {'value': 1, 'unit': 'g'}}])


def test_remove_materials_removes_nothing_when_an_id_is_unknown():
    reaction = _reduction()
    with pytest.raises(ValueError, match=r'\[99\]'):
        data.remove_materials(reaction, [2, 99])
    assert len(reaction.starting_materials) == 2
    removed = data.remove_materials(reaction, [2, 3])
    assert [(r['id'], r['role']) for r in removed] == [(2, 'starting_materials'), (3, 'products')]
    assert [s.id for s in reaction.starting_materials] == [1] and len(reaction.products) == 0


# --- Reaction.scale_factor (reference cases 2.2 and 2.3) ----------------------------------------

def test_scale_factor_in_the_stored_unit_and_in_mol():
    reaction = _reduction()
    assert reaction.scale_factor({'material_id': 1, 'value': 0.5, 'unit': 'g'}) == pytest.approx(0.5)
    assert reaction.scale_factor({'material_id': 1, 'value': 5.0e-3, 'unit': 'mol'}) == pytest.approx(0.53060, rel=1e-4)
    assert reaction.scale_factor({'material_id': 2, 'value': 0.3, 'unit': 'g'}) == pytest.approx(0.5)


def test_scale_factor_keeps_the_stored_litre_unit():
    ald = _sample(1, mw=106.12, density=1.044, target_amount_value=0.001, target_amount_unit='l')
    reaction = _reaction([ald])
    assert reaction.scale_factor({'material_id': 1, 'value': 0.003, 'unit': 'l'}) == pytest.approx(3.0)
    assert reaction.scale_factor({'material_id': 1, 'value': 3.132, 'unit': 'g'}) == pytest.approx(3.0, rel=1e-4)


@pytest.mark.parametrize('target, message', [
    ({'material_id': 9, 'value': 1, 'unit': 'g'}, 'not a starting material'),
    ({'material_id': 3, 'value': 1, 'unit': 'g'}, 'not a starting material'),      # a product
    ({'material_id': 1, 'value': 0, 'unit': 'g'}, 'greater than 0'),
    ({'material_id': 1, 'value': 1, 'unit': 'Equivalent'}, 'g, mol or l'),
    ({'material_id': 1, 'value': 1, 'unit': 'l'}, 'cannot be converted'),          # no density or molarity
])
def test_scale_factor_refuses(target, message):
    with pytest.raises(ValueError, match=message):
        _reduction().scale_factor(target)


def test_scaled_copy_validates_before_writing():
    reaction = _reduction()
    for kwargs in ({}, {'factor': 2, 'target': {'material_id': 1, 'value': 1, 'unit': 'g'}}):
        with pytest.raises(ValueError, match='either factor or target'):
            reaction.scaled_copy(None, **kwargs)
    for factor in (0, -1, float('inf')):
        with pytest.raises(ValueError, match='greater than 0'):
            reaction.scaled_copy(None, factor=factor)
