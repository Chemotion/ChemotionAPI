"""Offline tests of the optional-service tools (M8.2): schemas, rendering, effect classes, confirm and helpers."""
import ast
from types import SimpleNamespace

import pytest

from chemotion_api.compute import ComputeTask
from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments, UnknownTool
from chemotion_api.mcp.data import ext_services as data
from chemotion_api.mcp.tools.ext_services import TOOLS
from chemotion_api.sample_tasks import SampleTask
from chemotion_api.scifinder import ScifinderCredential
from chemotion_api.spectra import SpectrumFile

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '
NAMES = ['scifinder_search', 'predict_reaction', 'simulate_nmr', 'compute_tasks', 'sample_tasks', 'list_instruments',
         'spectra_process']
EFFECTS = {'scifinder_search': 'read', 'predict_reaction': 'read', 'simulate_nmr': 'read',
           'compute_tasks': 'destructive', 'sample_tasks': 'destructive', 'list_instruments': 'read',
           'spectra_process': 'destructive'}

CASES = [
    ('scifinder_search', {'action': 'credential'}, 'read'),
    ('scifinder_search', {'action': 'search', 'structure': 'mol'}, 'read'),
    ('scifinder_search', {'action': 'search', 'structure': 'mol', 'search_for': 'reactions',
                          'structure_type': 'rxnfile'}, 'read'),
    ('predict_reaction', {'direction': 'products', 'smiles': ['CCO', 'CC(=O)O']}, 'read'),
    ('predict_reaction', {'direction': 'reactants', 'smiles': ['CCOC(C)=O']}, 'read'),
    ('simulate_nmr', {'molecule_id': 4}, 'read'),
    ('compute_tasks', {'action': 'list'}, 'read'),
    ('compute_tasks', {'action': 'list', 'sample_id': 3}, 'read'),
    ('compute_tasks', {'action': 'check', 'task_id': 8}, 'write'),
    ('compute_tasks', {'action': 'submit', 'sample_id': 3}, 'write'),
    ('compute_tasks', {'action': 'revoke', 'task_id': 8, 'confirm': True}, 'destructive'),
    ('compute_tasks', {'action': 'delete', 'task_id': 8, 'confirm': True}, 'destructive'),
    ('sample_tasks', {'action': 'list'}, 'read'),
    ('sample_tasks', {'action': 'list', 'status': 'done'}, 'read'),
    ('sample_tasks', {'action': 'create'}, 'write'),
    ('sample_tasks', {'action': 'create', 'sample_id': 3, 'description': 'weigh', 'required_scan_results': 2},
     'write'),
    ('sample_tasks', {'action': 'update', 'task_id': 5, 'description': 'd'}, 'write'),
    ('sample_tasks', {'action': 'update', 'task_id': 5, 'sample_id': 3}, 'write'),
    ('sample_tasks', {'action': 'add_scan', 'task_id': 5, 'file_path': '/tmp/s.png', 'value': 1.5, 'unit': 'g',
                      'title': 't'}, 'write'),
    ('sample_tasks', {'action': 'delete', 'task_id': 5, 'confirm': True}, 'destructive'),
    ('list_instruments', {}, 'read'),
    ('list_instruments', {'kind': 'samples'}, 'read'),
    ('spectra_process', {'action': 'nmrium_url'}, 'read'),
    ('spectra_process', {'action': 'lcms_page', 'attachment_id': 2, 'retention_time': 1.5, 'polarity': 'positive'},
     'read'),
    ('spectra_process', {'action': 'convert', 'file_path': '/tmp/a.fid', 'output_dir': '/tmp/out', 'mass': 100.5,
                         'molfile': 'mol'}, 'read'),
    ('spectra_process', {'action': 'save', 'attachment_id': 2, 'params': {'peaks_str': '7.26,100', 'thres': 5}},
     'write'),
    ('spectra_process', {'action': 'infer', 'attachment_id': 2}, 'write'),
    ('spectra_process', {'action': 'regenerate_edited', 'edited_ids': [2, 3], 'molfile': 'mol'}, 'write'),
    ('spectra_process', {'action': 'combine', 'attachment_ids': [2, 3], 'front_index': 1, 'extras': 'e'}, 'write'),
    ('spectra_process', {'action': 'regenerate', 'original_ids': [2], 'generated_ids': [3], 'confirm': True},
     'destructive'),
]

