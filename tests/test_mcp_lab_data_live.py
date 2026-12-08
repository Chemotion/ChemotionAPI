"""Live checks of the lab-data tools (M4.2): each snippet runs against the test ELN."""
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp.catalog import InvalidArguments

JCAMP = (b'##TITLE=mcp spectrum\n##JCAMP-DX=5.01\n##DATA TYPE=NMR SPECTRUM\n##XYDATA=(X++(Y..Y))\n'
         b'1 10 20 30\n##END=\n')
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'


@pytest.fixture()
def ctx(instance_with_collection):
    return instance_with_collection['instance'], instance_with_collection['main_collection']


def _sample_with_spectrum(instance, main, tmp_path, smiles='CCO'):
    sample = main.new_sample_smiles(smiles)
    sample.save()
    sample = instance.get_sample(sample.id)
    analysis = sample.analyses.add_analyses('1H NMR')
    analysis['kind'] = '1H NMR'
    analysis['status'] = 'Confirmed'
    analysis['content'] = {'ops': [{'insert': 'δ 1.2 (t, 3H), 3.7 (q, 2H)\n'}]}
    jdx, png = tmp_path / f'{uuid.uuid4().hex[:6]}.jdx', tmp_path / 'img.txt'
    jdx.write_bytes(JCAMP)
    png.write_text('not a spectrum')
    analysis.add_dataset(str(jdx))
    analysis.add_dataset(str(png))
    sample.save_analyses()
    return sample.id, jdx.name


def test_get_spectrum(ctx, tmp_path):
    instance, main = ctx
    sample_id, jdx_name = _sample_with_spectrum(instance, main, tmp_path)
    analysis_id = instance.get_sample(sample_id).analyses[0].id
    out = run_tool('get_spectrum', {'type': 'sample', 'id': sample_id, 'analysis_id': analysis_id}, instance)
    assert (out['type'], out['id'], out['analysis_id']) == ('sample', sample_id, analysis_id)
    assert (out['kind'], out['status'], out['content']) == ('1H NMR', 'Confirmed', 'δ 1.2 (t, 3H), 3.7 (q, 2H)')
    assert out['structure']['smiles'] == 'CCO' and out['structure']['formula'] == 'C2H6O'
    assert out['structure']['inchikey'] == 'LFQSCWFLJHTTHZ-UHFFFAOYSA-N'
    by_name = {d['name']: d for d in out['datasets']}
    assert set(by_name) == {jdx_name, 'img.txt'}
    (spec,) = by_name[jdx_name]['attachments']
    assert spec['filename'] == jdx_name and spec['is_jcamp'] is True and spec['is_peak'] is False
    assert 'content' not in spec
    assert by_name['img.txt']['attachments'][0]['is_jcamp'] is False

    # one dataset, with the file's bytes
    ds_id = by_name[jdx_name]['id']
    full = run_tool('get_spectrum', {'type': 'sample', 'id': sample_id, 'analysis_id': analysis_id,
                                     'dataset_id': ds_id, 'include_files': True}, instance)
    assert [d['id'] for d in full['datasets']] == [ds_id]
    assert full['datasets'][0]['attachments'][0]['content'] == JCAMP
    other = run_tool('get_spectrum', {'type': 'sample', 'id': sample_id, 'analysis_id': analysis_id,
                                      'include_files': True}, instance)
    assert 'content' not in by_name['img.txt']['attachments'][0]
    assert all('content' not in a for d in other['datasets'] if d['name'] == 'img.txt' for a in d['attachments'])

    with pytest.raises(LookupError, match='no analysis 99999'):
        run_tool('get_spectrum', {'type': 'sample', 'id': sample_id, 'analysis_id': 99999}, instance)
    with pytest.raises(LookupError, match='no dataset 99999'):
        run_tool('get_spectrum', {'type': 'sample', 'id': sample_id, 'analysis_id': analysis_id,
                                  'dataset_id': 99999}, instance)


def test_get_spectrum_of_a_wellplate_has_no_structure(ctx):
    instance, main = ctx
    plate = main.new_wellplate()
    plate.save()
    plate = instance.get_wellplate(plate.id)
    plate.analyses.add_analyses('A')
    plate.save_analyses()
    analysis_id = instance.get_wellplate(plate.id).analyses[0].id
    out = run_tool('get_spectrum', {'type': 'wellplate', 'id': plate.id, 'analysis_id': analysis_id}, instance)
    assert out['structure'] is None and out['datasets'] == [] and out['content'] == ''


