"""Plain-data helpers for the analysis and file tools (M4.1): find, read and describe analyses, datasets and files."""
from __future__ import annotations

import os
from typing import Any

from chemotion_api.elements.abstract_element import Analyses, Dataset
from chemotion_api.elements.attachments import Attachment
from chemotion_api.mcp.data.common import plain
from chemotion_api.utils import quill_to_text, text_to_quill

#: The analysis fields a tool may set, as the analyses tab does.
ANALYSIS_FIELDS = ('name', 'description', 'kind', 'status', 'content', 'report')


def find(record: Any, analysis_id: int) -> Analyses:
    """The analysis of ``record`` with this database id.

    :raises LookupError: naming the ids the record has.
    """
    try:
        return record.analyses.by_id(analysis_id)
    except StopIteration:
        have = ', '.join(str(a.id) for a in record.analyses) or 'none'
        raise LookupError(f'{record.element_type} {record.id} has no analysis {analysis_id} (it has: {have}).') from None


def find_dataset(analysis: Analyses, dataset_id: int) -> Dataset:
    """The dataset of ``analysis`` with this id.

    :raises LookupError: naming the ids the analysis has.
    """
    found = next((d for d in analysis.datasets if str(d.id) == str(dataset_id)), None)
    if found is None:
        have = ', '.join(str(d.id) for d in analysis.datasets) or 'none'
        raise LookupError(f'Analysis {analysis.id} has no dataset {dataset_id} (it has: {have}).')
    return found


def find_attachment(dataset: Dataset, attachment_id: int) -> Attachment:
    """The file of ``dataset`` with this attachment id.

    :raises LookupError: naming the ids the dataset has.
    """
    found = next((a for a in dataset.attachments or [] if a.get('id') == attachment_id), None)
    if found is None:
        have = ', '.join(str(a.get('id')) for a in dataset.attachments or []) or 'none'
        raise LookupError(f'Dataset {dataset.id} has no file {attachment_id} (it has: {have}).')
    return found


def ids(record: Any) -> list[Any]:
    """The ids of the record's analyses, in order."""
    return [a.id for a in record.analyses]


def dataset_ids(analysis: Analyses) -> list[Any]:
    """The ids of the analysis' datasets, in order."""
    return [d.id for d in analysis.datasets]


def file_row(att: Any) -> dict[str, Any]:
    """One stored file as plain data: ``id``, ``filename``, ``content_type``, ``filesize``, ``aasm_state``,
    ``thumb``, ``previewable``."""
    return {'id': att.get('id'), 'filename': att.get('filename'), 'content_type': att.get('content_type'),
            'filesize': att.get('filesize'), 'aasm_state': att.get('aasm_state'), 'thumb': att.get('thumb'),
            'previewable': att.get('previewable')}


def dataset_row(dataset: Dataset) -> dict[str, Any]:
    """A dataset as plain data: ``id``, ``name``, ``description``, ``metadata`` (``{layer: {field: value}}``,
    empty when the dataset has no template) and ``files``."""
    return {'id': dataset.id, 'name': dataset.name, 'description': dataset.description,
            'metadata': plain(dict(dataset)), 'files': [file_row(a) for a in dataset.attachments or []]}


def analysis_row(analysis: Analyses) -> dict[str, Any]:
    """An analysis as plain data: ``id``, ``name``, ``description``, ``kind``, ``status``, ``report`` (whether
    it goes into reports), ``content`` (its text), ``has_preview`` and ``datasets``."""
    preview = analysis._data.get('preview_img')
    return {'id': analysis.id, 'name': analysis.get('name'), 'description': analysis.get('description'),
            'kind': analysis.get('kind'), 'status': analysis.get('status'), 'report': analysis.get('report'),
            'content': quill_to_text(analysis.get('content')),
            'has_preview': bool(isinstance(preview, dict) and preview.get('id')),
            'datasets': [dataset_row(d) for d in analysis.datasets]}


def read_all(record: Any, analysis_id: int | None = None) -> dict[str, Any]:
    """The analyses of a record (or only ``analysis_id``) as plain data.

    :return: ``{'type', 'id', 'short_label', 'analyses': [analysis_row, ...]}``
    :raises LookupError: if ``analysis_id`` is not one of the record's.
    """
    chosen = [find(record, analysis_id)] if analysis_id is not None else list(record.analyses)
    return {'type': record.element_type, 'id': record.id, 'short_label': getattr(record, 'short_label', None),
            'analyses': [analysis_row(a) for a in chosen]}


