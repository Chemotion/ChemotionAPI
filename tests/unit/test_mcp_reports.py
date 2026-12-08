"""Offline tests of the import preview and report tools (M4.3): rendering, schemas and the helpers."""
from types import SimpleNamespace

import pytest
from _mcp_tool_checks import HOSTILE, check_hostile, check_invalid, check_module, check_renders

from chemotion_api.mcp import catalog
from chemotion_api.mcp.data import reports as data
from chemotion_api.mcp.tools.reports import TOOLS
from chemotion_api.reports import REPORT_TYPES, Archive

ALL_VALID = [
    ('preview_import', {'path': '/data/s.csv'}),
    ('preview_import', {'path': 's.xlsx', 'limit': 1000}),
    ('create_report', {'sample_ids': [1]}),
    ('create_report', {'reaction_ids': [2, 3], 'template': 'rxn_list_xlsx', 'file_name': 'w', 'description': 'd',
                       'reaction_settings': {'tlc': False}, 'sample_settings': {'diagram': True},
                       'si_reaction_settings': {'CAS': False}, 'page_break': False,
                       'all_chemicals_in_schemes': False, 'image_format': 'eps'}),
    *[('create_report', {'sample_ids': [1], 'reaction_ids': [2], 'template': t}) for t in REPORT_TYPES],
    ('list_reports', {}),
    ('list_reports', {'limit': 200}),
    ('list_reports', {'report_id': 4}),
    ('list_reports', {'report_id': 4, 'download_to': '/tmp'}),
]

INVALID = [
    ('preview_import', {}),
    ('preview_import', {'path': ''}),
    ('preview_import', {'path': 'a.csv', 'limit': 0}),
    ('preview_import', {'path': 'a.csv', 'limit': 1001}),
    ('create_report', {}),
    ('create_report', {'sample_ids': []}),
    ('create_report', {'sample_ids': [], 'reaction_ids': []}),
    ('create_report', {'sample_ids': [1], 'template': 'nope'}),
    ('create_report', {'sample_ids': [1] * 2}),
    ('create_report', {'sample_ids': list(range(1, 102))}),
    ('create_report', {'sample_ids': [1], 'reaction_settings': {'bogus': True}}),
    ('create_report', {'sample_ids': [1], 'reaction_settings': {'tlc': 'no'}}),
    ('create_report', {'sample_ids': [1], 'image_format': 'gif'}),
    ('create_report', {'sample_ids': [1], 'wait': True}),
    ('list_reports', {'limit': 0}),
    ('list_reports', {'limit': 201}),
    ('list_reports', {'download_to': '/tmp'}),
    ('list_reports', {'report_id': 0}),
]

HOSTILE_ARGS = [
    ('preview_import', {'path': HOSTILE}),
    ('create_report', {'sample_ids': [1], 'file_name': HOSTILE, 'description': HOSTILE}),
    ('list_reports', {'report_id': 1, 'download_to': HOSTILE}),
]


def test_module():
    check_module(TOOLS, {'preview_import': 'read', 'create_report': 'write', 'list_reports': 'read'}, 'M4.3')


def test_descriptions_state_what_they_must():
    text = {t.name: t.description for t in TOOLS}
    assert 'LOCAL parse' in text['preview_import'] and 'nothing is written' in text['preview_import']
    assert 'structure recognition' in text['preview_import'] and 'CAS number lookup' in text['preview_import']
    assert 'queued' in text['create_report'] and 'ready: false' in text['create_report']
    assert all(f"'{t}'" in text['create_report'] for t in REPORT_TYPES)
    assert 'Word' in text['create_report'] and 'spreadsheet' in text['create_report']
    assert 'download_to' in text['list_reports'] and 'report_id' in text['list_reports']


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
    assert catalog.call('preview_import', {'path': 'a.csv', 'limit': 5}).splitlines()[1:] == [
        'from chemotion_api import imports', 'from chemotion_api.mcp.data import reports',
        "rows = imports.preview_sample_file('a.csv', 6)", "result = reports.import_summary('a.csv', rows, 5)"]
    source = catalog.call('create_report', {'sample_ids': [1, 2], 'reaction_ids': [3], 'template': 'spectrum'})
    assert 'reports.reportables(instance, [1, 2], [3])' in source
    assert "instance.create_report(*elements, template='spectrum', wait=False)" in source
    assert 'wait=True' not in source
    assert "template='standard'" in catalog.call('create_report', {'reaction_ids': [3]})