INVALID = [
    ('scifinder_search', {}), ('scifinder_search', {'action': 'search'}),
    ('scifinder_search', {'action': 'search', 'structure': 'm', 'structure_type': 'smiles'}),
    ('scifinder_search', {'action': 'search', 'structure': 'm', 'search_for': 'a b'}),
    ('scifinder_search', {'action': 'credential', 'structure': 'm'}),
    ('predict_reaction', {'direction': 'products'}), ('predict_reaction', {'direction': 'both', 'smiles': ['C']}),
    ('predict_reaction', {'direction': 'products', 'smiles': []}),
    ('predict_reaction', {'direction': 'products', 'smiles': ['']}),
    ('predict_reaction', {'direction': 'products', 'smiles': ['C'] * 21}),
    ('simulate_nmr', {}), ('simulate_nmr', {'molecule_id': 0}), ('simulate_nmr', {'molecule_id': '4'}),
    ('compute_tasks', {'action': 'check'}), ('compute_tasks', {'action': 'submit'}),
    ('compute_tasks', {'action': 'revoke', 'task_id': 8}), ('compute_tasks', {'action': 'delete', 'task_id': 8}),
    ('compute_tasks', {'action': 'delete', 'task_id': 8, 'confirm': False}),
    ('compute_tasks', {'action': 'check', 'task_id': 8, 'confirm': True}),
    ('sample_tasks', {'action': 'list', 'status': 'closed'}), ('sample_tasks', {'action': 'update', 'task_id': 5}),
    ('sample_tasks', {'action': 'add_scan', 'task_id': 5, 'file_path': 'f', 'value': 1}),
    ('sample_tasks', {'action': 'create', 'required_scan_results': 0}),
    ('sample_tasks', {'action': 'delete', 'task_id': 5}),
    ('sample_tasks', {'action': 'add_scan', 'task_id': 5, 'file_path': 'f', 'value': 'x', 'unit': 'g'}),
    ('list_instruments', {'kind': 'vessels'}), ('list_instruments', {'kind': 1}), ('list_instruments', {'x': 1}),
    ('spectra_process', {'action': 'save'}),
    ('spectra_process', {'action': 'save', 'attachment_id': 2, 'params': {}}),
    ('spectra_process', {'action': 'save', 'attachment_id': 2, 'params': {'not_a_param': 'x'}}),
    ('spectra_process', {'action': 'lcms_page', 'attachment_id': 2}),
    ('spectra_process', {'action': 'lcms_page', 'attachment_id': 2, 'retention_time': 1, 'polarity': 'both'}),
    ('spectra_process', {'action': 'convert', 'file_path': 'f'}),
    ('spectra_process', {'action': 'combine', 'attachment_ids': []}),
    ('spectra_process', {'action': 'combine', 'attachment_ids': [1, 1]}),
    ('spectra_process', {'action': 'regenerate', 'original_ids': [2]}),
    ('spectra_process', {'action': 'regenerate', 'original_ids': [], 'confirm': True}),
    ('spectra_process', {'action': 'regenerate', 'original_ids': [2], 'confirm': 1}),
    ('spectra_process', {'action': 'infer', 'attachment_id': 2, 'confirm': True}),
]

HOSTILE_ARGS = [
    ('scifinder_search', {'action': 'search', 'structure': HOSTILE}),
    ('predict_reaction', {'direction': 'products', 'smiles': [HOSTILE]}),
    ('sample_tasks', {'action': 'create', 'description': HOSTILE}),
    ('sample_tasks', {'action': 'update', 'task_id': 5, 'description': 'sample_id=1 ' + HOSTILE}),
    ('sample_tasks', {'action': 'add_scan', 'task_id': 5, 'file_path': HOSTILE, 'value': 1, 'unit': 'g',
                      'title': HOSTILE}),
    ('spectra_process', {'action': 'save', 'attachment_id': 2, 'params': {'peaks_str': HOSTILE}}),
    ('spectra_process', {'action': 'convert', 'file_path': HOSTILE, 'output_dir': HOSTILE, 'molfile': HOSTILE}),
    ('spectra_process', {'action': 'combine', 'attachment_ids': [2], 'extras': HOSTILE}),
]


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


