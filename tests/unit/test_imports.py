"""The local sample-import preview (G14), offline: csv, xlsx, sdf and the ELN's row rules."""
import pytest
from tests.xlsx_writer import write_xlsx

from chemotion_api.imports import preview_sample_file

MOLFILE = ('\n  test\n\n  1  0  0  0  0  0  0  0  0  0999 V2000\n    0.0000    0.0000    0.0000 C   0  0\nM  END')
EMPTY_MOL = '\n  none\n\n  0  0  0  0  0  0  0  0  0  0999 V2000\nM  END'


def _csv(tmp_path, text, name='s.csv'):
    path = tmp_path / name
    path.write_text(text, encoding='utf-8')
    return str(path)


def test_csv_rows_follow_the_importers_rules(tmp_path):
    path = _csv(tmp_path, '﻿Canonical SMILES,CAS,Sample Name,decoupled,sample id,colour\n'
                          'CCO,,ethanol,,,x\n'                  # structure -> create
                          ',64-17-5,,,,\n'                       # CAS only -> create
                          ',,only a name,,,\n'                   # content, no structure -> decoupled create
                          ',,named,no,,\n'                       # decoupled answered no -> skipped
                          ',,,yes,,\n'                           # decoupled yes -> create
                          'C,,,,12,\n'                           # sample id -> update 12
                          'C,,,,abc,\n'                          # sample id not a number -> skipped
                          ',,,,,\n')                             # empty -> ignored
    rows = preview_sample_file(path)
    assert [(r['row'], r['action'], r['structure'], r['sample_id']) for r in rows] == [
        (2, 'would_create', 'smiles', None), (3, 'would_create', 'cas', None), (4, 'would_create', 'none', None),
        (5, 'skipped', 'none', None), (6, 'would_create', 'none', None), (7, 'would_update', 'smiles', 12),
        (8, 'skipped', 'smiles', None)]
    assert rows[0]['values'] == {'Canonical SMILES': 'CCO', 'Sample Name': 'ethanol', 'colour': 'x'}
    assert rows[0]['unrecognised'] == ['colour']
    assert 'decoupled sample' in rows[2]['notes'][0] and 'decoupled cell says no' in rows[3]['notes'][0]
    assert 'not a number' in rows[6]['notes'][0]


def test_limit_takes_the_first_rows(tmp_path):
    path = _csv(tmp_path, 'smiles\nC\nCC\nCCC\n')
    assert [r['row'] for r in preview_sample_file(path, limit=2)] == [2, 3]
    with pytest.raises(ValueError, match='limit'):
        preview_sample_file(path, limit=0)


def test_a_file_without_a_structure_column_is_refused_like_the_eln_does(tmp_path):
    with pytest.raises(ValueError, match='Column headers should have'):
        preview_sample_file(_csv(tmp_path, 'name,purity\nx,1\n'))
    with pytest.raises(ValueError, match='is empty'):
        preview_sample_file(_csv(tmp_path, ''))
    # a header that merely starts like a wanted one does not count
    with pytest.raises(ValueError, match='Column headers'):
        preview_sample_file(_csv(tmp_path, 'sample identifier,casual note\n1,x\n'))


def test_xlsx_reads_the_sample_sheet_with_typed_cells(tmp_path):
    path = write_xlsx(str(tmp_path / 's.xlsx'), {
        'readme': [['nothing here']],
        'sample': [['SMILES', 'CAS', 'purity', 'decoupled', None, 'Sample ID'],
                   ['CCO', None, 0.95, False, 'gap', None],
                   [None, '64-17-5', None, None, None, 7.0]]})
    rows = preview_sample_file(path)
    assert [(r['row'], r['action'], r['structure'], r['sample_id']) for r in rows] == [
        (2, 'would_create', 'smiles', None), (3, 'would_update', 'cas', 7)]
    assert rows[0]['values'] == {'SMILES': 'CCO', 'purity': '0.95', 'decoupled': 'false'}
    # without a sheet called sample, the first one is read
    first = write_xlsx(str(tmp_path / 'f.xlsx'), {'data': [['cas'], ['64-17-5']]})
    assert [r['structure'] for r in preview_sample_file(first)] == ['cas']


def test_a_broken_workbook_is_a_value_error(tmp_path):
    bad = tmp_path / 'b.xlsx'
    bad.write_bytes(b'not a zip')
    with pytest.raises(ValueError, match='not a readable'):
        preview_sample_file(str(bad))


