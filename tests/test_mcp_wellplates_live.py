"""Live tests of the wellplate and screen tools (M3.4) against the test ELN."""
import json
import re
import zipfile
from xml.sax.saxutils import escape

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp.catalog import InvalidArguments


def _plate(ic, width=None, height=None, name='plate'):
    args = {'collection_id': ic['main_collection'].id, 'name': name}
    if width:
        args |= {'width': width, 'height': height}
    return run_tool('create_wellplate', args, ic['instance'])


def _sample(ic, smiles='CC'):
    s = ic['main_collection'].new_sample_smiles(smiles)
    s.save()
    return s


def _xlsx(path, rows):
    """A minimal .xlsx with inline strings and numbers (no spreadsheet library needed)."""
    def cell(col, row, value):
        ref = f'{chr(65 + col)}{row}'
        if isinstance(value, (int, float)):
            return f'<c r="{ref}"><v>{value}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>'
    body = ''.join(f'<row r="{r}">' + ''.join(cell(c, r, v) for c, v in enumerate(row)) + '</row>'
                   for r, row in enumerate(rows, 1))
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml', '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr('xl/styles.xml', '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="1"><font/></fonts><fills count="1"><fill/></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="1"><xf/></cellXfs></styleSheet>')
        z.writestr('xl/worksheets/sheet1.xml', f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>')


def test_create_and_get_wellplate(instance_with_collection):
    ic = instance_with_collection
    made = _plate(ic, name='default')
    assert (made['width'], made['height'], made['name']) == (12, 8, 'default')
    small = _plate(ic, 6, 4, name='small')
    assert (small['width'], small['height']) == (6, 4)
    got = run_tool('get_wellplate', {'id': small['id']}, ic['instance'])
    json.dumps(got)
    assert (got['width'], got['height'], got['size'], got['name']) == (6, 4, 24, 'small')
    assert got['wells'] == [] and got['readout_titles'] == [] and got['attachments'] == []
    assert ic['instance'].get_wellplate(made['id']).size == 96


def test_assign_remove_and_swap(instance_with_collection):
    ic = instance_with_collection
    instance = ic['instance']
    plate = _plate(ic)
    a, b = _sample(ic, 'CC'), _sample(ic, 'CCC')
    run_tool('edit_readout_titles', {'id': plate['id'], 'titles': ['OD', 'IC50']}, instance)
    r = run_tool('assign_wells', {'id': plate['id'], 'assignments': [
        {'position': 'A1', 'sample_id': a.id, 'label': 'first', 'additive': 'DMSO', 'color_code': '#ff0000',
         'readouts': [{'value': 0.5, 'unit': 'OD'}]},
        {'position': 'B2', 'sample_id': b.id}, {'position': 'C3', 'label': 'empty but labelled'}]}, instance)
    assert r['changed'] == ['A1', 'B2', 'C3']
    got = run_tool('get_wellplate', {'id': plate['id']}, instance)
    wells = {w['position']: w for w in got['wells']}
    assert set(wells) == {'A1', 'B2'}                        # a label alone is not content
    assert wells['A1']['additive'] == 'DMSO' and wells['A1']['color_code'] == '#ff0000'
    assert wells['A1']['readouts'] == [{'value': 0.5, 'unit': 'OD'}, {'value': '', 'unit': ''}]
    assert wells['A1']['sample']['id'] != a.id                # a split, the source stays
    first_split, second_split = wells['A1']['sample']['id'], wells['B2']['sample']['id']
    assert instance.get_sample(a.id).id == a.id
    # occupied well, and a position outside the plate, are refused before anything is saved
    with pytest.raises(ValueError, match='already holds'):
        run_tool('assign_wells', {'id': plate['id'], 'assignments': [{'position': 'A1', 'sample_id': a.id}]}, instance)
    with pytest.raises(ValueError, match="outside the wellplate"):
        run_tool('assign_wells', {'id': plate['id'], 'assignments': [{'position': 'A13', 'label': 'x'}]}, instance)
    # exchange two samples, no new samples are made
    run_tool('assign_wells', {'id': plate['id'], 'assignments': [{'position': 'A1', 'swap_with': 'B2'}]}, instance)
    swapped = {w['position']: w for w in run_tool('get_wellplate', {'id': plate['id']}, instance)['wells']}
    assert swapped['A1']['sample']['id'] == second_split and swapped['B2']['sample']['id'] == first_split
    assert swapped['A1']['additive'] == 'DMSO'                # details stay with the well
    with pytest.raises(ValueError, match='holds no sample'):
        run_tool('assign_wells', {'id': plate['id'], 'assignments': [{'position': 'A1', 'swap_with': 'H8'}]}, instance)
    # removal
    r = run_tool('remove_well_samples', {'id': plate['id'], 'positions': ['A1', 'H8'], 'confirm': True}, instance)
    assert r['removed'] == [{'position': 'A1', 'sample_id': second_split}]
    after = {w['position']: w for w in run_tool('get_wellplate', {'id': plate['id']}, instance)['wells']}
    assert after['A1']['sample'] is None and after['A1']['additive'] == 'DMSO'     # the well's own details stay
    assert after['B2']['sample']['id'] == first_split


def test_edit_readout_titles(instance_with_collection):
    ic = instance_with_collection
    instance = ic['instance']
    plate = _plate(ic)
    a = _sample(ic)
    run_tool('assign_wells', {'id': plate['id'], 'assignments': [{'position': 'A1', 'sample_id': a.id}]}, instance)
    r = run_tool('edit_readout_titles', {'id': plate['id'], 'titles': ['OD', 'IC50']}, instance)
    assert r['readout_titles'] == ['OD', 'IC50']
    run_tool('assign_wells', {'id': plate['id'], 'assignments': [
        {'position': 'A1', 'readouts': [{'value': 1, 'unit': 'x'}, {'value': 2, 'unit': 'y'}]}]}, instance)
    run_tool('edit_readout_titles', {'id': plate['id'], 'titles': ['OD']}, instance)
    got = run_tool('get_wellplate', {'id': plate['id']}, instance)
    assert got['readout_titles'] == ['OD'] and got['wells'][0]['readouts'] == [{'value': 1, 'unit': 'x'}]
    with pytest.raises(ValueError, match='readout title'):
        run_tool('assign_wells', {'id': plate['id'], 'assignments': [
            {'position': 'A1', 'readouts': [{'value': 1}, {'value': 2}]}]}, instance)


def test_import_wellplate_spreadsheet(instance_with_collection, tmp_path):
    ic = instance_with_collection
    instance = ic['instance']
    made = _plate(ic, 2, 2)
    template = instance.get_wellplate(made['id']).download_template(str(tmp_path / 'template.xlsx'))
    with zipfile.ZipFile(template) as z:
        text = ' '.join(z.read(n).decode('utf-8', 'ignore') for n in z.namelist() if n.endswith('.xml'))
    positions = list(dict.fromkeys(re.findall(r'>([A-Z]{1,2}[0-9]{1,3})<', text)))
    assert len(positions) == 4
    path = tmp_path / 'readouts.xlsx'
    _xlsx(str(path), [['Position', 'Sample', 'External Compound Label/ID', 'Smiles', 'Molarity', 'OD_Value', 'OD_Unit']]
          + [[pos, '', '', '', 0, 10 * (i + 1), 'nm'] for i, pos in enumerate(positions)])
    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('import_wellplate_spreadsheet', {'id': made['id'], 'path': str(path)}, instance)
    got = run_tool('import_wellplate_spreadsheet', {'id': made['id'], 'path': str(path), 'confirm': True}, instance)
    assert got['readout_titles'] == ['OD']
    assert {w['position']: w['readouts'][0]['value'] for w in got['wells']} == {
        re.sub(r'(?<=[A-Z])0+', '', p): 10 * (i + 1) for i, p in enumerate(positions)}
    assert any(a['filename'] == 'readouts.xlsx' for a in got['attachments'])


def test_edit_screen_contents(instance_with_collection):
    ic = instance_with_collection
    instance = ic['instance']
    p1, p2 = _plate(ic, name='p1'), _plate(ic, name='p2')
    plan = ic['main_collection'].new_research_plan()
    plan.save()
    screen = ic['main_collection'].new_screen()
    screen.properties['name'] = 'scr'
    screen.save()
    r = run_tool('edit_screen_contents', {'id': screen.id, 'add_wellplate_ids': [p1['id'], p2['id']],
                                          'add_research_plan_ids': [plan.id],
                                          'component_graph': {'nodes': [{'id': 'n1'}], 'edges': []}}, instance)
    assert r['wellplate_ids'] == [p1['id'], p2['id']] and r['research_plan_ids'] == [plan.id]
    again = instance.get_screen(screen.id)
    assert set(again.wellplate_ids) == {p1['id'], p2['id']} and again.research_plan_ids == [plan.id]
    assert again.properties['component_graph_data']['nodes'][0]['id'] == 'n1'
    r = run_tool('edit_screen_contents', {'id': screen.id, 'remove_wellplate_ids': [p1['id']],
                                          'remove_research_plan_ids': [plan.id]}, instance)
    again = instance.get_screen(screen.id)
    assert again.wellplate_ids == [p2['id']] and again.research_plan_ids == []
    assert again.properties['component_graph_data']['nodes'][0]['id'] == 'n1'   # graph untouched
    assert instance.get_wellplate(p1['id']).id == p1['id']                      # unlinking keeps the wellplate
