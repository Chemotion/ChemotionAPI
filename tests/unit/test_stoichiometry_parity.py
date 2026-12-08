"""Stoichiometry parity with the ELN (G16): the reference cases of docs/mcp/inventory.md section 4.

The ELN formulas are the contract (decision 10): yield capped at 100 %, a theoretical maximum
amount for products, equivalents for solvents, TON and TOF for gas products.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_sample_properties import _reaction, _sample  # noqa: E402

from chemotion_api.elements.utils import GasType, QuantityUnit  # noqa: E402

BENZALDEHYDE, NABH4, BENZYL_ALCOHOL = 106.12, 37.83, 108.14


def _mat(sample_id, mw, grams=None, **kw):
    kw.setdefault('target_amount_unit', 'g')
    if grams is not None:
        kw['target_amount_value'] = grams
    return _sample(sample_id, mw=mw, **kw)


def _product(sample_id, mw, grams, **kw):
    return _sample(sample_id, mw=mw, real_amount_value=grams, real_amount_unit='g', **kw)


def _reduction(product_g=0.850, product_purity=1.0, ref_coeff=1, product_coeff=1):
    ref = _mat(1, BENZALDEHYDE, 1.000, coefficient=ref_coeff)
    nabh4 = _mat(2, NABH4, 0.600)
    reaction = _reaction([ref, nabh4])
    product = _product(3, BENZYL_ALCOHOL, product_g, purity=product_purity, coefficient=product_coeff)
    reaction.properties['products'].append_no_split(product)
    reaction.reference_sample = ref
    reaction.update_equivalent()
    return reaction, ref, nabh4, product


# --- case 1.1: unit conversions of one sample (unchanged client behaviour, pinned) ---------------

def test_ethanol_five_ml():
    s = _sample(1, mw=46.07, density=0.789, target_amount_value=0.005, target_amount_unit='l')
    assert s.gram == pytest.approx(3.945)
    assert s.mol == pytest.approx(0.085631, rel=1e-4)
    s.properties['purity'] = 0.96
    assert s.mol == pytest.approx(0.082205, rel=1e-4)


def test_ethanol_reverse_with_purity():
    s = _sample(1, mw=46.07, density=0.789, purity=0.96, target_amount_value=0.100, target_amount_unit='mol')
    assert s.gram == pytest.approx(4.79896, rel=1e-5)
    assert s.liter == pytest.approx(6.0823e-3, rel=1e-4)


def test_butyllithium_molarity():
    s = _sample(1, mw=64.06, molarity_value=2.5, molarity_unit='M', density=0, target_amount_value=0.004,
                target_amount_unit='l')
    assert s.mol == pytest.approx(0.0100)
    assert s.gram == pytest.approx(0.6406)
    t = _sample(2, mw=64.06, molarity_value=2.5, molarity_unit='M', density=0, purity=0.9,
                target_amount_value=0.6406, target_amount_unit='g')
    assert t.liter == pytest.approx(3.6e-3, rel=1e-4)
    assert t.mol == pytest.approx(9.0e-3, rel=1e-4)


# --- case 1.2: equivalents, yield, max amount -----------------------------------------------------

def test_equivalent_yield_and_max_amount():
    reaction, ref, nabh4, product = _reduction()
    assert ref.mol == pytest.approx(9.4233e-3, rel=1e-4)
    assert ref.equivalent == 1
    assert nabh4.equivalent == pytest.approx(1.6831, rel=1e-4)
    assert product.max_amount == pytest.approx(1.01904, rel=1e-4)
    assert product.equivalent == pytest.approx(0.83412, rel=1e-4)
    assert ref.max_amount is None and nabh4.max_amount is None


def test_reverse_equivalent_sets_the_amount():
    reaction, ref, nabh4, product = _reduction()
    nabh4.set_amount(1.5, QuantityUnit.Equivalent)
    assert nabh4.gram == pytest.approx(0.5347, rel=1e-3)
    nabh4.properties['purity'] = 0.98
    nabh4.set_amount(1.5, QuantityUnit.Equivalent)
    assert nabh4.gram == pytest.approx(0.5456, rel=1e-3)


def test_product_purity_enters_yield_and_max_amount():
    _, _, _, product = _reduction(product_purity=0.95)
    assert product.equivalent == pytest.approx(0.79242, rel=1e-4)
    assert product.max_amount == pytest.approx(1.07267, rel=1e-4)
    assert 0.850 / product.max_amount == pytest.approx(product.equivalent)


def test_yield_is_capped_at_one_hundred_percent():
    """1.200 g of product from 1.000 g reference: the ELN shows 100 %, the client used to give 117.8 %."""
    _, _, _, product = _reduction(product_g=1.200)
    assert product.equivalent == 1


# --- case 1.3: coefficient ----------------------------------------------------------------------

def test_coefficient_enters_the_yield_and_the_max_amount():
    ref = _mat(1, BENZALDEHYDE, 2.000, coefficient=2)
    reaction = _reaction([ref])
    product = _product(2, 212.25, 1.500)
    reaction.properties['products'].append_no_split(product)
    reaction.reference_sample = ref
    reaction.update_equivalent()
    assert product.max_amount == pytest.approx(2.0001, rel=1e-4)
    assert product.equivalent == pytest.approx(0.75, rel=1e-3)


# --- solvent equivalent (ELN: n_solvent / n_ref when the solvent has density or molarity) ---------

def test_solvent_has_an_equivalent_from_its_density():
    ref = _mat(1, BENZALDEHYDE, 1.000)
    reaction = _reaction([ref])
    ethanol = _sample(2, mw=46.07, density=0.789, target_amount_value=0.005, target_amount_unit='l')
    reaction.properties['solvents'].append_no_split(ethanol)
    reaction.reference_sample = ref
    reaction.update_equivalent()
    assert ethanol.equivalent == pytest.approx(0.085631 / 9.4233e-3, rel=1e-3)


def test_solvent_without_density_has_no_equivalent():
    ref = _mat(1, BENZALDEHYDE, 1.000)
    reaction = _reaction([ref])
    solvent = _sample(2, mw=46.07, density=0, target_amount_value=0.005, target_amount_unit='l')
    reaction.properties['solvents'].append_no_split(solvent)
    reaction.reference_sample = ref
    reaction.update_equivalent()
    assert solvent.equivalent is None


# --- case 1.4: gas schema -------------------------------------------------------------------------

def _gas_reaction(ppm):
    feed = _sample(1, mw=28.0, target_amount_value=1.0, target_amount_unit='mol', gas_type='feedstock')
    cat = _sample(2, mw=500.0, target_amount_value=1.0e-6, target_amount_unit='mol', gas_type='catalyst')
    reaction = _reaction([feed, cat])
    reaction.properties['gaseous'] = True
    reaction.properties['vessel_size'] = {'amount': 25, 'unit': 'ml'}
    gas = _sample(3, mw=28.0, gas_type='gas', real_amount_unit='mol')
    reaction.properties['products'].append_no_split(gas)
    gas.properties['gas_phase_data'] = {'time': {'unit': 'h', 'value': 2}, 'temperature': {'unit': '°C', 'value': 25},
                                        'part_per_million': ppm}
    reaction.reference_sample = feed
    reaction.update_equivalent()
    return reaction, feed, cat, gas


@pytest.mark.parametrize('ppm, yield_, ton, tof', [(5000, 0.0049304, 5.1066, 2.5533),
                                                    (10000, 0.0098608, 10.2132, 5.1066)])
def test_gas_yield_ton_and_tof(ppm, yield_, ton, tof):
    _, feed, cat, gas = _gas_reaction(ppm)
    assert gas.gas_type == GasType.GAS
    assert gas.equivalent == pytest.approx(yield_, rel=2e-3)
    assert gas.calculate_turnover_number() == pytest.approx(ton, rel=2e-3)
    assert gas.calculate_turnover_frequency() == pytest.approx(tof, rel=2e-3)


def test_gas_yield_is_capped_and_turnover_needs_a_catalyst():
    reaction, feed, cat, gas = _gas_reaction(5_000_000)
    assert gas.equivalent == 1
    assert feed.calculate_turnover_number() is None            # not a gas product
    reaction_catalyst = cat.mol
    assert reaction_catalyst == pytest.approx(1.0e-6)
    cat.properties['gas_type'] = GasType.OFF
    assert reaction.get_catalyst() is None
    assert gas.calculate_turnover_number() is None


def test_reference_of_unsaved_materials_is_the_one_given():
    """Materials that are not saved yet all have the id None; setting the reference flagged every one of them."""
    ref = _mat(None, BENZALDEHYDE, 1.000)
    other = _mat(None, NABH4, 0.600)
    product = _product(None, BENZYL_ALCOHOL, 0.850)
    reaction = _reaction([ref, other])
    reaction.properties['products'].append_no_split(product)
    reaction.reference_sample = ref
    assert [m.properties['reference'] for m in (ref, other, product)] == [True, False, False]
    assert reaction.reference_sample is ref
    assert product.equivalent == pytest.approx(0.83412, rel=1e-4)