def test_sdf_records_and_their_data_items(tmp_path):
    text = (f'{MOLFILE}\n> <name>\nethanol\n\n> <cas>\n64-17-5\n\n$$$$\n'
            f'{EMPTY_MOL}\n> <name>\nbroken\n\n$$$$\n')
    path = _csv(tmp_path, text, 'm.sdf')
    first, second = preview_sample_file(path)
    assert (first['row'], first['action'], first['structure']) == (1, 'would_create', 'molfile')
    assert first['values']['name'] == 'ethanol' and first['values']['cas'] == '64-17-5'
    assert first['values']['molfile'].endswith('M  END')
    # the ELN's SDF importer takes a record without atoms in without a structure; only a blank one is dropped
    assert (second['action'], second['structure']) == ('would_create', 'none')
    assert 'without a structure' in second['notes'][0]
    blank = preview_sample_file(_csv(tmp_path, EMPTY_MOL + '\n', 'blank.mol'))
    assert [(r['action'], r['structure']) for r in blank] == [('skipped', 'none')]
    v3000 = ('\n  test\n\n  0  0  0     0  0            999 V3000\nM  V30 BEGIN CTAB\n'
             'M  V30 COUNTS 1 0 0 0 0\nM  V30 END CTAB\nM  END')
    untitled = MOLFILE.split('\n', 1)[1]          # Ketcher omits the title line
    for text in (v3000, untitled):
        [row] = preview_sample_file(_csv(tmp_path, text + '\n', 'x.mol'))
        assert (row['action'], row['structure']) == ('would_create', 'molfile')
    one = preview_sample_file(_csv(tmp_path, MOLFILE + '\n', 'one.mol'))
    assert [(r['row'], r['action']) for r in one] == [(1, 'would_create')]
    with pytest.raises(ValueError, match='no record'):
        preview_sample_file(_csv(tmp_path, '\n', 'e.sdf'))


def test_unsupported_and_missing_files(tmp_path):
    with pytest.raises(ValueError, match='Unsupported'):
        preview_sample_file(_csv(tmp_path, 'x', 'a.txt'))
    with pytest.raises(FileNotFoundError):
        preview_sample_file(str(tmp_path / 'nope.csv'))


def test_nothing_is_written_or_sent(tmp_path, monkeypatch):
    import socket
    monkeypatch.setattr(socket, 'socket', lambda *a, **k: pytest.fail('the preview opened a socket'))
    path = _csv(tmp_path, 'smiles\nC\n')
    before = sorted(p.name for p in tmp_path.iterdir())
    preview_sample_file(path)
    assert sorted(p.name for p in tmp_path.iterdir()) == before


# ---- review fixes of PR 84

def _rewrite(path, member, transform):
    import zipfile
    with zipfile.ZipFile(path) as book:
        items = {n: book.read(n) for n in book.namelist()}
    items[member] = transform(items[member].decode()).encode()
    with zipfile.ZipFile(path, 'w') as book:
        for name, data in items.items():
            book.writestr(name, data)
    return path


def test_a_missing_sdf_is_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        preview_sample_file(str(tmp_path / 'missing.sdf'))


def test_a_shared_string_index_past_the_table_is_a_value_error(tmp_path):
    path = write_xlsx(str(tmp_path / 's.xlsx'), {'sample': [['SMILES'], ['CCO']]})
    _rewrite(path, 'xl/worksheets/sheet1.xml', lambda xml: xml.replace('<v>1</v>', '<v>99</v>'))
    with pytest.raises(ValueError, match='not a readable'):
        preview_sample_file(path)


def test_the_header_is_sheet_row_one_only(tmp_path):
    # the ELN reads the header from row 1; headers in row 2 under an empty row 1 are refused
    path = write_xlsx(str(tmp_path / 's.xlsx'), {'sample': [['SMILES'], ['CCO']]})
    _rewrite(path, 'xl/worksheets/sheet1.xml',
             lambda xml: xml.replace('r="A2"', 'r="A3"').replace('<row r="2">', '<row r="3">')
                            .replace('r="A1"', 'r="A2"').replace('<row r="1">', '<row r="2">'))
    with pytest.raises(ValueError):
        preview_sample_file(path)
