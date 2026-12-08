"""Live checks of the annotation tools (M2.4): each snippet runs against the test ELN."""
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.elements.comments import SECTIONS
from chemotion_api.mcp.catalog import InvalidArguments
from chemotion_api.user import UserLabel


@pytest.fixture()
def ctx(instance_with_collection):
    return instance_with_collection['instance'], instance_with_collection['main_collection']


def _word() -> str:
    return 'mcp-' + uuid.uuid4().hex[:8]


def _make(collection, kind):
    """One saved record of ``kind`` in ``collection``."""
    if kind == 'sample':
        record = collection.new_sample_smiles('C')
    elif kind == 'cell_line':
        record = collection.new_cell_line(_word(), 'ATCC')
        record.properties.update({'amount': 1, 'unit': 'cells', 'passage': 1})
    elif kind == 'sequence_based_macromolecule_sample':
        record = collection.new_sbmm_sample('P69905')
    else:
        record = getattr(collection, f'new_{kind}')()
    record.save()
    return record


KINDS = ['sample', 'reaction', 'wellplate', 'screen', 'research_plan', 'device_description',
         'sequence_based_macromolecule_sample', 'cell_line']


@pytest.mark.parametrize('kind', KINDS)
def test_add_comment_on_every_type(ctx, kind):
    instance, main = ctx
    record = _make(main, kind)
    text = _word()
    comment = run_tool('add_comment', {'type': kind, 'id': record.id, 'content': text}, instance)
    assert comment['content'] == text and comment['status'] == 'Pending'
    assert comment['section'] in (f'{kind}_header', 'cell_line_header')
    stored = record.comments()
    assert [c.id for c in stored] == [comment['id']]
    sectioned = run_tool('add_comment', {'type': kind, 'id': record.id, 'content': 'in properties',
                                         'section': 'properties'}, instance)
    assert sectioned['section'] == SECTIONS[kind]['properties']
    assert len(record.comments()) == 2


def test_add_comment_rejects_bad_input(ctx):
    instance, main = ctx
    sample = _make(main, 'sample')
    with pytest.raises(ValueError, match='section'):
        run_tool('add_comment', {'type': 'sample', 'id': sample.id, 'content': 'x', 'section': 'nope'}, instance)
    for bad in ({'content': ''}, {'content': 'x' * 5001}, {'type': 'vessel'}, {'id': 0}):
        with pytest.raises(InvalidArguments):
            run_tool('add_comment', {'type': 'sample', 'id': sample.id, 'content': 'x'} | bad, instance)


@pytest.mark.parametrize('kind', KINDS)
def test_add_literature_by_url_on_every_type(ctx, kind):
    instance, main = ctx
    record = _make(main, kind)
    url = f'https://example.org/{_word()}'
    out = run_tool('add_literature', {'type': kind, 'ids': [record.id], 'url': url, 'litype': 'citedRef'}, instance)
    assert out[0]['type'] == kind and out[0]['id'] == record.id
    (ref,) = out[0]['references']
    assert ref['url'] == url and ref['litype'] == 'citedRef' and ref['link_id']
    assert [r.url for r in record.references()] == [url]


def test_add_literature_on_many_and_by_doi(ctx):
    instance, main = ctx
    samples = [_make(main, 'sample') for _ in range(3)]
    url = f'https://example.org/{_word()}'
    out = run_tool('add_literature', {'type': 'sample', 'ids': [s.id for s in samples], 'url': url}, instance)
    assert [o['id'] for o in out] == [s.id for s in samples]
    assert all(o['references'][0]['litype'] == 'citedOwn' for o in out)
    assert out[0]['references'][0]['id'] == out[1]['references'][0]['id']  # one literature record, shared

    doi = '10.1021/ja01234a567'
    try:
        instance.doi_metadata(doi)
    except Exception as error:  # doi.org is reached through the ELN
        pytest.skip(f'the ELN cannot look DOIs up here: {error}')
    cited = run_tool('add_literature', {'type': 'sample', 'ids': [samples[0].id], 'doi': doi}, instance)
    assert doi in [r['doi'] for r in cited[0]['references']]
    for bad in ({'doi': doi, 'url': url}, {}, {'doi': 'x'}, {'url': 'http://insecure.example'},
                {'url': url, 'ids': list(range(1, 52))}, {'url': url, 'litype': 'other'}):
        with pytest.raises(InvalidArguments):
            run_tool('add_literature', {'type': 'sample', 'ids': [1]} | bad, instance)


