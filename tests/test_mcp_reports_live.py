"""Live checks of the import preview and report tools (M4.3): each snippet runs against the test ELN."""
import time
import uuid
import zipfile

import pytest
from tests.mcp_helpers import run_tool
from tests.xlsx_writer import write_xlsx

from chemotion_api.mcp.catalog import InvalidArguments

MOLFILE = '\n  test\n\n  1  0  0  0  0  0  0  0  0  0999 V2000\n    0.0000    0.0000    0.0000 C   0  0\nM  END'


@pytest.fixture()
def ctx(instance_with_collection):
    return instance_with_collection['instance'], instance_with_collection['main_collection']


def test_preview_import_reads_files_and_writes_nothing(ctx, tmp_path):
    instance, main = ctx
    csv_path = tmp_path / 's.csv'
    csv_path.write_text('smiles,CAS,Sample Name,decoupled\nCCO,,ethanol,\n,64-17-5,,\n,,x,no\nC,,,\n')
    xlsx_path = write_xlsx(str(tmp_path / 's.xlsx'), {'sample': [['molfile', 'sample id'], [MOLFILE, None], [None, 5]]})
    sdf_path = tmp_path / 's.sdf'
    sdf_path.write_text(f'{MOLFILE}\n> <name>\nmethane\n\n$$$$\n')
    before = main.get_samples(per_page=100)
    n_before = len(before)

    out = run_tool('preview_import', {'path': str(csv_path)}, instance)
    assert out['file'] == 's.csv' and out['truncated'] is False
    assert [(r['row'], r['action'], r['structure']) for r in out['rows']] == [
        (2, 'would_create', 'smiles'), (3, 'would_create', 'cas'), (4, 'skipped', 'none'), (5, 'would_create', 'smiles')]
    assert out['counts'] == {'would_create': 3, 'skipped': 1}
    assert 'structure toolkit' in out['not_simulated'] and 'CAS' in out['not_simulated']
    limited = run_tool('preview_import', {'path': str(csv_path), 'limit': 2}, instance)
    assert len(limited['rows']) == 2 and limited['truncated'] is True

    xl = run_tool('preview_import', {'path': xlsx_path}, instance)
    assert [(r['action'], r['structure'], r['sample_id']) for r in xl['rows']] == [
        ('would_create', 'molfile', None), ('would_update', 'none', 5)]
    sd = run_tool('preview_import', {'path': str(sdf_path)}, instance)
    assert [(r['row'], r['action'], r['structure']) for r in sd['rows']] == [(1, 'would_create', 'molfile')]

    with pytest.raises(ValueError, match='Column headers'):
        bad = tmp_path / 'bad.csv'
        bad.write_text('name\nx\n')
        run_tool('preview_import', {'path': str(bad)}, instance)
    with pytest.raises(FileNotFoundError):
        run_tool('preview_import', {'path': str(tmp_path / 'none.csv')}, instance)
    # nothing was imported
    assert len(main.get_samples(per_page=100)) == n_before == 0


def test_create_report_is_queued_and_list_reports_downloads_when_ready(ctx, tmp_path):
    instance, main = ctx
    sample = main.new_sample_smiles('CCO')
    sample.save()
    reaction = main.new_reaction()
    reaction.save()
    tag = f'mcp-{uuid.uuid4().hex[:8]}'
    made = []
    try:
        docx = run_tool('create_report', {'sample_ids': [sample.id], 'file_name': tag + '-doc',
                                          'description': 'live test'}, instance)
        sheet = run_tool('create_report', {'reaction_ids': [reaction.id], 'template': 'rxn_list_xlsx',
                                           'file_name': tag + '-xlsx'}, instance)
        made = [docx['id'], sheet['id']]
        for row, kind in ((docx, 'standard'), (sheet, 'rxn_list_xlsx')):
            assert row['ready'] is False and 'Queued' in row['note'] and row['template'] == kind
        assert (docx['extension'], sheet['extension']) == ('docx', 'xlsx')
        assert docx['objects'] == [{'type': 'sample', 'id': sample.id}] and docx['description'] == 'live test'

        listing = run_tool('list_reports', {'limit': 200}, instance)
        by_id = {r['id']: r for r in listing['reports']}
        assert {docx['id'], sheet['id']} <= set(by_id) and listing['downloaded_to'] is None
        ids = [r['id'] for r in listing['reports']]
        assert ids == sorted(ids, reverse=True)
        # a queued report is returned, and not downloaded
        queued = run_tool('list_reports', {'report_id': docx['id'], 'download_to': str(tmp_path)}, instance)
        if not queued['reports'][0]['ready']:
            assert queued['downloaded_to'] is None and list(tmp_path.iterdir()) == []

        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            states = [run_tool('list_reports', {'report_id': i}, instance)['reports'][0]['ready'] for i in made]
            if all(states):
                break
            time.sleep(5)
        assert all(states), 'the reports were not generated within 240 s'

        got = run_tool('list_reports', {'report_id': docx['id'], 'download_to': str(tmp_path)}, instance)
        path = got['downloaded_to']
        assert path == str(tmp_path / f'{tag}-doc.docx') and got['reports'][0]['ready'] is True
        assert 'word/document.xml' in zipfile.ZipFile(path).namelist()
        target = tmp_path / 'sheet.xlsx'
        got = run_tool('list_reports', {'report_id': sheet['id'], 'download_to': str(target)}, instance)
        assert got['downloaded_to'] == str(target) and 'xl/workbook.xml' in zipfile.ZipFile(target).namelist()
    finally:
        for archive in instance.report_archives():
            if archive.id in made:
                archive.delete()
    assert not {a.id for a in instance.report_archives()} & set(made)


def test_list_reports_errors(ctx):
    instance, _ = ctx
    with pytest.raises(LookupError, match='No report 999999'):
        run_tool('list_reports', {'report_id': 999999}, instance)
    with pytest.raises(InvalidArguments):
        run_tool('list_reports', {'download_to': '/tmp'}, instance)


def test_create_report_refuses_what_the_eln_refuses(ctx):
    instance, main = ctx
    with pytest.raises(InvalidArguments):
        run_tool('create_report', {}, instance)
    with pytest.raises(ConnectionError, match='404'):
        run_tool('create_report', {'sample_ids': [999999999]}, instance)
    before = {a.id for a in instance.report_archives()}
    with pytest.raises(ConnectionError):
        run_tool('create_report', {'reaction_ids': [999999999]}, instance)
    assert {a.id for a in instance.report_archives()} == before
