"""Issue #97: adding a sample to a reaction saved the sample: ``Sample.split()`` (and ``copy()`` for
products) always sent ``PUT /api/v1/samples/:id``, also for a saved sample nobody had changed. The
split itself is created by the ELN when the reaction is saved (``parent_id``,
``Usecases::Reactions::UpdateMaterials``), and the web interface does not write a sample dropped
into a reaction. A batch or an inventory bottle of another user was written, or the step failed.
And ``a + b`` of two material lists split and saved every sample of ``b``."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_sample_properties import SEGMENTS, SESSION, _sample_json  # noqa: E402

from chemotion_api.elements.abstract_element import AbstractElement  # noqa: E402
from chemotion_api.elements.reaction import Reaction  # noqa: E402
from chemotion_api.elements.sample import Sample  # noqa: E402


def _loaded_sample(sample_id=2, **kwargs) -> Sample:
    sample = Sample(SEGMENTS, SESSION, json_data=_sample_json(sample_id, **kwargs))
    sample._data_loaded = True
    return sample


def _loaded_reaction(**materials) -> Reaction:
    data = {'id': 1, 'type': 'reaction', 'name': '', 'starting_materials': [], 'reactants': [], 'products': [],
            'solvents': [], 'purification_solvents': []} | materials
    reaction = Reaction(SEGMENTS, SESSION, json_data=data)
    reaction._data_loaded = True
    reaction._set_json_data(data)
    return reaction


@pytest.fixture
def saves(monkeypatch):
    from chemotion_api import user
    monkeypatch.setattr(user.User, 'load_me', lambda session: type('U', (), {
        'get_next_short_label': lambda self, kind: 'U-7'})())
    saved: list = []

    def fake_save(self, load_after_save=False):
        saved.append(self.id)
        if self.is_new:                     # what a create does: the server assigns an id
            self.json_data['id'] = self.id = 99
            self.json_data['is_new'] = False
    monkeypatch.setattr(AbstractElement, 'save', fake_save)
    monkeypatch.setattr(Sample, 'load', lambda self: None)
    return saved


def test_splitting_a_saved_unchanged_sample_does_not_save_it(saves):
    sample = _loaded_sample()
    split = sample.split()
    assert saves == []
    assert split.is_new and split.json_data['parent_id'] == 2 and split.json_data['is_split'] is True


def test_appending_a_saved_unchanged_sample_to_a_reaction_does_not_save_it(saves):
    reaction = _loaded_reaction()
    sample = _loaded_sample()
    reaction.starting_materials.append(sample)
    reaction.reactants.append(_loaded_sample(3))
    reaction.products.append(_loaded_sample(4))
    assert saves == []


def test_the_split_carries_what_the_reaction_save_needs(saves):
    """The ELN creates the subsample from `parent_id` when the reaction is saved."""
    reaction = _loaded_reaction()
    reaction.starting_materials.append(_loaded_sample())
    material = reaction.starting_materials[0]
    assert material.is_new and material.json_data['parent_id'] == 2
    sent = material.clean_data()
    assert sent['parent_id'] == 2 and sent['is_split'] is True and sent['is_new'] is True
    assert sent['molecule_id'] == 1


def test_a_changed_sample_is_still_saved_first(saves):
    sample = _loaded_sample()
    sample.properties['external_label'] = 'batch 7'
    assert sample.has_unsaved_changes()
    sample.split()
    assert saves == [2]


def test_a_new_sample_is_still_created_first(saves):
    sample = Sample(SEGMENTS, SESSION, json_data=_sample_json(None) | {'is_new': True})
    split = sample.split()
    assert saves == [None]
    assert split.json_data['parent_id'] == 99


def test_a_pending_analysis_is_saved_first(saves):
    sample = _loaded_sample()
    sample.analyses.add_analyses('NMR')
    assert sample.has_unsaved_changes()
    sample.split()
    assert saves == [2]


def test_a_queued_file_is_saved_first(saves):
    sample = _loaded_sample()
    sample._attachment_container()._to_uploads.append({'file_uuid': 'u-1', 'file_path': 'msds.pdf',
                                                         'filename': 'msds.pdf', 'mime_type': 'application/pdf'})
    assert sample.has_unsaved_changes()
    sample.split()
    assert saves == [2]


def test_an_unchanged_sample_has_no_unsaved_changes_and_nothing_is_requested():
    """SESSION has no request methods: a request would raise and count as a change."""
    assert not _loaded_sample().has_unsaved_changes()


def test_copying_a_saved_unchanged_sample_does_not_save_it(saves):
    copy = _loaded_sample().copy()
    assert saves == []
    assert copy.is_new and copy.json_data['short_label'] == 'U-7'


def test_a_materials_place_in_its_reaction_is_not_copied_into_the_split(saves):
    """As before, when the split read the record of GET /samples/:id, which has no reaction link."""
    source = _loaded_reaction(starting_materials=[_sample_json(2) | {
        'reference': True, 'coefficient': 3, 'equivalent': 1.0, 'waste': True, 'position': 4, 'show_label': True}])
    material = source.starting_materials[0]
    split = material.split()
    assert saves == []
    for field in ('reference', 'coefficient', 'equivalent', 'waste', 'position', 'show_label'):
        assert field not in split.json_data
    # the source keeps its place in its reaction
    assert material.properties['reference'] is True and material.properties['coefficient'] == 3


def test_adding_two_material_lists_is_a_plain_list_and_writes_nothing(saves):
    reaction = _loaded_reaction(starting_materials=[_sample_json(2)], reactants=[_sample_json(3)])
    starting, reactant = reaction.starting_materials[0], reaction.reactants[0]
    both = reaction.starting_materials + reaction.reactants
    assert type(both) is list
    assert both[0] is starting and both[1] is reactant
    assert saves == []
    assert reactant.role_in_reaction == 'reactants' and reactant.properties['position'] == 0
    assert len(reaction.starting_materials) == 1 and len(reaction.reactants) == 1


def test_adding_to_a_material_list_in_place_still_splits(saves):
    reaction = _loaded_reaction()
    materials = reaction.starting_materials
    materials += [_loaded_sample()]
    assert reaction.starting_materials[0].is_new
    assert reaction.starting_materials[0].json_data['parent_id'] == 2


def test_a_renamed_sample_has_unsaved_changes():
    """The `name` setter writes into `json_data`; the comparison is with the record as loaded."""
    sample = _loaded_sample()
    sample.name = 'renamed'
    assert sample.has_unsaved_changes()


def test_asking_twice_still_sees_an_analysis_change():
    """Serialising writes analysis edits into `json_data`, so the first call must not hide them."""
    container = {'id': 10, 'container_type': 'root', 'name': 'root', 'description': '', 'extended_metadata': {},
                 'children': [{'id': 11, 'container_type': 'analyses', 'name': '', 'description': '',
                               'extended_metadata': {}, 'children': [
                                   {'id': 12, 'container_type': 'analysis', 'name': 'NMR', 'description': 'old',
                                    'extended_metadata': {'kind': 'x'}, 'children': []}]}]}
    sample = Sample(SEGMENTS, SESSION, json_data=_sample_json(2) | {'container': container})
    sample._data_loaded = True
    sample.analyses[0]['description'] = 'new'
    assert sample.has_unsaved_changes()
    assert sample.has_unsaved_changes()
