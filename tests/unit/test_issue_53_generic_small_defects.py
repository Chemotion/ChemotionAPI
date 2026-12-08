"""Issue #53: small defects in the generic-element (LabIMotion) code."""
import copy
import json
import os

import pytest

from chemotion_api.labImotion import GenericElementKlass
from chemotion_api.labImotion.items.options import FieldType, SubTableFieldType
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


def test_a_changed_label_part_after_an_editable_part_leaves_the_field_unchanged():
    field = {'type': 'input-group', 'field': 'group', 'label': 'Group', 'sub_fields': [
        {'id': 'b', 'type': 'text', 'value': '12'},
        {'id': 'a', 'type': 'label', 'value': 'Mass'},
    ]}
    before = copy.deepcopy(field)
    with pytest.raises(ValueError, match=r'"Group": part 2 is the fixed label'):
        clean_generic_field(field, ['15', 'Volume'])
    assert field == before


@pytest.mark.parametrize('value', ['Mass', None, {'a': 1}, ['Mass', '15', 'extra']])
def test_an_input_group_value_that_is_not_its_list_of_parts_names_the_field(value):
    field = copy.deepcopy(INPUT_GROUP)
    with pytest.raises(ValueError, match=r'"Group"'):
        clean_generic_field(field, value)
    assert field == INPUT_GROUP


def test_an_unchanged_label_part_without_a_value_is_left_as_stored():
    field = copy.deepcopy(INPUT_GROUP)
    del field['sub_fields'][0]['value']
    clean_generic_field(field, [None, '12'])
    assert field['sub_fields'][0] == {'id': 'a', 'type': 'label'}


# --- 3. decimal of a formula field and of a table formula column ----------------------------

FIXTURE = os.path.join(os.path.dirname(__file__), '..', 'fixtures', 'GenericElement.json')
LAYER = 'aaa'


def _klass(*extra_fields) -> GenericElementKlass:
    with open(FIXTURE) as f:
        data = json.load(f)
    for where in ('properties_template', 'properties_release'):
        layer = data[where]['layers'][LAYER]
        for i, field in enumerate(extra_fields):
            layer['fields'].append({'label': field['field'], 'default': '', 'position': 100 + i,
                                    'required': False, 'sub_fields': [], 'text_sub_fields': [],
                                    **copy.deepcopy(field)})
    return GenericElementKlass(data, None)


def _field(klass, name):
    layer = next(lay for lay in klass.properties.layers if lay.key == LAYER)
    return next(f for f in layer.fields if f.field == name)


def _saved(klass, name):
    layers = klass.to_dict()['properties_template']['layers']
    return next(f for f in layers[LAYER]['fields'] if f['field'] == name)


def _new_layer():
    with open(FIXTURE) as f:
        klass = GenericElementKlass(json.load(f), None)
    return klass.properties.add_new_layer('Extra')


# The designer stores 5 (an int) when a field becomes a formula field, and a string once the
# decimal input is edited.
@pytest.mark.parametrize('stored', [5, '5'])
def test_a_formula_field_reads_its_decimal_as_an_int(stored):
    formula = {'type': 'formula-field', 'field': 'calc', 'formula': '', 'decimal': stored}
    klass = _klass(formula)
    assert _field(klass, 'calc').decimal == 5
    assert _saved(klass, 'calc')['decimal'] == 5


def test_formula_field_and_table_formula_column_take_the_same_decimal():
    layer = _new_layer()
    calc = layer.add_field(FieldType.FORMULA_FIELD, 'calc')
    table = layer.add_field(FieldType.TABLE, 'tab')
    column = table.add_subfield(SubTableFieldType.FORMULA_FIELD, "col")
    for value, expected in ((3, 3), ('4', 4), (0, 0)):
        calc.decimal = value
        column.decimal = calc.decimal
        assert calc.decimal == column.decimal == expected
    assert calc.to_dict()['decimal'] == 0


@pytest.mark.parametrize('value, error', [(-1, ValueError), ('-1', ValueError), ('1.5', ValueError),
                                          ('', ValueError), (1.5, TypeError), (True, TypeError)])
def test_a_formula_field_refuses_a_decimal_that_is_not_a_whole_number(value, error):
    calc = _new_layer().add_field(FieldType.FORMULA_FIELD, 'calc')
    with pytest.raises(error):
        calc.decimal = value


# --- 4. canAdjust of a formula field --------------------------------------------------------

def test_a_new_formula_field_cannot_be_adjusted_as_in_the_designer():
    calc = _new_layer().add_field(FieldType.FORMULA_FIELD, 'calc')
    assert calc.canAdjust is False
    assert calc.to_dict()['canAdjust'] is False


def test_a_formula_field_without_can_adjust_stays_unadjustable_on_save():
    # the designer leaves canAdjust unset until the checkbox is ticked; the element form reads that as false
    klass = _klass({'type': 'formula-field', 'field': 'calc', 'formula': '', 'decimal': 5})
    assert _field(klass, 'calc').canAdjust is False
    assert _saved(klass, 'calc').get('canAdjust', False) is False


@pytest.mark.parametrize('stored', [True, False])
def test_a_stored_can_adjust_is_kept(stored):
    klass = _klass({'type': 'formula-field', 'field': 'calc', 'formula': '', 'decimal': 5, 'canAdjust': stored})
    assert _field(klass, 'calc').canAdjust is stored
    assert _saved(klass, 'calc')['canAdjust'] is stored


# --- found while fixing: a new formula field's decimal ---------------------------------------

def test_a_new_formula_field_has_five_decimal_places_as_in_the_designer():
    calc = _new_layer().add_field(FieldType.FORMULA_FIELD, 'calc')
    assert calc.decimal == 5
    assert calc.to_dict()['decimal'] == 5


# --- found while fixing: the label stored with a condition -----------------------------------

def test_a_condition_is_stored_as_the_designer_stores_it():
    # chem-generic-ui 2.3.2 stores {id, field, layer, value}; the client stored "label": "TEST" as well
    layer = _new_layer()
    source = layer.add_field(FieldType.TEXT, 'Notes')
    target = layer.add_field(FieldType.TEXT, 'Details')
    target.add_condition(source, 'yes')
    stored = target.to_dict()['cond_fields']
    assert len(stored) == 1
    assert set(stored[0]) == {'id', 'field', 'layer', 'value'}
    assert (stored[0]['field'], stored[0]['layer'], stored[0]['value']) == (source.field, layer.key, 'yes')
