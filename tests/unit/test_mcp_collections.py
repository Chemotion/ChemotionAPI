"""Offline tests of the collection tools (M2.1): schemas, rendering, helpers, and the client additions
they need (``Collection.graph``, ``check_selection_rights``, ``split_cell_lines``)."""
import ast
import json
from types import SimpleNamespace

import pytest

from chemotion_api.collection import Collection, RootCollection
from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments
from chemotion_api.mcp.data import collections as data
from chemotion_api.mcp.tools.collections import TOOLS

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '

VALID = {
    'list_collections': {'include_shared': False, 'max_depth': 3},
    'get_collection': {'id': 5, 'parts': ['sharing', 'counts']},
    'get_collection_graph': {'collection_id': 5},
    'create_collection': {'label': 'New one', 'parent': {'path': '/Projects'}},
    'update_collection': {'id': 5, 'label': 'Renamed'},
    'check_selection_rights': {'collection_id': 5, 'elements': [{'type': 'sample', 'id': 1},
                                                                 {'type': 'wellplate', 'id': 2}]},
    'add_elements_to_collection': {'destination_collection_id': 6, 'source_collection_id': 5,
                                   'elements': [{'type': 'sample', 'id': 1}, {'type': 'wrk', 'id': 2}]},
    'organize': {'action': 'add', 'collection_id': 5, 'type': 'sample', 'ids': [1, 2]},
}
# the snippet of these needs `generic` spelled out: a generic element is {'type': 'generic', 'generic_name': ...}
VALID['add_elements_to_collection']['elements'][1] = {'type': 'generic', 'id': 2, 'generic_name': 'wrk'}

#: args that put a hostile string into one string argument, per tool
HOSTILE_ARGS = {
    'get_collection': {'path': HOSTILE},
    'create_collection': {'label': HOSTILE.replace('/', '_'), 'parent': {'path': HOSTILE}},
    'update_collection': {'id': 5, 'metadata': {HOSTILE: HOSTILE}},
    'organize': {'action': 'add', 'collection_id': 5, 'type': 'generic', 'ids': [1], 'generic_name': 'wrk'},
}

ALL_VALID = [
    *VALID.items(),
    ('update_collection', {'id': 5, 'move_to': None}),
    ('update_collection', {'id': 5, 'move_to': {'id': 7}}),
    ('update_collection', {'id': 5, 'move_to': {'path': '/A/B'}}),
    ('update_collection', {'id': 5, 'position': 2}),
    ('update_collection', {'id': 5, 'metadata': {'title': 't'}}),
    ('create_collection', {'label': 'x'}),
    ('create_collection', {'label': 'x', 'parent': None, 'allow_existing': True}),
    ('create_collection', {'label': 'x', 'parent': {'id': 3}}),
    ('get_collection', {'path': '/A'}),
    ('organize', {'action': 'remove', 'collection_id': 5, 'type': 'reaction', 'ids': [3], 'confirm': True}),
]

