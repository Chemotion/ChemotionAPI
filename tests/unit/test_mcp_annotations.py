"""Offline tests of the annotation tools (M2.4): schemas, rendering, helpers, and the G8 client change
(comments and references on device descriptions, macromolecule samples and cell lines)."""
import ast
from types import SimpleNamespace

import pytest

from chemotion_api.elements import literature
from chemotion_api.elements.comments import COMMENTABLE_TYPES, SECTIONS, Comment, commentable_type, create_comment, \
    section_value
from chemotion_api.elements.literature import Reference
from chemotion_api.elements.private_notes import NOTEABLE_TYPES, noteable_type
from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments
from chemotion_api.mcp.data import annotations as data
from chemotion_api.mcp.tools.annotations import TOOLS

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '
TYPES = ['sample', 'reaction', 'wellplate', 'screen', 'research_plan', 'device_description',
         'sequence_based_macromolecule_sample', 'cell_line']
DOI = '10.1000/xyz123'

ALL_VALID = [
    ('add_comment', {'type': 'sample', 'id': 1, 'content': 'c'}),
    ('add_comment', {'type': 'cell_line', 'id': 1, 'content': 'c', 'section': 'analyses'}),
    ('add_literature', {'type': 'sample', 'ids': [1, 2], 'doi': DOI}),
    ('add_literature', {'type': 'device_description', 'ids': [1], 'url': 'https://example.org/p', 'litype': 'referTo'}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'update', 'item_id': 4, 'text': 't'}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'resolve', 'item_id': 4}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'delete', 'item_id': 4, 'confirm': True}),
    ('edit_notes', {'type': 'reaction', 'id': 1, 'target': 'citation', 'action': 'set_type', 'item_id': 4,
                    'litype': 'citedRef'}),
    ('edit_notes', {'type': 'reaction', 'id': 1, 'target': 'citation', 'action': 'delete', 'item_id': 4,
                    'confirm': True}),
    ('edit_notes', {'type': 'screen', 'id': 1, 'target': 'private_note', 'action': 'update', 'text': 't'}),
    ('edit_notes', {'type': 'screen', 'id': 1, 'target': 'private_note', 'action': 'delete', 'confirm': True}),
    ('list_labels', {}),
    ('list_labels', {'refresh': True}),
]

INVALID = [
    ('add_comment', {'type': 'sample', 'id': 1}),
    ('add_comment', {'type': 'sample', 'id': 1, 'content': ''}),
    ('add_comment', {'type': 'sample', 'id': 1, 'content': 'x' * 5001}),
    ('add_comment', {'type': 'vessel', 'id': 1, 'content': 'x'}),
    ('add_comment', {'type': 'sample', 'id': 'a', 'content': 'x'}),
    ('add_literature', {'type': 'sample', 'ids': [1]}),
    ('add_literature', {'type': 'sample', 'ids': [1], 'doi': DOI, 'url': 'https://e.org'}),
    ('add_literature', {'type': 'sample', 'ids': [], 'doi': DOI}),
    ('add_literature', {'type': 'sample', 'ids': list(range(1, 52)), 'doi': DOI}),
    ('add_literature', {'type': 'sample', 'ids': [1], 'doi': 'not-a-doi'}),
    ('add_literature', {'type': 'sample', 'ids': [1], 'url': 'http://e.org'}),
    ('add_literature', {'type': 'sample', 'ids': [1], 'url': 'javascript:alert(1)'}),
    ('add_literature', {'type': 'sample', 'ids': [1], 'doi': DOI, 'litype': 'other'}),
    ('add_literature', {'type': 'generic', 'ids': [1], 'doi': DOI}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'delete', 'item_id': 4}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'delete', 'item_id': 4,
                    'confirm': False}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'update', 'item_id': 4}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'update', 'text': 't'}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'set_type', 'item_id': 4,
                    'litype': 'citedRef'}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'citation', 'action': 'resolve', 'item_id': 4}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'citation', 'action': 'set_type', 'item_id': 4}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'citation', 'action': 'update', 'item_id': 4, 'text': 't'}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'private_note', 'action': 'resolve'}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'private_note', 'action': 'update', 'text': 't',
                    'item_id': 2}),
    ('edit_notes', {'type': 'cell_line', 'id': 1, 'target': 'private_note', 'action': 'update', 'text': 't'}),
    ('edit_notes', {'type': 'device_description', 'id': 1, 'target': 'private_note', 'action': 'delete',
                    'confirm': True}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'label', 'action': 'update', 'text': 't'}),
    ('list_labels', {'refresh': 'yes'}),
    ('list_labels', {'all': True}),
]

