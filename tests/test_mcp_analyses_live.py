"""Live checks of the analysis and file tools (M4.1): each snippet runs against the test ELN."""
import os
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments

SAMPLE_FILES = os.path.join(os.path.dirname(__file__), 'test_config', 'sample_files')
PNG = os.path.join(SAMPLE_FILES, 'kadi.png')


@pytest.fixture()
def ctx(instance_with_collection):
    return instance_with_collection['instance'], instance_with_collection['main_collection']


def _name(prefix='mcp'):
    return f'{prefix}-{uuid.uuid4().hex[:8]}'


def _make(collection, kind):
    """Create and save a record of a type; return its (type, id, generic_name)."""
    generic = None
    if kind == 'sample':
        record = collection.new_sample_smiles('CCO')
    elif kind == 'reaction':
        record = collection.new_reaction()
    elif kind == 'wellplate':
        record = collection.new_wellplate()
    elif kind == 'screen':
        record = collection.new_screen()
    elif kind == 'research_plan':
        record = collection.new_research_plan()
    elif kind == 'device_description':
        record = collection.new_device_description()
    elif kind == 'cell_line':
        record = collection.new_cell_line(_name('line'), 'ATCC')
        record.properties.update({'amount': 1, 'unit': 'cells', 'passage': 1})
    elif kind == 'sequence_based_macromolecule_sample':
        record = collection.new_sbmm_sample('P69905')
        record.properties['name'] = _name('sbmm')
    else:
        record, generic = collection.new_generic('wrk'), 'wrk'
        kind = 'generic'
    record.save()
    return kind, record.id, generic


def _ref(kind, id_, generic):
    return {'type': kind, 'id': id_} | ({'generic_name': generic} if generic else {})


def _get(instance, kind, id_, generic):
    from chemotion_api.mcp.data import elements
    record = elements.get(instance, kind, id_, generic)
    record.load()
    return record


TYPES = ['sample', 'reaction', 'wellplate', 'screen', 'research_plan', 'device_description', 'cell_line',
         'sequence_based_macromolecule_sample', 'generic']


@pytest.mark.parametrize('kind', TYPES)
def test_create_and_get_analysis_for_every_type(ctx, kind):
    instance, main = ctx
    ref = _ref(*_make(main, kind))
    made = run_tool('create_analysis', ref | {'name': 'NMR', 'description': 'd', 'kind': '1H NMR',
                                              'status': 'Confirmed', 'content': 'peaks 7.2 (s)'}, instance)
    shown = ref.get('generic_name') or kind  # a generic element reports its klass name as its type
    assert made['type'] == shown and made['id'] == ref['id']
    (new,) = made['analyses']
    assert new['name'] == 'NMR' and isinstance(new['id'], int)
    got = run_tool('get_analyses', ref, instance)
    assert (got['type'], got['id']) == (shown, ref['id'])
    (a,) = got['analyses']
    assert (a['id'], a['name'], a['description'], a['kind'], a['status'], a['content'], a['datasets']) == (
        new['id'], 'NMR', 'd', '1H NMR', 'Confirmed', 'peaks 7.2 (s)', [])
    assert a['report'] is True
    # a second analysis keeps the first; the filter returns only one
    second = run_tool('create_analysis', ref | {'name': 'IR'}, instance)['analyses']
    assert len(second) == 1 and second[0]['id'] != new['id']
    assert sorted(x['name'] for x in run_tool('get_analyses', ref, instance)['analyses']) == ['IR', 'NMR']
    only = run_tool('get_analyses', ref | {'analysis_id': second[0]['id']}, instance)
    assert [x['name'] for x in only['analyses']] == ['IR']


