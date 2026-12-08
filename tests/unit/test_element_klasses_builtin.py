"""Issue #71: built-in element types do not depend on the server's klasses.json."""
from types import SimpleNamespace
from unittest import mock

from chemotion_api import Instance
from chemotion_api.connection import Connection
from chemotion_api.elements.registry import registered_element_types

# What an ELN 4.0.2 server answered in the issue: no `sample` (and no other built-in) among the klasses.
KLASSES = {'klass': [{'id': 7, 'name': 'wrk', 'label': 'Work', 'is_generic': True},
                     {'id': 8, 'name': 'try', 'label': 'Try', 'is_generic': True}]}


def _instance(body=None):
    con = Connection('http://eln.invalid')
    con.get = lambda url, **kw: SimpleNamespace(  # type: ignore[method-assign]
        status_code=200, text='', url=url, json=lambda: body or KLASSES)
    return Instance(con)


def test_builtin_types_are_present_without_klasses_json_entries():
    classes = _instance().all_element_classes
    for name in registered_element_types():
        label = name.replace('_', ' ').title()           # the ELN's own label (name.titleize)
        assert classes[name]['name'] == name
        assert classes[name]['label'] == label
        assert classes[name]['is_generic'] is False
    assert classes['wrk']['id'] == 7                      # server entries stay untouched
    assert classes['generic_element']['is_generic'] is True


def test_get_sample_resolves_without_a_sample_klass():
    instance = _instance()
    with mock.patch('chemotion_api.ElementSet.load_element', create=True) as load:
        load.return_value = 'sample-object'
        assert instance.get_sample(5) == 'sample-object'
    load.assert_called_once_with(5)


def test_server_klass_entry_wins_over_the_builtin_default():
    body = {'klass': [{'id': 2, 'name': 'sample', 'label': 'Sample', 'is_generic': False}]}
    assert _instance(body).all_element_classes['sample']['id'] == 2
