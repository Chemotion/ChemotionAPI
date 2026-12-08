"""Live checks of the optional-service tools (M8.2): each snippet runs against the test ELN as the test user.

The test stack configures no SciFinder-n credential, inference server, compute server or ChemSpectra service, and
enables no weighing tasks. Each test therefore checks what the ELN answers by itself (the tool's result or its clear
error) and runs the whole flow only where the service is there, else it skips with the reason. NMR simulation sends
structures to nmrdb.org, so it is not run live. Records the tests create live in their own collection
(``API_TEST_`` prefix of the fixture) or are removed in ``finally``.
"""
import json

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp import catalog

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


# ---- scifinder_search

def test_scifinder_credential_never_returns_tokens(logged_in_instance):
    row = run_tool('scifinder_search', {'action': 'credential'}, logged_in_instance)
    json.dumps(row)
    assert set(row) == {'present', 'id', 'expires_at', 'updated_at'}
    stored = logged_in_instance.scifinder_credential()
    assert row['present'] == (stored is not None and stored.present)


def test_scifinder_search_needs_a_credential(logged_in_instance):
    if run_tool('scifinder_search', {'action': 'credential'}, logged_in_instance)['present']:
        pytest.skip('a SciFinder-n credential is stored for the test user; the search would reach the real service')
    with pytest.raises((PermissionError, ConnectionError)):
        run_tool('scifinder_search', {'action': 'search', 'structure': '\n  mol\n\n  0  0  0  0  0  0\nM  END\n'},
                 logged_in_instance)


# ---- predict_reaction / simulate_nmr

def test_predict_reaction_reports_a_missing_inference_server(logged_in_instance):
    try:
        out = run_tool('predict_reaction', {'direction': 'products', 'smiles': ['CCO', 'CC(=O)O']}, logged_in_instance)
    except ConnectionError as e:
        assert 'inference server' in str(e) or 'prediction' in str(e)
        pytest.skip(f'the reaction prediction service is not configured on this ELN: {e}')
    json.dumps(out)


@pytest.mark.skip(reason='the ELN sends the structure to nmrdb.org; it is not called from the test suite')
def test_simulate_nmr():
    """Rendered and validated offline only (tests/unit/test_mcp_ext_services.py)."""


# ---- compute_tasks

def test_compute_tasks_list_and_a_missing_compute_server(instance_with_collection):
    instance = instance_with_collection['instance']
    rows = run_tool('compute_tasks', {'action': 'list'}, instance)
    json.dumps(rows)
    assert [r['id'] for r in rows] == [t.id for t in instance.compute_tasks()]
    sample = instance_with_collection['main_collection'].new_sample_smiles('CCO')
    sample.save()
    assert run_tool('compute_tasks', {'action': 'list', 'sample_id': sample.id}, instance) == []
    try:
        out = run_tool('compute_tasks', {'action': 'submit', 'sample_id': sample.id}, instance)
    except PermissionError as e:
        assert 'does not run computations' in str(e)
        pytest.skip(f'no compute server is configured on this ELN: {e}')
    task = out['task']
    try:
        assert out['action'] == 'submit' and out['sample_id'] == sample.id
        if task is not None:
            assert run_tool('compute_tasks', {'action': 'check', 'task_id': task['id']}, instance)['id'] == task['id']
    finally:
        if task is not None:
            run_tool('compute_tasks', {'action': 'delete', 'task_id': task['id'], 'confirm': True}, instance)


def test_compute_task_actions_name_a_missing_task(logged_in_instance):
    with pytest.raises(LookupError):
        run_tool('compute_tasks', {'action': 'check', 'task_id': 2_000_000_000}, logged_in_instance)
    with pytest.raises(LookupError):
        run_tool('compute_tasks', {'action': 'delete', 'task_id': 2_000_000_000, 'confirm': True}, logged_in_instance)


# ---- sample_tasks