def test_analysis_lifecycle_on_a_sample(ctx, tmp_path):
    instance, main = ctx
    ref = _ref(*_make(main, 'sample'))
    analysis_id = run_tool('create_analysis', ref | {'name': 'A1'}, instance)['analyses'][0]['id']
    txt = tmp_path / 'notes.txt'
    txt.write_text('some notes')

    out = run_tool('attach_files', ref | {'analysis_id': analysis_id, 'paths': [str(txt), PNG]}, instance)
    assert out['analysis_id'] == analysis_id
    assert sorted(d['name'] for d in out['datasets']) == ['kadi.png', 'notes.txt']
    got = run_tool('get_analyses', ref, instance)['analyses'][0]
    assert sorted(d['name'] for d in got['datasets']) == ['kadi.png', 'notes.txt']
    by_name = {d['name']: d for d in got['datasets']}
    assert [f['filename'] for f in by_name['notes.txt']['files']] == ['notes.txt']
    # the file really is in the ELN: download it through the client
    att = _get(instance, **{'kind': 'sample', 'id_': ref['id'], 'generic': None}).analyses.by_id(analysis_id) \
        .dataset_by_name('notes.txt').attachments[0]
    assert att.load_file() == b'some notes'

    # update: analysis fields and dataset name
    ds_id = by_name['notes.txt']['id']
    upd = run_tool('update_analysis', ref | {'analysis_id': analysis_id, 'name': 'A1b', 'status': 'Confirmed',
                                             'content': 'edited', 'kind': '13C NMR', 'report': False,
                                             'datasets': [{'dataset_id': ds_id, 'name': 'renamed.txt',
                                                           'description': 'dsd'}]}, instance)
    assert upd['analysis'] == {'id': analysis_id, 'name': 'A1b', 'kind': '13C NMR', 'status': 'Confirmed'}
    assert ds_id in upd['datasets']
    after = run_tool('get_analyses', ref, instance)['analyses'][0]
    assert (after['name'], after['content'], after['report'], after['description']) == ('A1b', 'edited', False, '')
    renamed = next(d for d in after['datasets'] if d['id'] == ds_id)
    assert (renamed['name'], renamed['description']) == ('renamed.txt', 'dsd')
    # untouched fields stay
    run_tool('update_analysis', ref | {'analysis_id': analysis_id, 'description': 'only this'}, instance)
    again = run_tool('get_analyses', ref, instance)['analyses'][0]
    assert (again['name'], again['status'], again['description']) == ('A1b', 'Confirmed', 'only this')

    # delete: needs confirm, then one file, one dataset, the analysis
    with pytest.raises(InvalidArguments):
        run_tool('delete_analysis', ref | {'analysis_id': analysis_id}, instance)
    png_ds = next(d for d in again['datasets'] if d['name'] == 'kadi.png')
    file_id = png_ds['files'][0]['id']
    assert run_tool('delete_analysis', ref | {'analysis_id': analysis_id, 'dataset_id': png_ds['id'],
                                              'attachment_id': file_id, 'confirm': True},
                    instance) == {'deleted': 'file', 'id': file_id}
    mid = run_tool('get_analyses', ref, instance)['analyses'][0]
    assert next(d for d in mid['datasets'] if d['id'] == png_ds['id'])['files'] == []
    assert run_tool('delete_analysis', ref | {'analysis_id': analysis_id, 'dataset_id': ds_id, 'confirm': True},
                    instance) == {'deleted': 'dataset', 'id': ds_id}
    assert [d['id'] for d in run_tool('get_analyses', ref, instance)['analyses'][0]['datasets']] == [png_ds['id']]
    assert run_tool('delete_analysis', ref | {'analysis_id': analysis_id, 'confirm': True},
                    instance) == {'deleted': 'analysis', 'id': analysis_id}
    assert run_tool('get_analyses', ref, instance)['analyses'] == []


