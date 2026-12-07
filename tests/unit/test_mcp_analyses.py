"""Offline tests of the analysis and file tools (M4.1): rendering, schemas and the helpers behind the snippets."""
import json
from types import SimpleNamespace

import pytest
from _mcp_tool_checks import HOSTILE, check_hostile, check_invalid, check_module, check_renders

from chemotion_api.elements.abstract_element import Analyses, AnalysesList
from chemotion_api.mcp import catalog
from chemotion_api.mcp.data import analyses as data
from chemotion_api.mcp.tools.analyses import TOOLS

REC = {'type': 'sample', 'id': 4}
WP = {'type': 'wellplate', 'id': 4}

ALL_VALID = [
    ('get_analyses', REC),
    ('get_analyses', {'type': 'generic', 'generic_name': 'wrk', 'id': 4, 'analysis_id': 7}),
    ('get_analyses', {'type': 'cell_line', 'id': 4}),
    ('create_analysis', REC | {'name': 'NMR'}),
    ('create_analysis', REC | {'name': 'NMR', 'description': 'd', 'kind': 'k', 'status': 'Confirmed',
                               'content': 'peaks', 'report': False}),
    ('create_analysis', REC | {'name': 'NMR', 'content': {'ops': [{'insert': 'x\n'}]}}),
    ('update_analysis', REC | {'analysis_id': 7, 'status': 'Confirmed'}),
    ('update_analysis', REC | {'analysis_id': 7, 'datasets': [{'dataset_id': 9, 'name': 'n'}]}),
    ('update_analysis', REC | {'analysis_id': 7, 'datasets': [{'dataset_id': 9, 'metadata': {'L': {'f': 1}}}]}),
    ('delete_analysis', REC | {'analysis_id': 7, 'confirm': True}),
    ('delete_analysis', REC | {'analysis_id': 7, 'dataset_id': 9, 'confirm': True}),
    ('delete_analysis', REC | {'analysis_id': 7, 'dataset_id': 9, 'attachment_id': 3, 'confirm': True}),
    ('attach_files', REC | {'analysis_id': 7, 'paths': ['/tmp/a.txt']}),
    ('record_files', WP | {'action': 'add', 'paths': ['/tmp/a.txt', 'b.png']}),
    ('record_files', WP | {'action': 'remove', 'attachment_ids': [3, 4], 'confirm': True}),
    ('record_files', {'type': 'generic', 'generic_name': 'wrk', 'id': 4, 'action': 'add', 'paths': ['a']}),
]

INVALID = [
    ('get_analyses', {'type': 'vessel', 'id': 4}),
    ('get_analyses', {'type': 'sample', 'id': 0}),
    ('get_analyses', {'type': 'generic', 'id': 4}),
    ('get_analyses', {'id': 4}),
    ('create_analysis', REC),
    ('create_analysis', REC | {'name': ''}),
    ('create_analysis', REC | {'name': 'x', 'content': 5}),
    ('create_analysis', REC | {'name': 'x', 'extra': 1}),
    ('update_analysis', REC | {'analysis_id': 7}),
    ('update_analysis', REC | {'status': 'x'}),
    ('update_analysis', REC | {'analysis_id': 7, 'datasets': []}),
    ('update_analysis', REC | {'analysis_id': 7, 'datasets': [{'dataset_id': 9}]}),
    ('update_analysis', REC | {'analysis_id': 7, 'datasets': [{'name': 'n'}]}),
    ('delete_analysis', REC | {'analysis_id': 7}),
    ('delete_analysis', REC | {'analysis_id': 7, 'confirm': False}),
    ('delete_analysis', REC | {'analysis_id': 7, 'confirm': 'true'}),
    ('delete_analysis', REC | {'analysis_id': 7, 'attachment_id': 3, 'confirm': True}),
    ('attach_files', REC | {'analysis_id': 7, 'paths': []}),
    ('attach_files', REC | {'analysis_id': 7, 'paths': ['a'] * 21}),
    ('attach_files', REC | {'analysis_id': 7}),
    ('record_files', WP | {'action': 'add'}),
    ('record_files', REC | {'action': 'add', 'paths': ['a']}),  # a sample has no Attachments tab
    ('record_files', {'type': 'reaction', 'id': 4, 'action': 'add', 'paths': ['a']}),
    ('record_files', WP | {'action': 'add', 'paths': ['a'], 'attachment_ids': [1]}),
    ('record_files', WP | {'action': 'remove', 'attachment_ids': [3]}),
    ('record_files', WP | {'action': 'remove', 'paths': ['a'], 'confirm': True}),
    ('record_files', WP | {'action': 'zap', 'paths': ['a']}),
]

