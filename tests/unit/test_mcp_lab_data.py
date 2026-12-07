"""Offline tests of the lab-data tools (M4.2): rendering, schemas and the helpers behind the snippets."""
from types import SimpleNamespace

import pytest
from _mcp_tool_checks import HOSTILE, check_hostile, check_invalid, check_module, check_renders

from chemotion_api.elements.abstract_element import Analyses, AnalysesList
from chemotion_api.mcp import catalog
from chemotion_api.mcp.data import lab_data as data
from chemotion_api.mcp.tools.lab_data import TOOLS

REC = {'type': 'sample', 'id': 4, 'analysis_id': 7}
VENDOR = {'sample_id': 3, 'source': 'vendor', 'vendor': 'Merck', 'product_number': 'E7023', 'cas': '64-17-5',
          'sds_link': 'https://www.sigmaaldrich.com/sds/x'}
PDF = {'sample_id': 3, 'source': 'pdf', 'vendor': 'Thermofisher', 'product_number': 'A1-2', 'path': '/tmp/a.pdf'}

ALL_VALID = [
    ('get_spectrum', REC),
    ('get_spectrum', REC | {'dataset_id': 9, 'include_files': True}),
    ('get_spectrum', {'type': 'generic', 'generic_name': 'wrk', 'id': 4, 'analysis_id': 7}),
    ('get_safety_data', {'sample_ids': [1, 2]}),
    ('get_safety_data', {'sample_ids': [1], 'extract': True}),
    ('save_safety_sheet', VENDOR),
    ('save_safety_sheet', PDF),
    ('save_safety_sheet', PDF | {'cas': '64-17-5', 'product_link': 'https://x.org/p'}),
]

INVALID = [
    ('get_spectrum', {'type': 'sample', 'id': 4}),
    ('get_spectrum', REC | {'dataset_id': 0}),
    ('get_spectrum', REC | {'include_files': 'yes'}),
    ('get_spectrum', {'type': 'generic', 'id': 4, 'analysis_id': 7}),
    ('get_safety_data', {}),
    ('get_safety_data', {'sample_ids': []}),
    ('get_safety_data', {'sample_ids': list(range(1, 27))}),
    ('get_safety_data', {'sample_ids': [1, 1]}),
    ('save_safety_sheet', {k: v for k, v in VENDOR.items() if k != 'cas'}),
    ('save_safety_sheet', {k: v for k, v in VENDOR.items() if k != 'sds_link'}),
    ('save_safety_sheet', VENDOR | {'path': '/a.pdf'}),
    ('save_safety_sheet', VENDOR | {'sds_link': 'http://insecure.example/a.pdf'}),
    ('save_safety_sheet', VENDOR | {'cas': 'ethanol'}),
    ('save_safety_sheet', VENDOR | {'vendor': 'Acme'}),
    ('save_safety_sheet', {k: v for k, v in PDF.items() if k != 'path'}),
    ('save_safety_sheet', PDF | {'sds_link': 'https://x.org/a.pdf'}),
    ('save_safety_sheet', PDF | {'product_number': '../etc'}),
    ('save_safety_sheet', PDF | {'source': 'zip'}),
]

HOSTILE_ARGS = [
    ('get_spectrum', {'type': 'generic', 'generic_name': HOSTILE, 'id': 4, 'analysis_id': 7}),
    ('save_safety_sheet', PDF | {'path': HOSTILE, 'product_link': 'https://' + HOSTILE}),
    ('save_safety_sheet', VENDOR | {'sds_link': 'https://' + HOSTILE, 'product_number': HOSTILE}),
    ('save_safety_sheet', VENDOR | {'cas': HOSTILE}),
]


def test_module():
    check_module(TOOLS, {'get_spectrum': 'read', 'get_safety_data': 'read', 'save_safety_sheet': 'write'}, 'M4.2')