HOSTILE_ARGS = [
    ('add_comment', {'type': 'sample', 'id': 1, 'content': HOSTILE, 'section': HOSTILE}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'comment', 'action': 'update', 'item_id': 4, 'text': HOSTILE}),
    ('edit_notes', {'type': 'sample', 'id': 1, 'target': 'private_note', 'action': 'update', 'text': HOSTILE}),
]


def test_module_exports_the_m2_4_tools():
    assert [t.name for t in TOOLS] == ['add_comment', 'add_literature', 'edit_notes', 'list_labels']
    assert {t.work_package for t in TOOLS} == {'M2.4'}
    assert {t.name: t.effect for t in TOOLS} == {'add_comment': 'write', 'add_literature': 'write',
                                                 'edit_notes': 'destructive', 'list_labels': 'read'}
    registry = catalog.registry()
    assert all(registry[t.name] is t for t in TOOLS)
    assert all(t.description.strip().endswith('.') and t.input_schema['additionalProperties'] is False for t in TOOLS)


@pytest.mark.parametrize('name, args', ALL_VALID)
def test_valid_arguments_render_conformant_source(name, args):
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert source == catalog.call(name, args)
    header = source.splitlines()[0]
    expected = 'destructive' if args.get('action') == 'delete' else catalog.registry()[name].effect
    expected = 'write' if name == 'edit_notes' and args.get('action') != 'delete' else expected
    assert header.endswith(f'{name} ({expected})')
    assert source.splitlines()[1].startswith('# Effect:') == (expected == 'destructive')


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments_are_rejected(name, args):
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


