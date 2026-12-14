"""Issue #100: a dataset could hold only the file it was created with:
``MutableAttachments.add_file()`` raised ``NotImplementedError``. The web interface (v4.0.2,
``ContainerDatasetModalContent.handleFileDrop``) adds any number of files to a new or a saved
dataset, and the ELN stores them all."""
from types import SimpleNamespace

import pytest

from chemotion_api.elements.abstract_element import Analyses, Dataset
from chemotion_api.elements.analyses_manager import AnalysesManager

CON = SimpleNamespace(host_url='http://localhost')


@pytest.fixture
def uploads(monkeypatch):
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(AnalysesManager, 'upload_file',
                        staticmethod(lambda session, path, key: sent.append((path, key))))
    return sent


@pytest.fixture
def files(tmp_path):
    paths = []
    for name in ('run.cdf', 'run_spectra.cdf', 'method.amx'):
        p = tmp_path / name
        p.write_bytes(b'data ' + name.encode())
        paths.append(str(p))
    return paths


def _analysis() -> Analyses:
    data = AnalysesManager.build_new_analyses()
    data['name'] = 'LC-MS'
    return Analyses(data, CON)


def test_files_are_added_to_a_new_dataset(uploads, files):
    analysis = _analysis()
    ds = analysis.add_dataset(files[0])
    ds.attachments.add_file(files[1])
    ds.attachments.add_file(files[2])
    ds.save_attachments()
    assert [path for path, _ in uploads] == files
    sent = ds.json_data['attachments']
    assert [a['filename'] for a in sent] == ['run.cdf', 'run_spectra.cdf', 'method.amx']
    assert all(a['is_new'] for a in sent)
    assert [a['identifier'] for a in sent] == [key for _, key in uploads]


def test_a_file_is_added_to_a_saved_dataset(uploads, files):
    stored = {'id': 7, 'filename': 'run.cdf', 'identifier': 'old-uuid', 'is_new': False}
    ds = Dataset(CON, {'id': 12, 'name': 'run', 'attachments': [stored], 'dataset': None})
    ds.attachments.add_file(files[2])
    ds.save_attachments()
    assert [path for path, _ in uploads] == [files[2]]
    sent = ds.json_data['attachments']
    assert [a['filename'] for a in sent] == ['run.cdf', 'method.amx']
    assert sent[0]['id'] == 7 and sent[1]['is_new'] is True


def test_a_file_is_uploaded_once(uploads, files):
    ds = _analysis().add_dataset(files[0])
    ds.attachments.add_file(files[1])
    ds.save_attachments()
    ds.save_attachments()
    assert len(uploads) == 2
    assert len(ds.json_data['attachments']) == 2