def test_get_safety_data(ctx):
    instance, main = ctx
    sample = main.new_sample_smiles('CCO')
    sample.save()
    plain = main.new_sample_smiles('C')
    plain.save()
    chem = instance.get_sample(sample.id).get_chemical()
    chem.cas = '64-17-5'
    chem.data.update({'vendor': 'Merck', 'safetyPhrases': {'pictograms': ['GHS02'], 'h_statements': {'H225': ' x'},
                                                           'p_statements': {'P210': ' y'}}})
    chem.save()
    out = run_tool('get_safety_data', {'sample_ids': [sample.id, plain.id]}, instance)
    first, second = out
    assert (first['sample_id'], first['cas'], first['vendor'], first['has_chemical_record']) == (
        sample.id, '64-17-5', 'Merck', True)
    assert first['safety_phrases']['pictograms'] == ['GHS02'] and first['safety_phrases']['h_statements'] == {'H225': ' x'}
    assert first['safety_sheets'] == [] and set(first['physical']) >= {'melting_point', 'boiling_point', 'flash_point'}
    assert 'signal_word' not in first and 'extracted' not in first
    assert (second['sample_id'], second['has_chemical_record'], second['safety_phrases']) == (plain.id, False, None)
    with pytest.raises(InvalidArguments):
        run_tool('get_safety_data', {'sample_ids': []}, instance)


def test_save_safety_sheet_from_a_pdf_and_read_back(ctx, tmp_path):
    instance, main = ctx
    sample = main.new_sample_smiles('CCO')
    sample.save()
    pdf = tmp_path / 'sds.pdf'
    pdf.write_bytes(PDF)
    out = run_tool('save_safety_sheet', {'sample_id': sample.id, 'source': 'pdf', 'vendor': 'Merck',
                                         'product_number': 'E7023', 'cas': '64-17-5', 'path': str(pdf)}, instance)
    assert out['sample_id'] == sample.id and out['cas'] == '64-17-5'
    (stored,) = out['safety_sheets']
    assert stored.startswith('/safety_sheets/Merck/')
    assert instance.get_sample(sample.id).get_chemical().safety_sheets == [stored]
    data = run_tool('get_safety_data', {'sample_ids': [sample.id]}, instance)[0]
    assert data['safety_sheets'] == [stored] and data['cas'] == '64-17-5'
    # the stored file is the one uploaded
    back = instance.download_safety_sheet(stored, str(tmp_path / 'back.pdf'))
    assert open(back, 'rb').read() == PDF
    # extraction: a text-less PDF cannot be read (or the stack has no PDF service): reported per file, not raised
    extracted = run_tool('get_safety_data', {'sample_ids': [sample.id], 'extract': True}, instance)[0]['extracted']
    assert list(extracted) == [stored] and isinstance(extracted[stored], dict)


def test_save_safety_sheet_errors(ctx, tmp_path):
    instance, main = ctx
    sample = main.new_sample_smiles('CCO')
    sample.save()
    with pytest.raises(FileNotFoundError):
        run_tool('save_safety_sheet', {'sample_id': sample.id, 'source': 'pdf', 'vendor': 'Merck',
                                       'product_number': 'E7023', 'path': str(tmp_path / 'none.pdf')}, instance)
    # a vendor sheet is downloaded by the server from an allowed vendor host; an unknown host is refused
    with pytest.raises(ConnectionError):
        run_tool('save_safety_sheet', {'sample_id': sample.id, 'source': 'vendor', 'vendor': 'Merck',
                                       'product_number': 'E7023', 'cas': '64-17-5',
                                       'sds_link': 'https://not-a-vendor.invalid/sds.pdf'}, instance)
    assert instance.get_sample(sample.id).get_chemical().safety_sheets == []
    for bad in ({'source': 'vendor'}, {'source': 'pdf'}, {'source': 'vendor', 'path': 'a.pdf'}):
        with pytest.raises(InvalidArguments):
            run_tool('save_safety_sheet', {'sample_id': sample.id, 'vendor': 'Merck', 'product_number': 'E7023',
                                           'cas': '64-17-5', **bad}, instance)