INVALID = [
    ('list_collections', {'max_depth': 0}),
    ('list_collections', {'max_depth': 21}),
    ('list_collections', {'extra': 1}),
    ('get_collection', {}),
    ('get_collection', {'id': 1, 'path': '/A'}),
    ('get_collection', {'id': 1, 'parts': ['nope']}),
    ('get_collection', {'id': 1, 'parts': ['counts', 'counts']}),
    ('get_collection_graph', {'collection_id': 0}),
    ('get_collection_graph', {'collection_id': '5'}),
    ('create_collection', {}),
    ('create_collection', {'label': ''}),
    ('create_collection', {'label': 'a/b'}),
    ('create_collection', {'label': 'x', 'parent': {}}),
    ('create_collection', {'label': 'x', 'parent': {'id': 1, 'path': '/A'}}),
    ('update_collection', {'id': 5}),
    ('update_collection', {'id': 5, 'label': 'a', 'position': 1}),
    ('update_collection', {'id': 5, 'position': 0}),
    ('update_collection', {'id': 5, 'metadata': {}}),
    ('check_selection_rights', {'collection_id': 5, 'elements': []}),
    ('check_selection_rights', {'collection_id': 5, 'elements': [{'type': 'vessel', 'id': 1}]}),
    ('check_selection_rights', {'collection_id': 5, 'elements': [{'type': 'generic', 'id': 1}]}),
    ('check_selection_rights', {'collection_id': 5, 'elements': [{'type': 'sample', 'id': 1}] * 101}),
    ('add_elements_to_collection', {'elements': [{'type': 'sample', 'id': 1}]}),
    ('add_elements_to_collection', {'destination_collection_id': 1, 'elements': [{'type': 'sample', 'id': -1}]}),
    ('organize', {'action': 'remove', 'collection_id': 5, 'type': 'sample', 'ids': [1]}),
    ('organize', {'action': 'remove', 'collection_id': 5, 'type': 'sample', 'ids': [1], 'confirm': False}),
    ('organize', {'action': 'remove', 'collection_id': 5, 'type': 'sample', 'ids': [1], 'confirm': True,
                  'source_collection_id': 2}),
    ('organize', {'action': 'add', 'collection_id': 5, 'type': 'sample', 'ids': []}),
    ('organize', {'action': 'add', 'collection_id': 5, 'type': 'sample', 'ids': [1] * 2}),
    ('organize', {'action': 'add', 'collection_id': 5, 'type': 'generic', 'ids': [1]}),
    ('organize', {'action': 'move', 'collection_id': 5, 'type': 'sample', 'ids': [1]}),
    ('organize', {'action': 'add', 'collection_id': 5, 'type': 'vessel', 'ids': [1]}),
]


def test_module_exports_the_m2_1_tools():
    assert [t.name for t in TOOLS] == ['list_collections', 'get_collection', 'get_collection_graph',
                                       'create_collection', 'update_collection', 'check_selection_rights',
                                       'add_elements_to_collection', 'organize']
    assert {t.work_package for t in TOOLS} == {'M2.1'}
    assert {t.name: t.effect for t in TOOLS}['organize'] == 'destructive'
    registry = catalog.registry()
    assert all(registry[t.name] is t for t in TOOLS)


@pytest.mark.parametrize('name, args', ALL_VALID)
def test_valid_arguments_render_conformant_source(name, args):
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert source == catalog.call(name, args)  # deterministic
    assert source.splitlines()[0].startswith('# chemotion_api ') and f' {name} (' in source.splitlines()[0]


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments_are_rejected(name, args):
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


@pytest.mark.parametrize('name, args', list(HOSTILE_ARGS.items()))
def test_hostile_strings_stay_inside_literals(name, args):
    # build the benign twin with the same shape, then compare statement structure
    source = catalog.call(name, args)
    tree = ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    imports = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert all((n.module or '').startswith('chemotion_api') for n in imports)
    assert 'import os' not in {ast.unparse(n) for n in imports}
    assert not any(isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and
                   getattr(n.value.func, 'attr', '') == 'system' for n in ast.walk(tree))
    constants = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert any('os.system' in c for c in constants) or 'os.system' not in json.dumps(args)
    assert 'os.system' not in ' '.join(n.id for n in ast.walk(tree) if isinstance(n, ast.Name))
    for line in source.splitlines():  # a comment line may only be the header or the effect line
        if line.startswith('#'):
            assert line.startswith(('# chemotion_api', '# Effect:'))


def test_snippets_read_as_described():
    assert catalog.call('create_collection', {'label': 'L'}).splitlines()[1:] == [
        'from chemotion_api.mcp.data import collections',
        'root = instance.get_root_collection()',
        'parent = root',
        'before = collections.ids(root)',
        "parent.add_collection('L')",
        'root.save()',
        "new = collections.created_since(root, before, 'L', parent.id)",
        "result = {'id': new.id, 'path': new.get_path()}"]
    remove = catalog.call('organize', {'action': 'remove', 'collection_id': 5, 'type': 'sample', 'ids': [1, 2],
                                       'confirm': True})
    lines = remove.splitlines()
    assert lines[0].endswith('organize (destructive)') and lines[1].startswith('# Effect: removes 2 sample record(s)')
    assert 'collection 5' in lines[1] and 'not deleted' in lines[1]
    assert 'collection.remove_elements(*records)' in remove and 'allow_all=False' in remove
    add = catalog.call('organize', {'action': 'add', 'collection_id': 5, 'type': 'sample', 'ids': [1]})
    assert add.splitlines()[0].endswith('organize (write)') and '# Effect' not in add
    assert 'source.assign_elements(destination, *records)' in add and 'source = root' in add
    move = catalog.call('update_collection', {'id': 5, 'move_to': None})
    assert 'collections.move(collection, destination)' in move and 'destination = root' in move