def test_module_exports_the_m8_2_tools():
    assert [t.name for t in TOOLS] == NAMES
    assert {t.work_package for t in TOOLS} == {'M8.2'}
    assert all(t.extended for t in TOOLS)
    assert {t.name: t.effect for t in TOOLS} == EFFECTS
    registry = catalog.registry()
    assert all(registry[t.name] is t for t in TOOLS)
    assert all(t.description.strip().endswith('.') and t.input_schema['additionalProperties'] is False for t in TOOLS)


def test_tools_are_offered_only_with_extended_tools():
    catalog.set_extended(False)
    assert not set(NAMES) & set(catalog.active())
    with pytest.raises(UnknownTool):
        catalog.call('list_instruments', {})
    catalog.set_extended(True)
    assert set(NAMES) <= set(catalog.active())


def test_descriptions_state_the_service_requirement():
    for tool in TOOLS:
        assert 'Needs' in tool.description, tool.name
    needs = {t.name: t.description for t in TOOLS}
    assert 'SciFinder-n to be configured' in needs['scifinder_search']
    assert 'inference server' in needs['predict_reaction']
    assert 'compute server to be configured' in needs['compute_tasks']
    assert 'weighing tasks to be enabled' in needs['sample_tasks']
    assert 'ChemSpectra service to be configured' in needs['spectra_process']


def test_every_action_has_a_case():
    for tool in TOOLS:
        selector = tool.input_schema['properties'].get('action')
        if selector:
            assert {a['action'] for n, a, _ in CASES if n == tool.name} == set(selector['enum']), tool.name


@pytest.mark.parametrize('name, args, effect', CASES)
def test_valid_arguments_render_conformant_source(name, args, effect):
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert source == catalog.call(name, args)
    lines = source.splitlines()
    assert lines[0].endswith(f' {name} ({effect})')
    assert lines[1].startswith('# Effect:') == (effect == 'destructive')
    assert ('confirm' in args) == (effect == 'destructive')


@pytest.mark.parametrize('name, args, effect', [c for c in CASES if c[2] == 'destructive'])
def test_destructive_actions_fail_without_confirm(name, args, effect):
    with pytest.raises(InvalidArguments, match='confirm'):
        catalog.call(name, {k: v for k, v in args.items() if k != 'confirm'})
    with pytest.raises(InvalidArguments, match='confirm'):
        catalog.call(name, {**args, 'confirm': False})


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments_are_rejected(name, args):
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


@pytest.mark.parametrize('name, args', HOSTILE_ARGS)
def test_hostile_strings_stay_inside_literals(name, args):
    try:
        source = catalog.call(name, args)
    except InvalidArguments:
        return
    tree = ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert not any(isinstance(n, ast.Import) for n in tree.body)
    assert [n for n in tree.body if isinstance(n, ast.Expr) and not isinstance(n.value, ast.Call)] == []
    assert 'os' not in {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}


def test_update_maps_the_sample_argument_without_touching_text():
    source = catalog.call('sample_tasks', {'action': 'update', 'task_id': 5, 'sample_id': 3,
                                           'description': 'sample_id=9'})
    assert "task.update(description='sample_id=9', sample=3)" in source


def test_snippets_read_as_described():
    assert catalog.call('predict_reaction', {'direction': 'reactants', 'smiles': ['CC']}).splitlines()[1:] == [
        'from chemotion_api.mcp.data import ext_services',
        "result = ext_services.plain(instance.predict_reactants(['CC']))"]
    assert catalog.call('spectra_process', {'action': 'regenerate', 'original_ids': [2], 'generated_ids': [3],
                                            'confirm': True}).splitlines()[1] == (
        '# Effect: deletes the generated spectra [3] and queues the originals [2] for conversion again; the '
        'deleted files cannot be restored through the web UI.')
    assert catalog.call('list_instruments', {}).splitlines()[1:] == ["result = instance.instruments('all')"]