def set_fields(analysis: Analyses, fields: dict[str, Any]) -> None:
    """Set analysis fields (:data:`ANALYSIS_FIELDS`). ``content`` is plain text (stored as the Quill delta the
    ELN's editor uses) or a delta object; ``report`` a bool. Nothing is sent: save afterwards.

    :raises ValueError: for a field that is not one of them.
    """
    unknown = sorted(set(fields) - set(ANALYSIS_FIELDS))
    if unknown:
        raise ValueError(f'Unknown analysis field {", ".join(unknown)}; use {", ".join(ANALYSIS_FIELDS)}.')
    for key, value in fields.items():
        analysis[key] = text_to_quill(value) if key == 'content' and isinstance(value, str) else value


def set_datasets(analysis: Analyses, edits: list[dict[str, Any]]) -> None:
    """Apply dataset edits ``[{'dataset_id', 'name'?, 'description'?, 'metadata'?: {layer: {field: value}}}]``
    to the loaded analysis. Nothing is sent: save afterwards.

    :raises LookupError: for a dataset, layer or field the analysis does not have (naming what it has).
    """
    for edit in edits:
        dataset = find_dataset(analysis, edit['dataset_id'])
        for key in ('name', 'description'):
            if key in edit:
                dataset.json_data[key] = edit[key]
                setattr(dataset, key, edit[key])
        for layer, values in (edit.get('metadata') or {}).items():
            if layer not in dataset:
                raise LookupError(f'Dataset {dataset.id} has no metadata layer {layer!r} (it has: '
                                  f'{", ".join(map(str, dataset)) or "none; this dataset has no metadata template"}).')
            for field, value in values.items():
                if field not in dataset[layer]:
                    raise LookupError(f'Layer {layer!r} of dataset {dataset.id} has no field {field!r} (it has: '
                                      f'{", ".join(map(str, dataset[layer])) or "none"}).')
                dataset[layer][field] = value


def created(record: Any, known: list[Any]) -> dict[str, Any]:
    """The result of ``create_analysis``: the analyses that were not in ``known`` before the save."""
    new = [a for a in record.analyses if a.id not in known]
    return {'type': record.element_type, 'id': record.id, 'analyses': [{'id': a.id, 'name': a.get('name')} for a in new]}


def written(record: Any, analysis_id: int) -> dict[str, Any]:
    """The result of ``update_analysis``: ``{'type', 'id', 'analysis': {id, name, kind, status}, 'datasets': [ids]}``."""
    a = find(record, analysis_id)
    return {'type': record.element_type, 'id': record.id,
            'analysis': {'id': a.id, 'name': a.get('name'), 'kind': a.get('kind'), 'status': a.get('status')},
            'datasets': dataset_ids(a)}


def check_paths(paths: list[str]) -> list[str]:
    """The paths, after checking that each is an existing file (before anything is changed).

    :raises FileNotFoundError: naming the first that is not.
    """
    for path in paths:
        if not os.path.isfile(path):
            raise FileNotFoundError(f'No such file: {path}')
    return paths


def attached(record: Any, analysis_id: int, known: list[Any]) -> dict[str, Any]:
    """The result of ``attach_files``: the datasets (with their files) that were not in ``known`` before the save."""
    analysis = find(record, analysis_id)
    new = [d for d in analysis.datasets if d.id not in known]
    return {'type': record.element_type, 'id': record.id, 'analysis_id': analysis.id,
            'datasets': [dataset_row(d) for d in new]}


def record_file_rows(record: Any) -> list[dict[str, Any]]:
    """The files of a record's Attachments tab as plain data (see :func:`file_row`)."""
    return [file_row(a) for a in record.attachments]


def attachments_by_id(record: Any, attachment_ids: list[int]) -> list[Attachment]:
    """The record's own attachments with these ids, all or an error.

    :raises LookupError: naming the ids the record has.
    """
    have = {a.get('id'): a for a in record.attachments}
    missing = [i for i in attachment_ids if i not in have]
    if missing:
        raise LookupError(f'{record.element_type} {record.id} has no file {", ".join(map(str, missing))} '
                          f'(it has: {", ".join(map(str, have)) or "none"}).')
    return [have[i] for i in attachment_ids]


def recorded(record: Any, action: str, before: list[Any]) -> dict[str, Any]:
    """The result of ``record_files``: ``{'type', 'id', 'action', 'files'}`` with the files added (those not in
    ``before``) or the ids removed."""
    now = record_file_rows(record)
    files: list[Any]
    if action == 'add':
        files = [f for f in now if f['id'] not in before]
    else:
        files = [i for i in before if i not in {f['id'] for f in now}]
    return {'type': record.element_type, 'id': record.id, 'action': action, 'files': files}


def file_ids(record: Any) -> list[Any]:
    """The ids of the files on the record's Attachments tab."""
    return [a.get('id') for a in record.attachments]