def test_effect_classes_follow_the_contract():
    effects = {t.name: t.effect for t in TOOLS}
    assert effects == {'list_collections': 'read', 'get_collection': 'read', 'get_collection_graph': 'read',
                       'create_collection': 'write', 'update_collection': 'write',
                       'check_selection_rights': 'read', 'add_elements_to_collection': 'write',
                       'organize': 'destructive'}
    for tool in TOOLS:
        assert tool.description.strip().endswith('.') and tool.input_schema['additionalProperties'] is False


# ---- the helpers behind the snippets

def _tree():
    root = RootCollection(SimpleNamespace())
    root._id = 1
    root._set_children([
        {'id': 2, 'label': 'A', 'is_locked': False, 'children': [{'id': 3, 'label': 'A1'}, {'id': 4, 'label': 'A2'}]},
        {'id': 5, 'label': 'B', 'is_locked': True},
    ])
    root._sync_root = None
    return root


class _Instance:
    def __init__(self, root):
        self.root = root

    def get_root_collection(self, reload=True):
        return self.root


def test_find_by_id_path_and_all():
    root = _tree()
    assert data.find(root, id=3).label == 'A1'
    assert data.find(root, path='/A/A2').id == 4
    assert data.find(root, id=1) is root
    with pytest.raises(LookupError, match='All'):
        data.find(root, id=1, allow_all=False)
    with pytest.raises(LookupError, match='No collection'):
        root._sync_root = SimpleNamespace(find=lambda **kw: [])
        data.find(root, id=99)
    with pytest.raises(ValueError, match='exactly one'):
        data.find(root)


def test_find_falls_back_to_shared_collections():
    root = _tree()
    shared = Collection({'id': 9, 'label': 'Shared', 'permission_level': 1, 'owner': 'Ada'})
    shared.is_sync = True
    root._sync_root = SimpleNamespace(find=lambda **kw: [shared] if kw['id'] == 9 else [])
    assert data.find(root, id=9) is shared
    with pytest.raises(LookupError, match='shared with you'):
        data.find_own(root, id=9)


def test_find_own_refuses_locked_when_editable():
    root = _tree()
    assert data.find_own(root, id=5).label == 'B'
    with pytest.raises(LookupError, match='locked'):
        data.find_own(root, id=5, editable=True)


def test_collection_row_and_listing():
    root = _tree()
    row = data.collection_row(root.get_collection('/A/A1'))
    assert row['path'] == '/A/A1' and row['depth'] == 2 and row['shared_with_me'] is False
    shared = Collection({'id': 9, 'label': 'Shared', 'permission_level': 3, 'owner': 'Ada'})
    shared.is_sync = True
    root._sync_root = SimpleNamespace(walk=lambda **kw: iter([shared]))
    rows = data.list_collections(_Instance(root), include_shared=True, max_depth=None)
    assert [r['id'] for r in rows] == [2, 3, 4, 5, 9]
    assert rows[-1]['shared_with_me'] and rows[-1]['permission_level'] == 3 and rows[-1]['owner'] == 'Ada'
    assert [r['id'] for r in data.list_collections(_Instance(root), include_shared=False, max_depth=1)] == [2, 5]


def test_place_and_check_not_inside():
    root = _tree()
    a2 = root.get_collection('/A/A2')
    data.place(a2, 1)
    assert [c.label for c in root.get_collection('/A').children] == ['A2', 'A1']
    data.place(a2, 99)
    assert [c.label for c in root.get_collection('/A').children] == ['A1', 'A2']
    with pytest.raises(ValueError, match='into itself'):
        data.check_not_inside(root.get_collection('/A'), a2)
    with pytest.raises(ValueError, match='into itself'):
        data.check_not_inside(a2, a2)
    data.check_not_inside(a2, root)
    data.check_not_inside(a2, root.get_collection('/B'))