@pytest.mark.parametrize('name, args', HOSTILE_ARGS)
def test_hostile_strings_stay_inside_literals(name, args):
    source = catalog.call(name, args)
    tree = ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert not any(isinstance(n, ast.Import) for n in tree.body)
    assert 'os' not in {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert any('os.system' in n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    assert [ln for ln in source.splitlines() if ln.startswith('#')] == [source.splitlines()[0]]


def test_snippets_read_as_described():
    lit = catalog.call('add_literature', {'type': 'sample', 'ids': [1, 2], 'doi': DOI, 'litype': 'citedRef'})
    assert lit.splitlines()[2:] == [
        "bibtex = instance.doi_metadata('10.1000/xyz123')['bibtex']",
        'result = []',
        "for record in elements.get_many(instance, [{'type': 'sample', 'id': 1}, {'type': 'sample', 'id': 2}]):",
        "    references = record.add_reference(doi='10.1000/xyz123', bibtex=bibtex, litype='citedRef')",
        "    result += [{'type': record.element_type, 'id': record.id, "
        "'references': [annotations.reference_row(r) for r in references]}]"]
    assert 'bibtex' not in catalog.call('add_literature', {'type': 'sample', 'ids': [1], 'url': 'https://e.org/x'})
    delete = catalog.call('edit_notes', {'type': 'reaction', 'id': 9, 'target': 'citation', 'action': 'delete',
                                         'item_id': 4, 'confirm': True})
    assert delete.splitlines()[1] == ('# Effect: removes citation 4 from reaction 9 (the literature record stays)')
    assert 'record.remove_reference(reference)' in delete
    note = catalog.call('edit_notes', {'type': 'sample', 'id': 3, 'target': 'private_note', 'action': 'delete',
                                       'confirm': True})
    assert note.splitlines()[1] == '# Effect: deletes your private note on sample 3'
    assert 'record.delete_private_note()' in note


# ---- G8: the client accepts the three more types

@pytest.mark.parametrize('kind, ELN', [('device_description', 'DeviceDescription'),
                                       ('sequence_based_macromolecule_sample', 'SequenceBasedMacromoleculeSample'),
                                       ('cell_line', 'CellLine')])
def test_comments_accept_the_new_types(kind, ELN):
    assert commentable_type(kind) == ELN
    assert section_value(kind, None) == f'{kind}_header' or kind == 'cell_line'
    assert section_value('cell_line', None) == 'cell_line_header'
    assert set(SECTIONS[kind]) >= {'header', 'properties', 'analyses'}
    assert all(v.startswith('cell_line_' if kind == 'cell_line' else kind) for v in SECTIONS[kind].values())


def test_comment_sections_match_the_eln():
    assert SECTIONS['device_description'] == {
        'header': 'device_description_header', 'properties': 'device_description_properties',
        'detail': 'device_description_detail', 'analyses': 'device_description_analyses',
        'attachments': 'device_description_attachments', 'maintenance': 'device_description_maintenance'}
    assert SECTIONS['cell_line']['properties'] == 'cell_line_sample_properties'
    assert SECTIONS['sequence_based_macromolecule_sample']['metadata'] == 'sequence_based_macromolecule_sample_metadata'
    with pytest.raises(ValueError, match='no comment section'):
        section_value('cell_line', 'metadata')


class _Res:
    def __init__(self, status, payload=None):
        self.status_code, self._payload, self.text = status, payload, str(payload)
        self.url, self.reason = 'http://eln.test', 'x'

    def json(self):
        return self._payload


class _Session:
    def __init__(self, res):
        self.res, self.calls = res, []

    def post(self, url, **kw):
        self.calls.append(('post', url, kw))
        return self.res

    get = put = delete = post


def test_create_comment_sends_the_server_names():
    session = _Session(_Res(201, {'comment': {'id': 1, 'content': 'c', 'section': 'cell_line_header'}}))
    create_comment(session, 'cell_line', 7, 'c')
    assert session.calls[0][2]['data'] == {'content': 'c', 'commentable_id': 7, 'commentable_type': 'CellLine',
                                           'section': 'cell_line_header'}
    session = _Session(_Res(201, {'comment': {'id': 2}}))
    create_comment(session, 'device_description', 3, 'c', 'maintenance')
    assert session.calls[0][2]['data']['section'] == 'device_description_maintenance'
    assert session.calls[0][2]['data']['commentable_type'] == 'DeviceDescription'


def test_private_notes_stay_on_the_five_types():
    assert set(NOTEABLE_TYPES) == {'sample', 'reaction', 'wellplate', 'screen', 'research_plan'}
    assert set(COMMENTABLE_TYPES) == set(TYPES)
    for kind in ('device_description', 'cell_line', 'sequence_based_macromolecule_sample'):
        with pytest.raises(ValueError, match='not supported'):
            noteable_type(kind)


def test_references_accept_the_new_types():
    assert set(literature.REFERENCEABLE_TYPES) == set(TYPES)
    session = _Session(_Res(200, {'literatures': [{'id': 1, 'literal_id': 5, 'url': 'https://e.org'}]}))
    refs = literature.add_reference(session, 'cell_line', 4, url='https://e.org')
    assert [r.link_id for r in refs] == [5]
    assert session.calls[0][2]['data']['element_type'] == 'cell_line' and session.calls[0][2]['data']['element_id'] == 4
    with pytest.raises(ValueError, match='not supported'):
        literature.load_references(session, 'vessel', 1)


# ---- helpers

class _Record:
    element_type, id = 'sample', 3

    def comments(self):
        return [Comment(None, {'id': 1, 'content': 'a'}), Comment(None, {'id': 2, 'content': 'b', 'section': 's',
                                                                         'status': 'Pending', 'submitter': 'Ada'})]

    def references(self):
        return [Reference(id=10, link_id=5, title='T', doi='10.1/x', litype='citedOwn')]


def test_find_comment_and_reference_and_rows():
    comment = data.find_comment(_Record(), 2)
    assert data.comment_row(comment) == {'id': 2, 'content': 'b', 'section': 's', 'status': 'Pending',
                                         'submitter': 'Ada'}
    with pytest.raises(LookupError, match='no comment 9'):
        data.find_comment(_Record(), 9)
    ref = data.find_reference(_Record(), 5)
    assert data.reference_row(ref) == {'id': 10, 'link_id': 5, 'title': 'T', 'doi': '10.1/x', 'url': None,
                                       'litype': 'citedOwn'}
    with pytest.raises(LookupError, match='link id 10'):
        data.find_reference(_Record(), 10)


def test_labels_are_plain_rows():
    from chemotion_api.user import UserLabel
    seen = []
    instance = SimpleNamespace(get_user_labels=lambda refresh: seen.append(refresh) or [
        UserLabel(id=1, title='t', color='#fff', description=None, access_level=2, user_id=3)])
    assert data.labels(instance, refresh=True) == [{'id': 1, 'title': 't', 'color': '#fff', 'description': None,
                                                    'access_level': 2}]
    assert seen == [True]
