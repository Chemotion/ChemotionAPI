"""Issue #71: a built-in element type works even when the server's element type list omits it.

`/api/v1/generic_elements/klasses.json` (LabIMotion 2.3.4, `klass_list`) lists the *active* rows of
the `element_klasses` table. The built-in types are rows there too, seeded by ELN migrations
(`GenericElementsInit` for `API::ELEMENTS`). A server whose `sample` row is deactivated or missing
lists no `sample`, while `/api/v1/samples` still works; `get_sample` raised
`The server has no element type "sample"`.
"""
from types import SimpleNamespace

import pytest

import chemotion_api as pkg
from chemotion_api import collection as collection_mod
from chemotion_api.collection import AbstractCollection
from chemotion_api.element_manager import ElementManager
from chemotion_api.elements.registry import registered_element_types


def _klass(name, label, is_generic, id_):
    return {'id': id_, 'name': name, 'label': label, 'is_generic': is_generic, 'is_active': True,
            'klass_prefix': '' if not is_generic else 'T', 'icon_name': f'icon-{name}'}


#: The list from the issue: every built-in type but `sample`, plus generic types.
WITHOUT_SAMPLE = [
    _klass('reaction', 'Reaction', False, 3), _klass('wellplate', 'Wellplate', False, 4),
    _klass('screen', 'Screen', False, 5), _klass('cell_line', 'Cell Line', False, 1),
    _klass('research_plan', 'Research Plan', False, 6),
    _klass('device_description', 'Device Description', False, 10),
    _klass('sequence_based_macromolecule_sample', 'Sequence Based Macromolecule Sample', False, 11),
    _klass('wrk', 'Workflow', True, 8), _klass('try', 'Tryout', True, 9),
]
#: A server that lists `sample`, as the seeded test ELN does.
WITH_SAMPLE = [_klass('sample', 'Sample', False, 2)] + WITHOUT_SAMPLE


class _Response:
    def __init__(self, klasses):
        self.status_code = 200
        self._klasses = klasses

    def json(self):
        return {'klass': [dict(k) for k in self._klasses]}


def _manager(klasses):
    requests = []

    def get(url, **kwargs):
        requests.append(url)
        if url != '/api/v1/generic_elements/klasses.json':
            raise AssertionError(f'unexpected request {url}')
        return _Response(klasses)
    manager = ElementManager(SimpleNamespace(get=get))
    return manager, requests


class _ElementSet:
    """Stands in for ElementSet: records the type it was built for, loads nothing from a server."""
    built: list = []

    def __init__(self, session, element_type, *args, **kwargs):
        self.element_type = element_type
        _ElementSet.built.append(element_type)

    def load_element(self, id_):
        return ('loaded', self.element_type['name'], id_)

    def load_elements(self, *args, **kwargs):
        pass


@pytest.fixture
def element_set(monkeypatch):
    _ElementSet.built = []
    monkeypatch.setattr(pkg, 'ElementSet', _ElementSet)
    monkeypatch.setattr(collection_mod, 'ElementSet', _ElementSet)
    return _ElementSet


def _instance(klasses):
    inst = pkg.Instance.__new__(pkg.Instance)
    inst._con = None
    inst.element_manager, _ = _manager(klasses)
    return inst


def _collection(klasses):
    collection = AbstractCollection.__new__(AbstractCollection)
    collection.id = 7
    root = SimpleNamespace(_element_manager=_manager(klasses)[0], _session=None)
    collection.get_root = lambda: root
    return collection


# --- the element type list ------------------------------------------------------------------

def test_a_builtin_type_the_server_omits_is_added_as_built_in():
    classes = _manager(WITHOUT_SAMPLE)[0].all_classes
    assert classes['sample'] == {'name': 'sample', 'label': 'Sample', 'desc': 'ELN Sample',
                                 'icon_name': 'icon-sample', 'klass_prefix': '', 'is_generic': False}


def test_every_builtin_type_the_client_models_is_present():
    classes = _manager([])[0].all_classes
    for name in registered_element_types():
        assert classes[name]['is_generic'] is False, name
    assert classes['research_plan']['label'] == 'Research Plan'
    assert classes['sequence_based_macromolecule_sample']['label'] == 'Sequence Based Macromolecule Sample'


def test_the_servers_entries_come_first_and_generic_element_last():
    names = list(_manager(WITHOUT_SAMPLE)[0].all_classes)
    assert names[:len(WITHOUT_SAMPLE)] == [k['name'] for k in WITHOUT_SAMPLE]
    assert names[len(WITHOUT_SAMPLE):] == ['sample', 'generic_element']