def test_the_description_says_there_is_no_signal_word():
    text = catalog.registry()['get_safety_data'].description
    assert 'signal word' in text and 'stores no signal word' in text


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
    vendor = catalog.call('save_safety_sheet', VENDOR)
    assert vendor.splitlines()[1:] == [
        'from chemotion_api.mcp.data import lab_data',
        'sample = instance.get_sample(3)',
        'chemical = sample.get_chemical()',
        "lab_data.set_vendor_info(chemical, '64-17-5', 'merckProductInfo', {'vendor': 'Merck', "
        "'sdsLink': 'https://www.sigmaaldrich.com/sds/x', 'productNumber': 'E7023'})",
        "chemical = sample.save_vendor_safety_sheet(chemical, 'merckProductInfo')",
        'result = lab_data.written(sample, chemical)']
    pdf = catalog.call('save_safety_sheet', PDF | {'cas': '64-17-5'})
    assert "sample.attach_safety_sheet('/tmp/a.pdf', 'Thermofisher', 'alfaProductInfo', {'productNumber': 'A1-2'}, " \
           "cas='64-17-5')" in pdf
    assert 'include_files=True' in catalog.call('get_spectrum', REC | {'include_files': True})
    assert 'extract=True' in catalog.call('get_safety_data', {'sample_ids': [1], 'extract': True})


# ---- helpers

def _analysis():
    ds = {'id': 9, 'name': 'a.jdx', 'description': '', 'container_type': 'dataset', 'extended_metadata': {},
          'dataset': None, 'attachments': [
              {'id': 1, 'filename': 'a.jdx', 'aasm_state': 'idle', 'content_type': 'x', 'filesize': 5, 'thumb': True},
              {'id': 2, 'filename': 'a.peak.jdx', 'aasm_state': 'idle'},
              {'id': 3, 'filename': 'a.edit.jdx', 'aasm_state': 'idle'},
              {'id': 4, 'filename': 'a.png', 'aasm_state': 'non_jcamp'}]}
    return Analyses({'id': 7, 'name': 'NMR', 'description': '', 'extended_metadata': {
        'kind': '1H', 'status': 'ok', 'content': {'ops': [{'insert': 'peaks\n'}]}}, 'children': [ds]}, object())


MOLECULE = {'cano_smiles': 'CCO', 'inchikey': 'KEY', 'sum_formular': 'C2H6O', 'molecular_weight': 46.07,
            'names': ['ethanol']}


def _record(kind='sample'):
    analyses = AnalysesList(object())
    analyses.append(_analysis())
    json_data = ({'molecule': MOLECULE} if kind == 'sample' else
                 {'products': [{'short_label': 'P', 'molecule': MOLECULE}], 'starting_materials': [], 'reactants': [],
                  'solvents': []} if kind == 'reaction' else {})
    return SimpleNamespace(element_type=kind, id=4, short_label='L-1', analyses=analyses, json_data=json_data)


def test_structure_of_each_record_kind():
    assert data.structure(_record('sample')) == {'smiles': 'CCO', 'inchikey': 'KEY', 'formula': 'C2H6O',
                                                 'molecular_weight': 46.07, 'names': ['ethanol']}
    (material,) = data.structure(_record('reaction'))['materials']
    assert material['role'] == 'products' and material['short_label'] == 'P' and material['smiles'] == 'CCO'
    assert data.structure(_record('wellplate')) is None


def test_spectrum_flags_the_files():
    out = data.spectrum(_record(), 7)
    assert (out['type'], out['id'], out['short_label'], out['kind'], out['content']) == ('sample', 4, 'L-1', '1H', 'peaks')
    flags = {a['filename']: (a['is_jcamp'], a['is_peak'], a['is_edited']) for a in out['datasets'][0]['attachments']}
    assert flags == {'a.jdx': (True, False, False), 'a.peak.jdx': (True, True, False),
                     'a.edit.jdx': (True, False, True), 'a.png': (False, False, False)}
    with pytest.raises(LookupError):
        data.spectrum(_record(), 8)
    with pytest.raises(LookupError, match='dataset 5'):
        data.spectrum(_record(), 7, dataset_id=5)


def test_spectrum_file_download_goes_through_the_client(monkeypatch):
    monkeypatch.setattr(Analyses, '_load_image', lambda self, file_id: f'bytes-{file_id}'.encode())
    out = data.spectrum(_record(), 7, include_files=True)
    got = {a['filename']: a.get('content') for a in out['datasets'][0]['attachments']}
    assert got == {'a.jdx': b'bytes-1', 'a.peak.jdx': b'bytes-2', 'a.edit.jdx': b'bytes-3', 'a.png': None}


