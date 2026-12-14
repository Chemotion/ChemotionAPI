"""Issue #96: ``Reaction.save()`` recomputed every equivalent and the yield before each save, so a
text-only change to a reaction set up in the web interface rewrote its yield (stored as the first
product's equivalent) and set the equivalents of its solvents to null. The ELN web interface
(v4.0.2) recomputes them only when an amount, the reference or a coefficient changes; a save
sends them as they are. Now the client recomputes only after such a change, or when asked."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_sample_properties import SEGMENTS, SESSION, _sample, _sample_json  # noqa: E402

import chemotion_api  # noqa: E402
from chemotion_api.elements.abstract_element import AbstractElement  # noqa: E402
from chemotion_api.elements.reaction import Reaction  # noqa: E402
from chemotion_api.utils import UnitDict  # noqa: E402

EMPTY_ELEMENTS = os.path.join(os.path.dirname(chemotion_api.__file__), 'elements', 'empty_elements')

#: As stored by the web interface: a yield of 5.66 %, which the client's formula (product mol over the
#: reference's target mol) puts at 97 %, and a solvent equivalent the client cannot compute (no density).
STORED_YIELD = 0.0566
STORED_SOLVENT_EQ = 2.5


def _loaded_reaction() -> Reaction:
    with open(os.path.join(EMPTY_ELEMENTS, 'reaction.json')) as f:
        data = json.load(f)
    data |= {
        'id': 1, 'type': 'reaction', 'is_new': False, 'status': 'Planned',
        'starting_materials': [_sample_json(11, mw=157.0, target_amount_unit='mol', target_amount_value=0.001,
                                            reference=True, equivalent=1.0)],
        'reactants': [_sample_json(12, mw=121.9, target_amount_unit='mol', target_amount_value=0.0012,
                                   equivalent=1.2)],
        'products': [_sample_json(13, mw=154.2, real_amount_unit='g', real_amount_value=0.15,
                                  equivalent=STORED_YIELD)],
        'solvents': [_sample_json(14, mw=92.1, target_amount_unit='l', target_amount_value=0.01,
                                  equivalent=STORED_SOLVENT_EQ)],
    }
    reaction = Reaction(SEGMENTS, SESSION, json_data=data)
    reaction._data_loaded = True
    reaction._set_json_data(data)       # parsed as load() does: the materials are complete
    return reaction


@pytest.fixture
def sent(monkeypatch):
    """The materials' equivalents and the yield each save sends."""
    saves: list[dict] = []

    def fake_save(self, load_after_save=False):
        data = self.clean_data()
        saves.append({role: [m['equivalent'] for m in data['materials'][role]]
                      for role in ('starting_materials', 'reactants', 'products', 'solvents')}
                     | {'yield': data['yield']})
    monkeypatch.setattr(AbstractElement, 'save', fake_save)
    return saves


def test_a_text_only_save_sends_the_stored_yield_and_solvent_equivalents(sent):
    reaction = _loaded_reaction()
    reaction.properties['status'] = 'Successful'
    reaction.properties['observation'] = 'colourless crystals'
    reaction.save()
    assert sent[0]['products'] == [STORED_YIELD]
    assert sent[0]['yield'] == pytest.approx(STORED_YIELD * 100)
    assert sent[0]['solvents'] == [STORED_SOLVENT_EQ]
    assert sent[0]['starting_materials'] == [1.0] and sent[0]['reactants'] == [1.2]


def test_a_save_without_any_change_changes_nothing_in_memory(sent):
    reaction = _loaded_reaction()
    reaction.save()
    assert reaction.products[0].properties['equivalent'] == STORED_YIELD
    assert reaction.solvents[0].properties['equivalent'] == STORED_SOLVENT_EQ


def test_an_amount_change_still_recomputes(sent):
    reaction = _loaded_reaction()
    reaction.products[0].set_amount(0.077, 'g')
    reaction.save()
    expected = 0.077 / 154.2 / 0.001
    assert sent[0]['products'][0] == pytest.approx(expected)
    assert sent[0]['yield'] == pytest.approx(expected * 100)


def test_an_amount_written_underneath_the_handlers_still_recomputes(sent):
    reaction = _loaded_reaction()
    reaction.reactants[0]._properties['target_amount'] = UnitDict(unit='mol', value=0.003)
    reaction.save()
    assert sent[0]['reactants'] == [pytest.approx(3.0)]