def test_edit_notes_comments(ctx):
    instance, main = ctx
    sample = _make(main, 'sample')
    comment = run_tool('add_comment', {'type': 'sample', 'id': sample.id, 'content': 'first'}, instance)
    base = {'type': 'sample', 'id': sample.id, 'target': 'comment', 'item_id': comment['id']}
    changed = run_tool('edit_notes', base | {'action': 'update', 'text': 'second'}, instance)
    assert changed['content'] == 'second' and sample.comments()[0].content == 'second'
    resolved = run_tool('edit_notes', base | {'action': 'resolve'}, instance)
    assert resolved['status'] == 'Resolved' and sample.comments()[0].is_resolved
    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('edit_notes', base | {'action': 'delete'}, instance)
    assert len(sample.comments()) == 1
    gone = run_tool('edit_notes', base | {'action': 'delete', 'confirm': True}, instance)
    assert gone == {'target': 'comment', 'action': 'delete', 'item_id': comment['id']}
    assert sample.comments() == []
    with pytest.raises(LookupError, match='no comment'):
        run_tool('edit_notes', base | {'action': 'resolve'}, instance)
    for bad in ({'action': 'set_type', 'litype': 'citedRef'}, {'action': 'update'}, {'action': 'resolve', 'item_id': None}):
        with pytest.raises(InvalidArguments):
            run_tool('edit_notes', base | bad, instance)


def test_edit_notes_citations(ctx):
    instance, main = ctx
    reaction = _make(main, 'reaction')
    url = f'https://example.org/{_word()}'
    link = run_tool('add_literature', {'type': 'reaction', 'ids': [reaction.id], 'url': url}, instance)[0][
        'references'][0]['link_id']
    base = {'type': 'reaction', 'id': reaction.id, 'target': 'citation', 'item_id': link}
    retyped = run_tool('edit_notes', base | {'action': 'set_type', 'litype': 'referTo'}, instance)
    assert [r['litype'] for r in retyped] == ['referTo'] and reaction.references()[0].litype == 'referTo'
    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('edit_notes', base | {'action': 'delete'}, instance)
    run_tool('edit_notes', base | {'action': 'delete', 'confirm': True}, instance)
    assert reaction.references() == []
    with pytest.raises(LookupError, match='no citation'):
        run_tool('edit_notes', base | {'action': 'set_type', 'litype': 'citedOwn'}, instance)
    with pytest.raises(InvalidArguments):
        run_tool('edit_notes', base | {'action': 'set_type'}, instance)
    with pytest.raises(InvalidArguments):
        run_tool('edit_notes', base | {'action': 'update', 'text': 'x'}, instance)


@pytest.mark.parametrize('kind', ['sample', 'reaction', 'wellplate', 'screen', 'research_plan'])
def test_edit_notes_private_note(ctx, kind):
    instance, main = ctx
    record = _make(main, kind)
    base = {'type': kind, 'id': record.id, 'target': 'private_note'}
    first = run_tool('edit_notes', base | {'action': 'update', 'text': 'note one'}, instance)
    assert first == {'target': 'private_note', 'action': 'update', 'text': 'note one'}
    run_tool('edit_notes', base | {'action': 'update', 'text': 'note two'}, instance)
    assert record.private_note() == 'note two'
    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('edit_notes', base | {'action': 'delete'}, instance)
    assert run_tool('edit_notes', base | {'action': 'delete', 'confirm': True}, instance)['deleted'] is True
    assert record.private_note() is None
    assert run_tool('edit_notes', base | {'action': 'delete', 'confirm': True}, instance)['deleted'] is False


def test_edit_notes_private_note_types_and_items(ctx):
    instance, main = ctx
    device = _make(main, 'device_description')
    for bad in ({'type': 'device_description', 'id': device.id}, {'item_id': 4}):
        with pytest.raises(InvalidArguments):
            run_tool('edit_notes', {'type': 'sample', 'id': 1, 'target': 'private_note', 'action': 'update',
                                    'text': 'x'} | bad, instance)


def test_list_labels(ctx):
    instance, _ = ctx
    title = _word()
    saved = instance.save_user_label(UserLabel(title=title, color='#00ff00', description='mcp test', access_level=0))
    labels = run_tool('list_labels', {'refresh': True}, instance)
    mine = next(label for label in labels if label['title'] == title)
    assert mine['color'] == '#00ff00' and mine['description'] == 'mcp test' and mine['access_level'] == 0
    assert mine['id'] == saved.id and set(mine) == {'id', 'title', 'color', 'description', 'access_level'}
    assert run_tool('list_labels', {}, instance)
    with pytest.raises(InvalidArguments):
        run_tool('list_labels', {'refresh': 'yes'}, instance)
