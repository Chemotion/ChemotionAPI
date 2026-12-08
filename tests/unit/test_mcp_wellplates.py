"""Offline tests of the wellplate and screen tools (M3.4) and the wellplate additions (G11)."""
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mcp_m3_helpers import HOSTILE, check, hostile_stays_literal, rejects  # noqa: E402
from test_sample_properties import SEGMENTS, SESSION, _sample  # noqa: E402

from chemotion_api.elements.screen import Screen  # noqa: E402
from chemotion_api.elements.wellplate import Wellplate  # noqa: E402
from chemotion_api.mcp import catalog  # noqa: E402
from chemotion_api.mcp.data import wellplates as data  # noqa: E402

NAMES = ["get_wellplate", "create_wellplate", "assign_wells", "remove_well_samples", "edit_readout_titles",
         "import_wellplate_spreadsheet", "edit_screen_contents"]


def _plate(width=3, height=2, wells=None, titles=None):
    records = wells if wells is not None else [
        {'id': 100 + 10 * y + x, 'type': 'well', 'position': {'x': x + 1, 'y': y + 1}, 'sample': None,
         'readouts': [], 'additive': None, 'color_code': None, 'label': 'Molecular structure'}
        for x in range(width) for y in range(height)]
    return Wellplate(SEGMENTS, SESSION, json_data={'id': 4, 'type': 'wellplate', 'name': 'wp', 'short_label': 'API-WP1',
                                                     'width': width, 'height': height, 'wells': records,
                                                     'readout_titles': titles or [], 'description': {'ops': []}})


def test_registered():
    reg = catalog.registry()
    assert [reg[n].effect for n in NAMES] == ["read", "write", "write", "destructive", "write", "destructive", "write"]
    assert all(reg[n].work_package == "M3.4" for n in NAMES)


def test_renders():
    check("get_wellplate", {"id": 1})
    src = check("create_wellplate", {"collection_id": 2, "name": "N", "width": 6, "height": 4, "description": "d"})
    assert "plate.resize(6, 4)" in src
    assert "resize" not in check("create_wellplate", {"collection_id": 2, "name": "N"})
    src = check("assign_wells", {"id": 1, "assignments": [{"position": "A1", "sample_id": 3, "label": "x",
                                                            "readouts": [{"value": 1.5, "unit": "nm"}]},
                                                           {"position": "b2", "swap_with": "C3", "color_code": None}]})
    assert "plate.save()" in src
    src = check("remove_well_samples", {"id": 1, "positions": ["A1", "B2"], "confirm": True})
    assert src.splitlines()[1].startswith("# Effect: takes the samples out of wells A1, B2 of wellplate 1")
    check("edit_readout_titles", {"id": 1, "titles": ["OD", "IC50"]})
    src = check("import_wellplate_spreadsheet", {"id": 1, "path": "/tmp/a.xlsx", "confirm": True})
    assert "# Effect: reads /tmp/a.xlsx into wellplate 1" in src
    check("edit_screen_contents", {"id": 1, "add_wellplate_ids": [2], "remove_research_plan_ids": [3],
                                   "component_graph": {"nodes": [], "edges": []}})


@pytest.mark.parametrize("name, args", [
    ("get_wellplate", {}), ("create_wellplate", {"collection_id": 1}),
    ("create_wellplate", {"collection_id": 1, "name": "n", "width": 101}),
    ("create_wellplate", {"collection_id": 1, "name": "n", "height": 0}),
    ("assign_wells", {"id": 1, "assignments": []}),
    ("assign_wells", {"id": 1, "assignments": [{"sample_id": 3}]}),
    ("assign_wells", {"id": 1, "assignments": [{"position": "1A"}]}),
    ("assign_wells", {"id": 1, "assignments": [{"position": "A1", "color_code": "red"}]}),
    ("assign_wells", {"id": 1, "assignments": [{"position": "A1", "x": 1}]}),
    ("remove_well_samples", {"id": 1, "positions": ["A1"]}),
    ("remove_well_samples", {"id": 1, "positions": ["A1"], "confirm": False}),
    ("remove_well_samples", {"id": 1, "positions": [], "confirm": True}),
    ("remove_well_samples", {"id": 1, "positions": ["A1", "A1"], "confirm": True}),
    ("edit_readout_titles", {"id": 1, "titles": []}),
    ("edit_readout_titles", {"id": 1, "titles": [""]}),
    ("import_wellplate_spreadsheet", {"id": 1, "path": "/x.xlsx"}),
    ("import_wellplate_spreadsheet", {"id": 1, "path": "", "confirm": True}),
    ("edit_screen_contents", {"id": 1}),
    ("edit_screen_contents", {"id": 1, "add_wellplate_ids": [0]}),
    ("edit_screen_contents", {"id": 1, "component_graph": {"nodes": []}}),
])
def test_rejects(name, args):
    rejects(name, args)


def test_hostile_strings():
    hostile_stays_literal("create_wellplate", {"collection_id": 1, "name": HOSTILE, "description": HOSTILE})
    hostile_stays_literal("assign_wells", {"id": 1, "assignments": [{"position": "A1", "label": HOSTILE,
                                                                     "additive": HOSTILE}]})
    hostile_stays_literal("edit_readout_titles", {"id": 1, "titles": [HOSTILE]})
    hostile_stays_literal("import_wellplate_spreadsheet", {"id": 1, "path": HOSTILE, "confirm": True})


# --- G11 ---------------------------------------------------------------------------------------

