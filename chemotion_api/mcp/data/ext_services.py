"""Plain-data helpers for the optional-service tools (M8.2): SciFinder-n, compute tasks, sample tasks, spectra."""
from __future__ import annotations

import os
from typing import Any

from chemotion_api import Instance
from chemotion_api.compute import ComputeTask
from chemotion_api.mcp.data.common import plain
from chemotion_api.sample_tasks import STATUSES, SampleTask
from chemotion_api.scifinder import ScifinderCredential
from chemotion_api.spectra import SpectrumFile


def credential_row(credential: ScifinderCredential | None) -> dict[str, Any]:
    """``{'present', 'id', 'expires_at', 'updated_at'}`` of the stored SciFinder-n credential; the tokens are
    never returned. ``present`` is false (and the rest ``None``) when none is stored."""
    if credential is None:
        return {'present': False, 'id': None, 'expires_at': None, 'updated_at': None}
    return {'present': credential.present, 'id': credential.id, 'expires_at': credential.expires_at,
            'updated_at': credential.updated_at}


def compute_task_row(task: ComputeTask) -> dict[str, Any]:
    """``{'id', 'sample_id', 'status', 'results'}`` of a compute task; ``results`` holds the computed properties
    it has so far."""
    return {'id': task.id, 'sample_id': task.sample_id, 'status': task.status, 'results': plain(task.results)}


def compute_tasks(instance: Instance, sample_id: int | None = None) -> list[dict[str, Any]]:
    """The user's compute tasks as :func:`compute_task_row` rows, newest first; ``sample_id`` keeps one sample's."""
    return [compute_task_row(t) for t in instance.compute_tasks() if sample_id is None or t.sample_id == sample_id]


def find_compute_task(instance: Instance, task_id: int) -> ComputeTask:
    """One of the user's compute tasks.

    :raises LookupError: if there is none with that id.
    """
    for task in instance.compute_tasks():
        if task.id == task_id:
            return task
    raise LookupError(f'You have no compute task {task_id}.')


def submit_compute_task(instance: Instance, sample_id: int) -> dict[str, Any]:
    """Send the sample's molecule to the compute server: ``{'action': 'submit', 'sample_id', 'task'}``; ``task`` is
    the new task's row, or ``None`` when the server has not listed it yet (look in the task list)."""
    task = instance.submit_compute_task(instance.get_sample(sample_id))
    return {'action': 'submit', 'sample_id': sample_id, 'task': compute_task_row(task) if task else None}


def sample_task_row(task: SampleTask) -> dict[str, Any]:
    """``{'id', 'description', 'sample_id', 'required_scan_results', 'done', 'result_value', 'result_unit',
    'scan_results'}`` of a weighing task."""
    return {'id': task.id, 'description': task.description, 'sample_id': task.sample_id,
            'required_scan_results': task.required_scan_results, 'done': task.done,
            'result_value': task.result_value, 'result_unit': task.result_unit,
            'scan_results': plain(task.scan_results)}


def sample_tasks(instance: Instance, status: str = 'open') -> list[dict[str, Any]]:
    """The user's weighing tasks of one status as :func:`sample_task_row` rows, newest first."""
    return [sample_task_row(t) for t in instance.sample_tasks(status)]


def find_sample_task(instance: Instance, task_id: int) -> SampleTask:
    """One of the user's weighing tasks, whatever its status.

    :raises LookupError: if there is none with that id.
    """
    for status in STATUSES:
        for task in instance.sample_tasks(status):
            if task.id == task_id:
                return task
    raise LookupError(f'You have no sample task {task_id}.')


def spectrum_row(spectrum: SpectrumFile) -> dict[str, Any]:
    """``{'id', 'state', 'predictions', 'size'}`` of a spectrum file the service wrote: the new attachment's id,
    its state, the prediction and the size of its content in bytes (the content stays in the ELN)."""
    return {'id': spectrum.id, 'state': spectrum.state, 'predictions': plain(spectrum.predictions),
            'size': len(spectrum.content) if spectrum.content else 0}


def infer_row(inferred: tuple[SpectrumFile, Any]) -> dict[str, Any]:
    """``{'spectrum': spectrum_row, 'predict'}`` of an inference."""
    spectrum, predict = inferred
    return {'spectrum': spectrum_row(spectrum), 'predict': plain(predict)}


def lcms_row(page: dict[str, Any]) -> dict[str, Any]:
    """An LC-MS mass spectrum page: its fields as plain data and ``content`` as the bytes of the JCAMP-DX file."""
    return {k: (v if k == 'content' else plain(v)) for k, v in page.items()}


def convert_to_files(instance: Instance, file_path: str, output_dir: str, mass: float = 0,
                     molfile: str | None = None) -> dict[str, Any]:
    """Convert a measurement file to JCAMP-DX with the spectra service and write the result and its image next to
    each other in ``output_dir`` (made if missing) as ``<name>.jdx`` and ``<name>.png``; nothing is stored in
    the ELN. Returns ``{'jcamp': path, 'image': path}``.

    :raises FileExistsError: if either file is already there (nothing is overwritten).
    """
    stem = os.path.splitext(os.path.basename(file_path))[0]
    jcamp_path = os.path.join(output_dir, stem + '.jdx')
    image_path = os.path.join(output_dir, stem + '.png')
    for path in (jcamp_path, image_path):
        if os.path.exists(path):
            raise FileExistsError(path)
    jcamp, image = instance.spectra().convert(file_path, mass, molfile)
    os.makedirs(output_dir, exist_ok=True)
    for path, content in ((jcamp_path, jcamp), (image_path, image)):
        with open(path, 'xb') as f:
            f.write(content)
    return {'jcamp': jcamp_path, 'image': image_path}
