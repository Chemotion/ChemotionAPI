"""Issue #106: ``Reaction.scaled_copy`` keeps every material's coefficient, as documented and as the
ELN web interface's copy does (``Reaction#buildCopy`` clones each sample with its coefficient).

The coefficient is the material's place in its reaction, so only the reaction's record carries it;
a split or copy built from the sample's own record has the default 1. ``scaled_copy`` now sets it
from the source instead of relying on what the split or copy carries.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from chemotion_api.elements.abstract_element import AbstractElement
from chemotion_api.elements.reaction import Reaction
from chemotion_api.elements.sample import Sample
from test_sample_properties import SEGMENTS, SESSION, _reaction, _sample, _sample_json

ROLES = ('starting_materials', 'reactants', 'products', 'solvents')


def _from_sample_record(source):
    """A split or copy built from the sample route's record, which has no coefficient."""
    data = _sample_json(None, mw=source.molecule['molecular_weight'])
    data |= {'is_new': True, 'parent_id': source.id, 'target_amount_value': source.properties['target_amount']['value'],
             'target_amount_unit': source.properties['target_amount']['unit']}
    for field in ('coefficient', 'reference', 'equivalent', 'position', 'waste', 'show_label'):
        data.pop(field, None)
    return Sample(SEGMENTS, SESSION, json_data=data)


class _Collection:
    def new_reaction(self):
        return Reaction(SEGMENTS, SESSION, json_data={
            'type': 'reaction', 'name': '', 'is_new': True, 'starting_materials': [], 'reactants': [],
            'products': [], 'solvents': [], 'purification_solvents': []})


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(Sample, 'split', _from_sample_record)
    monkeypatch.setattr(Sample, 'copy', _from_sample_record)
    monkeypatch.setattr(AbstractElement, 'save', lambda self, load_after_save=False: None)


def _source():
    ref = _sample(1, mw=100.0, reference=True, coefficient=1, target_amount_value=1.0, target_amount_unit='g')
    reactant = _sample(2, mw=50.0, coefficient=2, target_amount_value=1.0, target_amount_unit='g')
    reaction = _reaction([ref], [reactant])
    reaction.properties['products'].append_no_split(_sample(3, mw=120.0, coefficient=3, real_amount_value=0.5))
    reaction.properties['solvents'].append_no_split(
        _sample(4, mw=18.0, coefficient=4, target_amount_value=0.01, target_amount_unit='l'))
    return reaction


def _coefficients(reaction):
    return {role: [m.properties['coefficient'] for m in getattr(reaction, role)] for role in ROLES}


def test_the_scaled_copy_keeps_the_coefficients(offline):
    source = _source()
    copy = source.scaled_copy(_Collection(), factor=2)
    assert _coefficients(copy) == _coefficients(source) == {
        'starting_materials': [1], 'reactants': [2], 'products': [3], 'solvents': [4]}


def test_the_coefficients_are_sent_with_the_new_reaction(offline):
    copy = _source().scaled_copy(_Collection(), factor=2)
    sent = {role: [m.clean_data()['coefficient'] for m in getattr(copy, role)] for role in ROLES}
    assert sent == {'starting_materials': [1], 'reactants': [2], 'products': [3], 'solvents': [4]}


def test_amounts_reference_and_equivalents_are_as_before(offline):
    """Unchanged: amounts times the factor in their unit, the reference kept, the equivalents
    recomputed, and the products' real amounts cleared."""
    source = _source()
    copy = source.scaled_copy(_Collection(), factor=2)
    assert copy.starting_materials[0].properties['target_amount'].to_dict() == {'value': 2.0, 'unit': 'g'}
    assert copy.reactants[0].properties['target_amount'].to_dict() == {'value': 2.0, 'unit': 'g'}
    assert copy.solvents[0].properties['target_amount'].to_dict() == {'value': 0.02, 'unit': 'l'}
    assert copy.reference_sample is copy.starting_materials[0]
    assert copy.reactants[0].properties['equivalent'] == pytest.approx(
        source.reactants[0].properties['equivalent'])
    assert copy.products[0].properties['real_amount']['value'] is None


def test_the_scaled_copy_keeps_waste_and_show_label(offline):
    """Also the place in the reaction: the web interface's copy clones each material with them."""
    source = _source()
    source.reactants[0].properties['waste'] = True
    source.reactants[0].properties['show_label'] = True
    copy = source.scaled_copy(_Collection(), factor=2)
    assert copy.reactants[0].properties['waste'] is True
    assert copy.reactants[0].properties['show_label'] is True
    sent = copy.reactants[0].clean_data()
    assert sent['waste'] is True and sent['show_label'] is True