def test_a_server_that_lists_every_builtin_type_is_used_as_it_is():
    classes = _manager(WITH_SAMPLE)[0].all_classes
    assert list(classes) == [k['name'] for k in WITH_SAMPLE] + ['generic_element']
    assert classes['sample'] == WITH_SAMPLE[0]          # the server's entry, with its id
    assert classes['try'] == WITHOUT_SAMPLE[-1]


def test_an_added_builtin_type_needs_no_revision_request():
    manager, requests = _manager(WITHOUT_SAMPLE[:-2])   # built-ins only, no generic type
    assert manager.all_version_of_generic_class['sample'] == {None}
    assert requests == ['/api/v1/generic_elements/klasses.json']


# --- loading built-in elements --------------------------------------------------------------

@pytest.mark.parametrize('klasses', [WITHOUT_SAMPLE, WITH_SAMPLE, []])
def test_get_sample_works_whatever_the_server_lists(element_set, klasses):
    assert _instance(klasses).get_sample(5) == ('loaded', 'sample', 5)
    assert element_set.built[-1]['is_generic'] is False


@pytest.mark.parametrize('accessor, name', [
    ('get_reaction', 'reaction'), ('get_wellplate', 'wellplate'), ('get_screen', 'screen'),
    ('get_research_plan', 'research_plan'), ('get_sbmm_sample', 'sequence_based_macromolecule_sample'),
    ('get_cell_line', 'cell_line'), ('get_device_description', 'device_description'),
])
def test_other_builtin_accessors_work_on_an_empty_list(element_set, accessor, name):
    assert getattr(_instance([]), accessor)(5) == ('loaded', name, 5)


@pytest.mark.parametrize('klasses', [WITHOUT_SAMPLE, WITH_SAMPLE])
def test_a_collection_lists_samples_whatever_the_server_lists(element_set, klasses):
    elements = _collection(klasses).get_samples()
    assert elements.element_type['name'] == 'sample'
    assert elements.element_type['is_generic'] is False


# --- generic types are looked up as before --------------------------------------------------

@pytest.mark.parametrize('klasses', [WITHOUT_SAMPLE, WITH_SAMPLE])
def test_a_generic_type_is_found_by_name_and_label(monkeypatch, klasses):
    element = type('G', (), {'klass_name': 'try'})()
    monkeypatch.setattr(pkg, 'ElementSet', type('ES', (), {'__init__': lambda s, *a: None,
                                                          'load_element': lambda s, _id: element}))
    inst = _instance(klasses)
    assert inst.get_generic_by_name('try', 1) is element
    assert inst.get_generic_by_label('Tryout', 1) is element


@pytest.mark.parametrize('klasses', [WITHOUT_SAMPLE, WITH_SAMPLE])
def test_a_builtin_name_or_label_is_refused_as_a_generic_type(klasses):
    """As on a server that lists `sample`: refused with the accessor to use, not "not found"."""
    inst = _instance(klasses)
    with pytest.raises(ValueError, match=r'built-in element type.*Instance\.get_sample\(\)'):
        inst.get_generic_by_name('sample', 1)
    with pytest.raises(ValueError, match=r'built-in element type.*Instance\.get_sample\(\)'):
        inst.get_generic_by_label('Sample', 1)


def test_an_unknown_generic_type_is_still_not_found():
    inst = _instance(WITHOUT_SAMPLE)
    with pytest.raises(ValueError, match='Could not find a generic element under the name'):
        inst.get_generic_by_name('nope', 1)
    with pytest.raises(ValueError, match='Could not find a generic element with the label'):
        inst.get_generic_by_label('Nope', 1)


def test_a_generic_type_labelled_like_an_omitted_builtin_one_is_found_by_label(monkeypatch, element_set):
    """The added built-in entry comes after the server's: a generic type of the same label wins,
    in the collection's label lookup too."""
    generic = _klass('smp', 'Sample', True, 40)
    element = type('G', (), {'klass_name': 'smp'})()
    monkeypatch.setattr(pkg, 'ElementSet', type('ES', (), {'__init__': lambda s, *a: None,
                                                          'load_element': lambda s, _id: element}))
    assert _instance(WITHOUT_SAMPLE + [generic]).get_generic_by_label('Sample', 1) is element
    assert _collection(WITHOUT_SAMPLE + [generic]).get_generics_by_label('Sample').element_type['name'] == 'smp'