def test_sample_task_lifecycle(instance_with_collection, tmp_path):
    instance = instance_with_collection['instance']
    try:
        run_tool('sample_tasks', {'action': 'list'}, instance)
    except ConnectionError as e:
        assert 'not enabled' in str(e)
        pytest.skip('weighing tasks (weighing_tasks) are not enabled on this ELN')
    sample = instance_with_collection['main_collection'].new_sample_smiles('CCO')
    sample.save()
    task = run_tool('sample_tasks', {'action': 'create', 'description': 'zz_m8_weigh', 'required_scan_results': 1},
                    instance)
    try:
        assert task['description'] == 'zz_m8_weigh' and task['done'] is False and task['sample_id'] is None
        assert task['id'] in {t['id'] for t in run_tool('sample_tasks', {'action': 'list'}, instance)}
        changed = run_tool('sample_tasks', {'action': 'update', 'task_id': task['id'], 'description': 'zz_m8_new',
                                            'sample_id': sample.id}, instance)
        assert changed['description'] == 'zz_m8_new' and changed['sample_id'] == sample.id
        scan = tmp_path / 'scale.png'
        scan.write_bytes(b'\x89PNG\r\n\x1a\n')
        out = run_tool('sample_tasks', {'action': 'add_scan', 'task_id': task['id'], 'file_path': str(scan),
                                        'value': 1.5, 'unit': 'g'}, instance)
        assert out['action'] == 'add_scan' and out['task_id'] == task['id']
        assert task['id'] in {t['id'] for t in run_tool('sample_tasks', {'action': 'list', 'status': 'done'}, instance)}
    finally:
        open_ids = {t['id'] for t in run_tool('sample_tasks', {'action': 'list'}, instance)}
        if task['id'] in open_ids:
            run_tool('sample_tasks', {'action': 'delete', 'task_id': task['id'], 'confirm': True}, instance)


def test_open_sample_task_is_deleted_and_gone(instance_with_collection):
    instance = instance_with_collection['instance']
    try:
        task = run_tool('sample_tasks', {'action': 'create', 'description': 'zz_m8_delete'}, instance)
    except ConnectionError as e:
        assert 'not enabled' in str(e)
        pytest.skip('weighing tasks (weighing_tasks) are not enabled on this ELN')
    out = run_tool('sample_tasks', {'action': 'delete', 'task_id': task['id'], 'confirm': True}, instance)
    assert out == {'action': 'delete', 'task_id': task['id']}
    with pytest.raises(LookupError):
        run_tool('sample_tasks', {'action': 'delete', 'task_id': task['id'], 'confirm': True}, instance)


# ---- list_instruments

def test_list_instruments_matches_the_client(logged_in_instance):
    names = run_tool('list_instruments', {}, logged_in_instance)
    assert names == logged_in_instance.instruments()
    assert all(isinstance(n, str) for n in names)
    for kind in ('samples', 'reactions', 'wellplates', 'screens'):
        assert run_tool('list_instruments', {'kind': kind}, logged_in_instance) == logged_in_instance.instruments(kind)


# ---- spectra_process

@pytest.fixture()
def text_attachment(instance_with_collection, tmp_path):
    path = tmp_path / 'ir.txt'
    path.write_text('not a spectrum')
    sample = instance_with_collection['main_collection'].new_sample_smiles('CCO')
    sample.analyses.add_analyses('IR').add_dataset(str(path))
    sample.save()
    sample.load()
    return sample.analyses.by_name('IR').datasets[0].attachments[0]


def test_spectra_routes_that_need_no_service(logged_in_instance, text_attachment):
    url = run_tool('spectra_process', {'action': 'nmrium_url'}, logged_in_instance)['nmrium_url']
    assert url is None or url.startswith('http')
    done = run_tool('spectra_process', {'action': 'regenerate', 'original_ids': [text_attachment.id],
                                        'confirm': True}, logged_in_instance)  # not a JCAMP root: skipped by the ELN
    assert done['original_ids'] == [text_attachment.id]
    with pytest.raises(LookupError):
        run_tool('spectra_process', {'action': 'lcms_page', 'attachment_id': text_attachment.id,
                                     'retention_time': 1.5}, logged_in_instance)


def test_spectra_convert_writes_files_when_the_service_is_there(logged_in_instance, tmp_path):
    source = tmp_path / 'sample.txt'
    source.write_text('not a spectrum')
    out_dir = tmp_path / 'out'
    try:
        out = run_tool('spectra_process', {'action': 'convert', 'file_path': str(source),
                                           'output_dir': str(out_dir)}, logged_in_instance)
    except (ConnectionError, ValueError) as e:
        pytest.skip(f'the ChemSpectra service cannot convert files on this ELN: {e}')
    assert (out_dir / 'sample.jdx').exists() and out['jcamp'] == str(out_dir / 'sample.jdx')


def test_spectra_save_needs_the_service(logged_in_instance, text_attachment):
    try:
        out = run_tool('spectra_process', {'action': 'save', 'attachment_id': text_attachment.id,
                                           'params': {'peaks_str': '7.26,100'}}, logged_in_instance)
    except (ConnectionError, ValueError) as e:
        pytest.skip(f'the ChemSpectra service cannot process spectra on this ELN: {e}')
    assert out['id']