def test_place_does_not_count_locked_siblings():
    root = RootCollection(SimpleNamespace())
    root._id = 1
    root._set_children([{'id': 5, 'label': 'L', 'is_locked': True}, {'id': 2, 'label': 'A', 'is_locked': False},
                        {'id': 6, 'label': 'C', 'is_locked': False}])
    data.place(root.find(id=6)[0], 1)
    assert [c.label for c in root.children] == ['L', 'C', 'A']
    data.place(root.find(id=6)[0], 2)
    assert [c.label for c in root.children] == ['L', 'A', 'C']


def test_move_and_get_or_create_child_go_by_object_not_by_path():
    root = RootCollection(SimpleNamespace())
    root._id = 1
    root._set_children([{'id': 2, 'label': 'A', 'children': [{'id': 3, 'label': 'X'}]},
                        {'id': 6, 'label': 'A', 'children': [{'id': 7, 'label': 'X'}]},
                        {'id': 8, 'label': 'D'}])
    second_x = root.find(id=7)[0]
    data.move(second_x, root.find(id=8)[0])
    assert [c.id for c in root.find(id=6)[0].children] == []
    assert [c.id for c in root.find(id=2)[0].children] == [3]
    assert [c.id for c in root.find(id=8)[0].children] == [7] and second_x.parent is root.find(id=8)[0]
    with pytest.raises(ValueError, match='into itself'):
        data.move(root.find(id=8)[0], second_x)
    root = RootCollection(SimpleNamespace())
    root._id = 1
    root._set_children([{'id': 2, 'label': 'A', 'children': [{'id': 3, 'label': 'X'}]},
                        {'id': 6, 'label': 'A', 'children': [{'id': 7, 'label': 'X'}]}])
    assert data.get_or_create_child(root, root.find(id=6)[0], 'X').id == 7


def test_created_since_finds_the_one_new_collection():
    root = _tree()
    before = data.ids(root)
    assert before == {2, 3, 4, 5}
    root._set_children([{'id': 2, 'label': 'A'}, {'id': 5, 'label': 'B'}, {'id': 8, 'label': 'N'}])
    assert data.created_since(root, {2, 5}).id == 8
    with pytest.raises(LookupError, match='found 3'):
        data.created_since(root, set())
    with pytest.raises(LookupError, match='found 0'):
        data.created_since(root, {2, 5, 8})
    # another session's new collection at the same time is told apart by label and parent
    root._set_children([{'id': 2, 'label': 'A'}, {'id': 8, 'label': 'N'}, {'id': 9, 'label': 'Other'}])
    assert data.created_since(root, {2}, 'N', root.id).id == 8
    with pytest.raises(LookupError, match='found 0'):
        data.created_since(root, {2}, 'N', 4242)


# ---- client additions G2, G3, G9

class _Res:
    def __init__(self, status, payload=None, text=''):
        self.status_code, self._payload, self.text = status, payload, text or json.dumps(payload)
        self.content = b'x'
        self.url, self.reason = 'http://eln.test', 'x'

    def json(self):
        return self._payload


class _Session:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def _next(self, method, url, **kw):
        self.calls.append((method, url, kw))
        return self.responses.pop(0)

    def get(self, url, **kw): return self._next('get', url, **kw)
    def post(self, url, **kw): return self._next('post', url, **kw)


def _col(session, col_id=7):
    col = Collection.__new__(Collection)
    col._id, col.label = col_id, 'C'
    root = SimpleNamespace(_session=session, _element_manager=SimpleNamespace(all_classes={}))
    col.get_root = lambda: root
    return col


GRAPH = {'samples': [{'id': 1, 'ancestry': None, 'molecule_id': 2, 'name': 'n', 'short_label': 'A-1',
                      'sample_svg_file': 'x.svg'}],
         'reactions': [{'id': 3, 'name': 'r', 'short_label': 'A-R1', 'starting_material_ids': [1],
                        'reactant_ids': [], 'product_ids': [], 'created_at': 't', 'updated_at': 't',
                        'reaction_svg_file': 'r.svg'}],
         'molecules': [{'id': 2, 'cano_smiles': 'C', 'inchikey': 'K', 'iupac_name': 'methane'}]}