def test_errors_change_nothing(ctx, tmp_path):
    instance, main = ctx
    ref = _ref(*_make(main, 'reaction'))
    analysis_id = run_tool('create_analysis', ref | {'name': 'A'}, instance)['analyses'][0]['id']
    with pytest.raises(LookupError, match='no analysis 999999'):
        run_tool('get_analyses', ref | {'analysis_id': 999999}, instance)
    with pytest.raises(LookupError, match='no analysis'):
        run_tool('update_analysis', ref | {'analysis_id': 999999, 'status': 'x'}, instance)
    good = tmp_path / 'g.txt'
    good.write_text('x')
    with pytest.raises(FileNotFoundError):
        run_tool('attach_files', ref | {'analysis_id': analysis_id, 'paths': [str(good), str(tmp_path / 'no.txt')]},
                 instance)
    assert run_tool('get_analyses', ref, instance)['analyses'][0]['datasets'] == []
    with pytest.raises(LookupError, match='no dataset 5'):
        run_tool('update_analysis', ref | {'analysis_id': analysis_id,
                                           'datasets': [{'dataset_id': 5, 'name': 'x'}]}, instance)
    with pytest.raises(LookupError, match='no dataset 5'):
        run_tool('delete_analysis', ref | {'analysis_id': analysis_id, 'dataset_id': 5, 'confirm': True}, instance)


FILE_TYPES = ['wellplate', 'research_plan', 'device_description', 'sequence_based_macromolecule_sample', 'generic']


@pytest.mark.parametrize('kind', FILE_TYPES)
def test_record_files_add_and_remove(ctx, tmp_path, kind):
    instance, main = ctx
    ref = _ref(*_make(main, kind))
    one, two = tmp_path / 'one.txt', tmp_path / 'two.txt'
    one.write_text('first')
    two.write_text('second')
    added = run_tool('record_files', ref | {'action': 'add', 'paths': [str(one), str(two)]}, instance)
    assert (added['type'], added['id'], added['action']) == (ref.get('generic_name') or kind, ref['id'], 'add')
    assert sorted(f['filename'] for f in added['files']) == ['one.txt', 'two.txt']
    stored = {a['filename']: a for a in _get(instance, kind, ref['id'], ref.get('generic_name')).attachments}
    assert set(stored) == {'one.txt', 'two.txt'} and stored['one.txt'].load_file() == b'first'

    with pytest.raises(InvalidArguments):
        run_tool('record_files', ref | {'action': 'remove', 'attachment_ids': [stored['one.txt']['id']]}, instance)
    gone = run_tool('record_files', ref | {'action': 'remove', 'attachment_ids': [stored['one.txt']['id']],
                                           'confirm': True}, instance)
    assert gone['files'] == [stored['one.txt']['id']]
    left = [a['filename'] for a in _get(instance, kind, ref['id'], ref.get('generic_name')).attachments]
    assert left == ['two.txt']
    with pytest.raises(LookupError, match='no file 1'):
        run_tool('record_files', ref | {'action': 'remove', 'attachment_ids': [1], 'confirm': True}, instance)


def test_record_files_refuses_a_missing_path_before_saving(ctx, tmp_path):
    instance, main = ctx
    ref = _ref(*_make(main, 'research_plan'))
    good = tmp_path / 'g.txt'
    good.write_text('x')
    with pytest.raises(FileNotFoundError):
        run_tool('record_files', ref | {'action': 'add', 'paths': [str(good), str(tmp_path / 'no.txt')]}, instance)
    assert list(_get(instance, 'research_plan', ref['id'], None).attachments) == []


def test_record_files_is_for_types_with_an_attachments_tab(ctx):
    instance, main = ctx
    for kind in ('sample', 'reaction', 'screen', 'cell_line'):
        with pytest.raises(InvalidArguments):
            run_tool('record_files', {'type': kind, 'id': 1, 'action': 'add', 'paths': ['x']}, instance)


def test_rendering_does_not_need_the_files():
    # the server never opens a path: a snippet for a path that does not exist renders fine
    assert '/does/not/exist.txt' in catalog.call(
        'attach_files', {'type': 'sample', 'id': 1, 'analysis_id': 2, 'paths': ['/does/not/exist.txt']})