# ---- helpers

def _archive(id_, ready, name='r', template='standard'):
    return Archive(id=id_, file_name=name, template=template, downloadable=ready, file_description='d',
                   objects=[{'type': 'sample', 'id': 5, 'extra': 1}], raw={})


def test_import_summary_counts_and_truncates():
    rows = [{'action': 'would_create'}, {'action': 'would_create'}, {'action': 'skipped'}]
    out = data.import_summary('/x/y/s.csv', rows, 2)
    assert out['file'] == 's.csv' and out['rows'] == rows[:2] and out['truncated'] is True
    assert out['counts'] == {'would_create': 2} and 'Not simulated' in out['not_simulated']
    assert data.import_summary('s.csv', rows, 3)['truncated'] is False


def test_archive_rows_distinguish_queued_from_ready():
    assert data.archive_row(_archive(3, False)) == {
        'id': 3, 'file_name': 'r', 'template': 'standard', 'extension': 'docx', 'ready': False, 'description': 'd',
        'objects': [{'type': 'sample', 'id': 5}]}
    queued, ready = data.created(_archive(3, False)), data.created(_archive(3, True))
    assert 'Queued' in queued['note'] and ready['note'] == 'Ready.' and queued['ready'] is False
    assert data.archive_row(_archive(3, True, template='rxn_list_xlsx'))['extension'] == 'xlsx'


def test_reportables_looks_up_samples_then_reactions():
    seen = []
    instance = SimpleNamespace(get_sample=lambda i: seen.append(('s', i)) or f's{i}',
                               get_reaction=lambda i: seen.append(('r', i)) or f'r{i}')
    assert data.reportables(instance, [1, 2], [9]) == ['s1', 's2', 'r9'] and seen == [('s', 1), ('s', 2), ('r', 9)]


class _Downloadable(Archive):
    pass


def test_list_reports_sorts_limits_and_downloads(tmp_path):
    written = []

    def download(self, path):
        written.append(path)
        open(path, 'w').write('x')
        return path

    archives = [_archive(1, True, 'one'), _archive(7, True, 'seven.docx'), _archive(4, False, 'four')]
    for a in archives:
        a.download = download.__get__(a)
    instance = SimpleNamespace(report_archives=lambda: archives)
    out = data.list_reports(instance, limit=2)
    assert [r['id'] for r in out['reports']] == [7, 4] and out['total'] == 3 and out['downloaded_to'] is None
    # a directory gets <file_name>.<extension> (once)
    out = data.list_reports(instance, report_id=1, download_to=str(tmp_path))
    assert out['downloaded_to'] == str(tmp_path / 'one.docx') and (tmp_path / 'one.docx').read_text() == 'x'
    out = data.list_reports(instance, report_id=7, download_to=str(tmp_path))
    assert out['downloaded_to'] == str(tmp_path / 'seven.docx')
    target = tmp_path / 'chosen.bin'
    assert data.list_reports(instance, report_id=1, download_to=str(target))['downloaded_to'] == str(target)
    # a queued report is returned, not downloaded
    out = data.list_reports(instance, report_id=4, download_to=str(tmp_path))
    assert out['downloaded_to'] is None and out['reports'][0]['ready'] is False and len(written) == 3
    with pytest.raises(LookupError, match='No report 99'):
        data.list_reports(instance, report_id=99)
    with pytest.raises(ValueError, match='report_id'):
        data.list_reports(instance, download_to=str(tmp_path))