def test_graph_returns_the_three_lists():
    session = _Session(_Res(200, GRAPH))
    assert _col(session).graph() == GRAPH
    assert session.calls == [('get', '/api/v1/explorer', {'params': {'collection_id': 7}})]


def test_graph_tolerates_missing_keys():
    assert _col(_Session(_Res(200, {'samples': None}))).graph() == {'samples': [], 'reactions': [], 'molecules': []}


def test_graph_explains_a_404():
    with pytest.raises(ConnectionError, match='sample explorer'):
        _col(_Session(_Res(404, {'error': 'Not Found'}))).graph()


def test_graph_other_errors_are_request_errors():
    with pytest.raises(ConnectionError):
        _col(_Session(_Res(500, None, 'boom'))).graph()


def _element(kind, element_id):
    return SimpleNamespace(element_type=kind, id=element_id, is_new=False)


RIGHTS = {'deletion_allowed': True, 'sharing_allowed': False, 'remove_allowed': True, 'update_allowed': False,
          'is_top_secret': True, 'extra': 1}


def test_check_selection_rights_sends_only_the_given_ids():
    session = _Session(_Res(200, RIGHTS))
    out = _col(session).check_selection_rights(_element('sample', 1), _element('sample', 2), _element('wellplate', 3))
    assert out == {k: v for k, v in RIGHTS.items() if k != 'extra'}
    (method, url, kw), = session.calls
    assert (method, url) == ('post', '/api/v1/permissions/status')
    assert kw['data'] == {'currentCollection': {'id': 7},
                          'sample': {'checkedAll': False, 'checkedIds': [1, 2]},
                          'wellplate': {'checkedAll': False, 'checkedIds': [3]}}


@pytest.mark.parametrize('status', [401, 403, 404])
def test_check_selection_rights_inaccessible_collection(status):
    with pytest.raises(PermissionError):
        _col(_Session(_Res(status, {}))).check_selection_rights(_element('sample', 1))


def test_check_selection_rights_refuses_before_sending():
    session = _Session()
    col = _col(session)
    with pytest.raises(ValueError, match='No elements'):
        col.check_selection_rights()
    with pytest.raises(ValueError, match='not been saved'):
        col.check_selection_rights(SimpleNamespace(element_type='sample', id=None, is_new=True))
    with pytest.raises(ValueError, match='not of'):
        col.check_selection_rights(_element('vessel', 1))
    assert session.calls == []


class _Loader:
    def __init__(self):
        self.loaded = []

    def load_element(self, element_id):
        self.loaded.append(element_id)
        return SimpleNamespace(id=element_id)


def test_split_cell_lines_posts_each_and_loads_the_new_ones(monkeypatch):
    session = _Session(_Res(201, {'id': 11}), _Res(201, {'id': 12}))
    col = _col(session)
    loader = _Loader()
    monkeypatch.setattr(Collection, '_load_found', lambda self, kind, ids: [loader.load_element(i) for i in ids])
    out = col.split_cell_lines(_element('cell_line', 1), _element('cell_line', 2))
    assert [o.id for o in out] == [11, 12]
    assert [(c[1], c[2]['data']) for c in session.calls] == [
        ('/api/v1/cell_lines/split', {'id': 1, 'collection_id': 7}),
        ('/api/v1/cell_lines/split', {'id': 2, 'collection_id': 7})]


def test_split_cell_lines_errors():
    col = _col(_Session(_Res(403, {})))
    with pytest.raises(PermissionError):
        col.split_cell_lines(_element('cell_line', 1))
    with pytest.raises(ConnectionError):
        _col(_Session(_Res(201, {}))).split_cell_lines(_element('cell_line', 1))
    session = _Session()
    for bad in ((), (_element('sample', 1),), (SimpleNamespace(element_type='cell_line', id=None, is_new=True),)):
        with pytest.raises(ValueError, match='saved cell line'):
            _col(session).split_cell_lines(*bad)
    assert session.calls == []