# --- helpers ------------------------------------------------------------------------------------------------------

def test_credential_row_never_carries_tokens():
    assert data.credential_row(None) == {'present': False, 'id': None, 'expires_at': None, 'updated_at': None}
    cred = ScifinderCredential(3, 'e', 'u', access_token='SECRET', refresh_token='SECRET2')
    row = data.credential_row(cred)
    assert row == {'present': True, 'id': 3, 'expires_at': 'e', 'updated_at': 'u'}
    assert 'SECRET' not in str(row)


def test_compute_task_helpers():
    tasks = [ComputeTask.from_json({'id': 1, 'sample_id': 3, 'status': 'success', 'homo': -1.5, 'lumo': None}),
             ComputeTask.from_json({'id': 2, 'sample_id': 4, 'status': 'pending'})]
    instance = SimpleNamespace(compute_tasks=lambda: tasks)
    assert data.compute_tasks(instance) == [
        {'id': 1, 'sample_id': 3, 'status': 'success', 'results': {'homo': -1.5}},
        {'id': 2, 'sample_id': 4, 'status': 'pending', 'results': {}}]
    assert [r['id'] for r in data.compute_tasks(instance, 4)] == [2]
    assert data.find_compute_task(instance, 2) is tasks[1]
    with pytest.raises(LookupError):
        data.find_compute_task(instance, 9)


def test_submit_compute_task_reports_an_unlisted_task():
    seen = []
    instance = SimpleNamespace(get_sample=lambda i: SimpleNamespace(id=i),
                               submit_compute_task=lambda s: seen.append(s.id))
    assert data.submit_compute_task(instance, 3) == {'action': 'submit', 'sample_id': 3, 'task': None}
    assert seen == [3]


def test_sample_task_helpers_search_every_status():
    by_status = {'open': [SampleTask.from_json({'id': 1, 'sample_id': None})],
                 'with_missing_scan_results': [],
                 'done': [SampleTask.from_json({'id': 2, 'sample_id': 3, 'done': True, 'result_value': 1.5,
                                                'result_unit': 'g', 'description': 'w'})]}
    instance = SimpleNamespace(sample_tasks=lambda status='open': by_status[status])
    assert data.find_sample_task(instance, 2).id == 2
    with pytest.raises(LookupError):
        data.find_sample_task(instance, 3)
    assert data.sample_tasks(instance, 'done') == [
        {'id': 2, 'description': 'w', 'sample_id': 3, 'required_scan_results': 1, 'done': True,
         'result_value': 1.5, 'result_unit': 'g', 'scan_results': []}]


def test_spectrum_helpers_report_sizes_not_content():
    file = SpectrumFile(id=7, content=b'abc', state='idle', predictions={'a': 1})
    assert data.spectrum_row(file) == {'id': 7, 'state': 'idle', 'predictions': {'a': 1}, 'size': 3}
    assert data.infer_row((file, {'p': 1}))['predict'] == {'p': 1}
    assert data.lcms_row({'id': 1, 'content': b'xy', 'polarity': 'positive'}) == {
        'id': 1, 'content': b'xy', 'polarity': 'positive'}


def test_convert_to_files_writes_next_to_each_other_and_never_overwrites(tmp_path):
    spectra = SimpleNamespace(convert=lambda path, mass, molfile: (b'JCAMP', b'PNG'))
    instance = SimpleNamespace(spectra=lambda: spectra)
    out = tmp_path / 'out'
    result = data.convert_to_files(instance, '/x/sample.fid', str(out), 12.5)
    assert result == {'jcamp': str(out / 'sample.jdx'), 'image': str(out / 'sample.png')}
    assert (out / 'sample.jdx').read_bytes() == b'JCAMP' and (out / 'sample.png').read_bytes() == b'PNG'
    with pytest.raises(FileExistsError):
        data.convert_to_files(instance, '/x/sample.fid', str(out))