@pytest.mark.parametrize('change', ['coefficient', 'purity', 'reference', 'density', 'molecular_weight'])
def test_a_change_to_what_the_equivalents_follow_recomputes(sent, monkeypatch, change):
    reaction = _loaded_reaction()
    product = reaction.products[0]
    if change == 'coefficient':
        product.properties['coefficient'] = 2
    elif change == 'purity':
        reaction.starting_materials[0]._properties['purity'] = 0.5
    elif change == 'reference':
        reaction.reference_sample = reaction.reactants[0]
    elif change == 'density':
        reaction.solvents[0]._properties['density'] = 0.87
    else:
        product._molecule['molecular_weight'] = 300.0
    calls = []
    recompute = Reaction.update_equivalent
    monkeypatch.setattr(Reaction, 'update_equivalent', lambda self: (calls.append(1), recompute(self)))
    reaction.save()
    assert calls == [1]


def test_adding_a_material_recomputes(sent):
    reaction = _loaded_reaction()
    reaction.properties['reactants'].append_no_split(_sample(15, target_amount_unit='mol', target_amount_value=0.002))
    reaction.save()
    assert sent[0]['products'][0] != STORED_YIELD
    assert sent[0]['reactants'][1] == pytest.approx(2.0)


def test_removing_a_material_recomputes(sent):
    reaction = _loaded_reaction()
    reaction.reactants.remove(reaction.reactants[0])
    reaction.save()
    assert sent[0]['products'][0] != STORED_YIELD


def test_the_caller_can_force_or_skip_the_recompute(sent):
    reaction = _loaded_reaction()
    reaction.save(update_equivalents=True)
    assert sent[-1]['products'][0] == pytest.approx(0.15 / 154.2 / 0.001)
    reaction = _loaded_reaction()
    reaction.reactants[0]._properties['target_amount'] = UnitDict(unit='mol', value=0.003)
    reaction.save(update_equivalents=False)
    assert sent[-1]['reactants'] == [1.2] and sent[-1]['products'] == [STORED_YIELD]


def test_after_a_save_only_a_further_change_recomputes(sent, monkeypatch):
    reaction = _loaded_reaction()
    reaction.reactants[0]._properties['target_amount'] = UnitDict(unit='mol', value=0.003)
    reaction.save()
    calls = []
    monkeypatch.setattr(Reaction, 'update_equivalent', lambda self: calls.append(1))
    reaction.properties['status'] = 'Done'
    reaction.save()
    assert calls == []
    reaction.reactants[0]._properties['target_amount'] = UnitDict(unit='mol', value=0.004)
    reaction.save()
    assert calls == [1]


def test_a_failed_save_recomputes_again_on_the_next(monkeypatch):
    reaction = _loaded_reaction()
    reaction.reactants[0]._properties['target_amount'] = UnitDict(unit='mol', value=0.003)

    def failing_save(self, load_after_save=False):
        raise ConnectionError('500')
    monkeypatch.setattr(AbstractElement, 'save', failing_save)
    with pytest.raises(ConnectionError):
        reaction.save()
    calls = []
    monkeypatch.setattr(Reaction, 'update_equivalent', lambda self: calls.append(1))
    with pytest.raises(ConnectionError):
        reaction.save()
    assert calls == [1]


def test_a_new_reaction_is_always_recomputed(monkeypatch):
    reaction = Reaction(SEGMENTS, SESSION, json_data={
        'id': None, 'is_new': True, 'type': 'reaction', 'name': '', 'starting_materials': [], 'reactants': [],
        'products': [], 'solvents': [], 'purification_solvents': []})
    calls = []
    monkeypatch.setattr(Reaction, 'update_equivalent', lambda self: calls.append(1))
    monkeypatch.setattr(AbstractElement, 'save', lambda self, load_after_save=False: None)
    reaction.save()
    assert calls == [1]


def test_loading_a_reaction_makes_no_request():
    """The state is read from the parsed data; SESSION has no get, so a request would fail."""
    reaction = _loaded_reaction()
    assert reaction._stoichiometry_baseline == reaction._stoichiometry_state()