class _Chemical:
    def __init__(self, cas='64-17-5', data=None, exists=True):
        self.cas, self.data, self.exists = cas, data or {}, exists

    @property
    def safety_sheets(self):
        return [p for e in self.data.get('safetySheetPath') or [] for p in e.values()]


class _Sample:
    def __init__(self, sid, chemical, json_data=None):
        self.id, self.short_label, self.name = sid, f'S-{sid}', 'n'
        self.json_data = json_data or {'molecule': {'cas': ['64-17-5']}, 'melting_point': '(-115...-114)',
                                       'boiling_point': '(,)', 'density': 0.79,
                                       'xref': {'flash_point': {'value': 13, 'unit': '°C'}}}
        self._chemical = chemical

    def load(self):
        pass

    def get_chemical(self):
        if isinstance(self._chemical, Exception):
            raise self._chemical
        return self._chemical


def test_safety_data_rows():
    sheets = [{'k': '/safety_sheets/Merck/E.pdf'}]
    chem = _Chemical(data={'vendor': 'Merck', 'safetyPhrases': {'pictograms': ['GHS02']}, 'safetySheetPath': sheets})
    samples = {1: _Sample(1, chem), 2: _Sample(2, _Chemical(cas=None, exists=False)),
               3: _Sample(3, PermissionError('no access'))}
    extracted = []
    instance = SimpleNamespace(get_sample=samples.get,
                               extract_safety_sheet=lambda p: extracted.append(p) or {'h_statements': ['H225']})
    one, two, three = data.safety_data(instance, [1, 2, 3], extract=True)
    assert one['cas'] == '64-17-5' and one['vendor'] == 'Merck' and one['safety_sheets'] == ['/safety_sheets/Merck/E.pdf']
    assert one['safety_phrases'] == {'pictograms': ['GHS02']} and one['extracted'] == {
        '/safety_sheets/Merck/E.pdf': {'h_statements': ['H225']}}
    assert one['physical']['melting_point'] == '-115--114'
    assert one['physical']['boiling_point'] is None and one['physical']['flash_point'] == {'value': 13, 'unit': '°C'}
    assert two['cas'] == '64-17-5' and two['has_chemical_record'] is False and two['safety_phrases'] is None
    assert three['error'] == 'no access' and 'cas' not in three and three['physical']['density'] == 0.79
    assert extracted == ['/safety_sheets/Merck/E.pdf']
    assert 'extracted' not in data.safety_data(instance, [1])[0]


def test_extraction_failures_are_reported_per_file():
    chem = _Chemical(data={'safetySheetPath': [{'a': '/p1.pdf'}, {'b': '/p2.pdf'}]})

    def extract(path):
        if path == '/p1.pdf':
            raise ValueError('scanned PDF')
        raise ConnectionError('503')

    instance = SimpleNamespace(get_sample=lambda i: _Sample(i, chem), extract_safety_sheet=extract)
    (row,) = data.safety_data(instance, [1], extract=True)
    assert row['extracted'] == {'/p1.pdf': {'error': 'scanned PDF'}, '/p2.pdf': {'error': '503'}}


def test_set_vendor_info_checks_what_the_server_needs():
    chem = _Chemical(cas=None)
    info = {'vendor': 'Merck', 'sdsLink': 'https://x/a.pdf', 'productNumber': 'E1'}
    data.set_vendor_info(chem, '64-17-5', 'merckProductInfo', info)
    assert chem.cas == '64-17-5' and chem.data['merckProductInfo'] == info and chem.data['merckProductInfo'] is not info
    with pytest.raises(ValueError, match='sdsLink'):
        data.set_vendor_info(chem, '64-17-5', 'merckProductInfo', {'vendor': 'Merck', 'productNumber': 'E1'})
    assert data.written(SimpleNamespace(id=3), _Chemical(data={'safetySheetPath': [{'a': '/x.pdf'}]})) == {
        'sample_id': 3, 'cas': '64-17-5', 'safety_sheets': ['/x.pdf']}
