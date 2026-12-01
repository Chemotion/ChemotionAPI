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