HOSTILE_ARGS = [
    ('get_analyses', {'type': 'generic', 'id': 4, 'generic_name': HOSTILE}),
    ('create_analysis', REC | {'name': HOSTILE, 'description': HOSTILE, 'kind': HOSTILE, 'status': HOSTILE,
                               'content': HOSTILE}),
    ('create_analysis', REC | {'name': 'x', 'content': {HOSTILE: [HOSTILE]}}),
    ('update_analysis', REC | {'analysis_id': 7, 'name': HOSTILE,
                               'datasets': [{'dataset_id': 9, 'name': HOSTILE, 'metadata': {HOSTILE: {HOSTILE: HOSTILE}}}]}),
    ('attach_files', REC | {'analysis_id': 7, 'paths': [HOSTILE]}),
    ('record_files', WP | {'action': 'add', 'paths': [HOSTILE]}),
]


def test_module():
    check_module(TOOLS, {'get_analyses': 'read', 'create_analysis': 'write', 'update_analysis': 'write',
                         'delete_analysis': 'destructive', 'attach_files': 'write', 'record_files': 'destructive'},
                 'M4.1')


@pytest.mark.parametrize('name, args', ALL_VALID)
def test_valid_arguments_render(name, args):
    check_renders(name, args)


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments(name, args):
    check_invalid(name, args)


@pytest.mark.parametrize('name, args', HOSTILE_ARGS)
def test_hostile(name, args):
    check_hostile(name, args)


def test_snippets_read_as_described():
    delete = catalog.call('delete_analysis', REC | {'analysis_id': 7, 'dataset_id': 9, 'confirm': True})
    lines = delete.splitlines()
    assert lines[1] == '# Effect: deletes dataset 9 of analysis 7 of sample 4, with its files; it cannot be restored.'
    assert 'record.delete_dataset(analysis, dataset)' in delete and 'delete_analysis(' not in delete
    one = catalog.call('delete_analysis', REC | {'analysis_id': 7, 'dataset_id': 9, 'attachment_id': 3, 'confirm': True})
    assert 'file.delete()' in one and 'delete_dataset' not in one and 'file 3 of dataset 9' in one
    whole = catalog.call('delete_analysis', REC | {'analysis_id': 7, 'confirm': True})
    assert 'record.delete_analysis(analysis)' in whole
    remove = catalog.call('record_files', WP | {'action': 'remove', 'attachment_ids': [3], 'confirm': True})
    assert remove.splitlines()[1].startswith('# Effect: deletes file(s) 3 of wellplate 4')
    add = catalog.call('record_files', WP | {'action': 'add', 'paths': ['a.txt']})
    assert '# Effect' not in add and '(write)' in add.splitlines()[0]
    attach = catalog.call('attach_files', REC | {'analysis_id': 7, 'paths': ['a.txt', 'b.txt']})
    assert "analyses.check_paths(['a.txt', 'b.txt'])" in attach and attach.count('analysis.add_dataset(path)') == 1
    assert attach.index('add_dataset') < attach.index('record.save_analyses()')
    create = catalog.call('create_analysis', REC | {'name': 'NMR', 'kind': 'k'})
    assert "analyses.set_fields(analysis, {'kind': 'k'})" in create and "add_analyses('NMR')" in create


# ---- helpers, on real Analyses objects

class _Con:
    pass


def _dataset(ds_id, name, files=(), layers=None):
    out = {'id': ds_id, 'name': name, 'description': '', 'container_type': 'dataset',
           'extended_metadata': {}, 'attachments': [{'id': f[0], 'filename': f[1], 'aasm_state': 'idle',
                                                     'content_type': 'text/plain', 'filesize': 3, 'thumb': False,
                                                     'previewable': False} for f in files]}
    out['dataset'] = {'id': 1, 'properties': {'layers': layers or {}}} if layers is not None else None
    return out


LAYERS = {'gen': {'key': 'gen', 'label': 'General', 'position': 1,
                  'fields': [{'field': 'label', 'label': 'Label', 'type': 'text', 'value': 'old'}]}}


def _record():
    analysis = {'id': 7, 'name': 'NMR', 'description': 'd', 'container_type': 'analysis',
                'extended_metadata': {'kind': '1H', 'status': 'Confirmed', 'report': True,
                                      'content': {'ops': [{'insert': 'peaks 7.2\n'}]}},
                'preview_img': {'id': 12},
                'children': [_dataset(9, 'a.jdx', [(31, 'a.jdx')], LAYERS), _dataset(10, 'b.png', [(32, 'b.png')])]}
    analyses = AnalysesList(_Con())
    analyses.append(Analyses(analysis, _Con()))
    return SimpleNamespace(element_type='sample', id=4, short_label='X-1', analyses=analyses)


def test_find_names_what_exists():
    record = _record()
    assert data.find(record, 7).id == 7 and data.find(record, '7').id == 7
    with pytest.raises(LookupError, match=r'no analysis 8 \(it has: 7\)'):
        data.find(record, 8)
    analysis = data.find(record, 7)
    assert data.find_dataset(analysis, 10).name == 'b.png'
    with pytest.raises(LookupError, match=r'no dataset 99 \(it has: 9, 10\)'):
        data.find_dataset(analysis, 99)
    assert data.find_attachment(data.find_dataset(analysis, 9), 31)['filename'] == 'a.jdx'
    with pytest.raises(LookupError, match='no file 5'):
        data.find_attachment(data.find_dataset(analysis, 9), 5)