def test_readout_titles_resize_every_wells_readouts():
    plate = _plate(titles=['A'])
    plate.well(0, 'A').readouts = [{'value': 5, 'unit': 'nm'}]
    plate.readout_titles = ['A', 'B']
    assert plate.well(0, 'A').readouts == [{'value': 5, 'unit': 'nm'}, {'value': '', 'unit': ''}]
    assert plate.well(2, 'B').readouts == [{'value': '', 'unit': ''}] * 2
    plate.readout_titles = ['Only']
    assert plate.well(0, 'A').readouts == [{'value': 5, 'unit': 'nm'}]
    with pytest.raises(ValueError, match='strings'):
        plate.readout_titles = [1]                                   # type: ignore[list-item]
    with pytest.raises(ValueError, match='1 readout title'):
        plate.well(0, 'A').readouts = [{'value': 1}, {'value': 2}]


def test_well_details_are_serialised_and_titles_sent():
    plate = _plate(titles=['T'])
    well = plate.well(1, 'B')
    well.label, well.additive, well.color_code = 'ctrl', 'DMSO', '#00ff00'
    well.readouts = [{'value': 0.5, 'unit': 'OD'}]
    sent = plate._clean_properties_data()
    record = next(w for w in sent['wells'] if w['position'] == {'x': 2, 'y': 2})
    assert (record['label'], record['additive'], record['color_code']) == ('ctrl', 'DMSO', '#00ff00')
    assert record['readouts'] == [{'value': 0.5, 'unit': 'OD'}]
    assert sent['readout_titles'] == ['T']
    # the saved plate object keeps its own json untouched
    assert plate.json_data['wells'][3]['sample'] is None


def test_well_outside_the_plate_and_missing_record():
    plate = _plate(wells=[])
    assert plate.well(2, 'B').is_empty()                              # a record is added for it
    assert plate.json_data['wells'][0]['is_new'] is True
    with pytest.raises(IndexError):
        plate.well(3, 'A')
    with pytest.raises(IndexError):
        plate.well(0, 'C')


def test_move_well_exchanges_two_samples_without_splitting():
    plate = _plate()
    first, second = _sample(1), _sample(2)
    plate.wells[0].place_loaded('A', first)
    plate.wells[1].place_loaded('A', second)
    plate.well(0, 'A').label = 'stays'
    target = plate.move_well((0, 'A'), (1, 'A'))
    assert target.sample is first and plate.well(0, 'A').sample is second
    assert plate.well(0, 'A').label == 'stays'                         # details stay with the well
    with pytest.raises(ValueError, match='B1 holds no sample|A2 holds no sample'):
        plate.move_well((0, 'A'), (0, 'B'))
    with pytest.raises(ValueError, match='holds no sample'):
        plate.move_well((2, 'A'), (0, 'A'))


# --- data helpers ------------------------------------------------------------------------------

def test_position_parser():
    assert data.position('A1') == (0, 'A') and data.position(' h12 ') == (11, 'H') and data.position('AB3') == (2, 'AB')
    for bad in ('', '1A', 'A0', 'A', 'A1B', 'A-1'):
        with pytest.raises(ValueError, match='well position'):
            data.position(bad)


def test_wellplate_data_lists_only_wells_with_content():
    plate = _plate(titles=['T'])
    plate.wells[0].place_loaded('A', _sample(7))
    plate.well(2, 'B').additive = 'x'
    plate.well(1, 'A').readouts = [{'value': 2, 'unit': 'u'}]
    plate.well(1, 'B').readouts = [{'value': '', 'unit': ''}]
    result = data.wellplate_data(plate)
    assert [w['position'] for w in result['wells']] == ['A1', 'A2', 'B3']
    assert result['wells'][0]['sample']['id'] == 7 and result['wells'][1]['readouts'] == [{'value': 2, 'unit': 'u'}]
    assert (result['width'], result['height'], result['size'], result['readout_titles']) == (3, 2, 6, ['T'])


def test_assign_and_remove_helpers():
    plate = _plate(titles=['T'])
    plate.wells[0].place_loaded('A', _sample(1))
    plate.wells[1].place_loaded('A', _sample(2))
    done = data.assign(SimpleNamespace(), plate, [
        {'position': 'A1', 'swap_with': 'A2', 'label': 'L', 'readouts': [{'value': 3, 'unit': 'u'}]}])
    assert done == ['A1'] and plate.well(0, 'A').sample.id == 2 and plate.well(0, 'A').label == 'L'
    with pytest.raises(ValueError, match='already holds a sample'):
        data.assign(SimpleNamespace(get_sample=lambda i: _sample(i)), plate, [{'position': 'A1', 'sample_id': 9}])
    removed = data.remove_samples(plate, ['A1', 'B2', 'a2'])
    assert removed == [{'position': 'A1', 'sample_id': 2}, {'position': 'A2', 'sample_id': 1}]
    assert plate.well(0, 'A').sample is None


def test_edit_screen_adds_once_removes_and_replaces_the_graph():
    screen = Screen(SEGMENTS, SESSION, json_data={'id': 1, 'type': 'screen', 'name': 's', 'wellplates': [{'id': 1}, {'id': 2}],
                                                    'research_plans': [{'id': 5}]})
    links = data.edit_screen(screen, add_wellplate_ids=[2, 3], remove_wellplate_ids=[1], remove_research_plan_ids=[5],
                             add_research_plan_ids=[6], component_graph={'nodes': [{'id': 'n'}], 'edges': []})
    assert links == {'wellplate_ids': [2, 3], 'research_plan_ids': [6]}
    assert screen.wellplate_ids == [2, 3]
    assert screen.properties['component_graph_data'] == {'nodes': [{'id': 'n'}], 'edges': []}


def test_positions_outside_the_plate_are_value_errors():
    plate = _plate(titles=['T'])
    with pytest.raises(ValueError):
        data.remove_samples(plate, ['Z1'])
    with pytest.raises(ValueError):
        data.assign(SimpleNamespace(), plate, [{'position': 'A9', 'label': 'x'}])
