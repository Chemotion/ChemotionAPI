"""Issue #53: small defects in the generic-element (LabIMotion) code."""
import copy

import pytest

from chemotion_api.utils import clean_generic_field, parse_generic_field



# --- 1. drag_element ------------------------------------------------------------------------

DRAG = {'type': 'drag_element', 'field': 'link', 'label': 'Linked', 'value': {'el_id': 1, 'el_type': 'sample'}}


def test_drag_element_writes_the_value_it_reads():
    field = copy.deepcopy(DRAG)
    value = parse_generic_field(field)['values']
    assert value == {'value': {'el_id': 1, 'el_type': 'sample'}}
    clean_generic_field(field, {'value': {'el_id': 3, 'el_type': 'sample'}})
    assert field['value'] == {'el_id': 3, 'el_type': 'sample'}


@pytest.mark.parametrize('value', [{'el_id': 3}, 'abc', None, 3])
def test_drag_element_without_its_wrapper_names_the_field(value):
    field = copy.deepcopy(DRAG)
    with pytest.raises(ValueError, match=r'"Linked".*\{"value": \.\.\.\}'):
        clean_generic_field(field, value)
    assert field == DRAG


# --- 2. input-group label part --------------------------------------------------------------

INPUT_GROUP = {'type': 'input-group', 'field': 'group', 'label': 'Group', 'sub_fields': [
    {'id': 'a', 'type': 'label', 'value': 'Mass'},
    {'id': 'b', 'type': 'text', 'value': '12'},
]}


def test_input_group_writes_its_editable_parts():
    field = copy.deepcopy(INPUT_GROUP)
    values = parse_generic_field(field)['values']
    assert values == ['Mass', '12']
    clean_generic_field(field, ['Mass', '15'])
    assert field['sub_fields'] == [{'id': 'a', 'type': 'label', 'value': 'Mass'},
                                   {'id': 'b', 'type': 'text', 'value': '15'}]


def test_input_group_refuses_a_changed_label_part():
    field = copy.deepcopy(INPUT_GROUP)
    with pytest.raises(ValueError, match=r'"Group": part 1 is the fixed label \'Mass\''):
        clean_generic_field(field, ['Volume', '15'])
    assert field['sub_fields'][0] == {'id': 'a', 'type': 'label', 'value': 'Mass'}


def test_an_unchanged_label_part_without_a_value_is_left_as_stored():
    field = copy.deepcopy(INPUT_GROUP)
    del field['sub_fields'][0]['value']
    clean_generic_field(field, [None, '12'])
    assert field['sub_fields'][0] == {'id': 'a', 'type': 'label'}