def test_read_all_is_plain_data():
    out = data.read_all(_record())
    assert json.loads(json.dumps(out)) == out
    (a,) = out['analyses']
    assert (out['type'], out['id'], a['id'], a['kind'], a['status'], a['content'], a['has_preview']) == (
        'sample', 4, 7, '1H', 'Confirmed', 'peaks 7.2', True)
    first, second = a['datasets']
    assert first['metadata'] == {'General': {'Label': 'old'}} and second['metadata'] == {}
    assert first['files'][0] == {'id': 31, 'filename': 'a.jdx', 'content_type': 'text/plain', 'filesize': 3,
                                 'aasm_state': 'idle', 'thumb': False, 'previewable': False}
    assert data.read_all(_record(), analysis_id=7)['analyses'][0]['id'] == 7
    with pytest.raises(LookupError):
        data.read_all(_record(), analysis_id=1)


def test_set_fields_stores_text_as_a_delta():
    analysis = data.find(_record(), 7)
    data.set_fields(analysis, {'name': 'N2', 'content': 'new text', 'report': False, 'status': 'Unconfirmed'})
    assert analysis['name'] == 'N2' and analysis['content'] == {'ops': [{'insert': 'new text\n'}]}
    assert analysis.to_json()['extended_metadata']['status'] == 'Unconfirmed'
    assert analysis.to_json()['extended_metadata']['report'] is False
    delta = {'ops': [{'insert': 'x\n'}]}
    data.set_fields(analysis, {'content': delta})
    assert analysis['content'] is delta
    with pytest.raises(ValueError, match='Unknown analysis field'):
        data.set_fields(analysis, {'id': 5})


def test_set_datasets_edits_names_and_metadata():
    analysis = data.find(_record(), 7)
    data.set_datasets(analysis, [{'dataset_id': 9, 'name': 'renamed', 'description': 'dd',
                                  'metadata': {'General': {'Label': 'new'}}}])
    saved = analysis.to_json()
    first = saved['children'][0]
    assert (first['name'], first['description']) == ('renamed', 'dd')
    assert first['dataset']['properties']['layers']['gen']['fields'][0]['value'] == 'new'
    with pytest.raises(LookupError, match=r"no metadata layer 'Nope' \(it has: General\)"):
        data.set_datasets(analysis, [{'dataset_id': 9, 'metadata': {'Nope': {'a': 1}}}])
    with pytest.raises(LookupError, match=r"no field 'x' \(it has: Label\)"):
        data.set_datasets(analysis, [{'dataset_id': 9, 'metadata': {'General': {'x': 1}}}])
    with pytest.raises(LookupError, match='no metadata template'):
        data.set_datasets(analysis, [{'dataset_id': 10, 'metadata': {'General': {'x': 1}}}])
    with pytest.raises(LookupError, match='no dataset 77'):
        data.set_datasets(analysis, [{'dataset_id': 77, 'name': 'x'}])


def test_created_and_written_and_attached():
    record = _record()
    assert data.ids(record) == [7]
    assert data.created(record, [])['analyses'] == [{'id': 7, 'name': 'NMR'}]
    assert data.created(record, [7])['analyses'] == []
    assert data.written(record, 7) == {'type': 'sample', 'id': 4,
                                       'analysis': {'id': 7, 'name': 'NMR', 'kind': '1H', 'status': 'Confirmed'},
                                       'datasets': [9, 10]}
    out = data.attached(record, 7, [9])
    assert [d['id'] for d in out['datasets']] == [10] and out['analysis_id'] == 7


def test_check_paths_refuses_a_missing_file_before_anything(tmp_path):
    good = tmp_path / 'a.txt'
    good.write_text('x')
    assert data.check_paths([str(good)]) == [str(good)]
    with pytest.raises(FileNotFoundError, match='nope.txt'):
        data.check_paths([str(good), str(tmp_path / 'nope.txt')])
    with pytest.raises(FileNotFoundError):
        data.check_paths([str(tmp_path)])  # a directory is not a file


class _Att(dict):
    def delete(self):
        self['deleted'] = True


def test_record_file_helpers():
    atts = [_Att(id=1, filename='a'), _Att(id=2, filename='b')]
    record = SimpleNamespace(element_type='reaction', id=3, attachments=atts)
    assert data.file_ids(record) == [1, 2]
    assert data.attachments_by_id(record, [2, 1]) == [atts[1], atts[0]]
    with pytest.raises(LookupError, match=r'no file 9 \(it has: 1, 2\)'):
        data.attachments_by_id(record, [1, 9])
    assert data.recorded(record, 'add', [1])['files'][0]['id'] == 2
    assert data.recorded(record, 'remove', [1, 2, 7])['files'] == [7]
