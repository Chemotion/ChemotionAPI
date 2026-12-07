"""Plain-data helpers for the import preview and report tools (M4.3)."""
from __future__ import annotations

import os
from collections import Counter
from typing import Any

from chemotion_api import Instance
from chemotion_api.reports import Archive
from chemotion_api.utils import safe_join

#: What a local preview cannot know (told to the caller in every result).
NOT_SIMULATED = (
    "Not simulated: the server's structure toolkit (a SMILES or molfile it cannot read still ends as a row without "
    "structure), CAS number lookup (a CAS must resolve to a molecule), whether a 'sample id' names a sample you may "
    "change, unit and value coercion of amount cells, and the ELN's duplicate handling. 'would_create' means the "
    "ELN would try to create the sample, not that it will succeed.")


def import_summary(path: str, rows: list[dict[str, Any]], limit: int) -> dict[str, Any]:
    """The result of ``preview_import`` from the rows of ``chemotion_api.imports.preview_sample_file(path, limit + 1)``.

    :return: ``{'file', 'rows', 'counts', 'truncated', 'not_simulated'}``; ``rows`` are the first ``limit`` rows
        (see ``preview_sample_file``), ``counts`` the number of each ``action`` among them.
    """
    shown = rows[:limit]
    return {'file': os.path.basename(path), 'rows': shown,
            'counts': dict(Counter(r['action'] for r in shown)), 'truncated': len(rows) > limit,
            'not_simulated': NOT_SIMULATED}


def reportables(instance: Instance, sample_ids: list[int], reaction_ids: list[int]) -> list[Any]:
    """The samples then the reactions to put into a report, looked up by id."""
    return [instance.get_sample(i) for i in sample_ids] + [instance.get_reaction(i) for i in reaction_ids]


def archive_row(archive: Archive) -> dict[str, Any]:
    """A report archive as plain data: ``id``, ``file_name``, ``template``, ``extension``, ``ready`` (the file has
    been generated; a queued report has ``ready`` false), ``description`` and ``objects`` (``[{type, id}]``)."""
    return {'id': archive.id, 'file_name': archive.file_name, 'template': archive.template,
            'extension': archive.extension, 'ready': archive.downloadable,
            'description': archive.file_description,
            'objects': [{'type': o.get('type'), 'id': o.get('id')} for o in archive.objects]}


def created(archive: Archive) -> dict[str, Any]:
    """The result of ``create_report``: :func:`archive_row` plus a ``note`` that the report is queued."""
    row = archive_row(archive)
    row['note'] = ('Ready.' if row['ready'] else
                   'Queued: the server generates the file in the background (it starts after about 30 s and '
                   'takes a while). Check with list_reports (report_id) until ready is true.')
    return row


def list_reports(instance: Instance, limit: int = 20, report_id: int | None = None,
                 download_to: str | None = None) -> dict[str, Any]:
    """Your report archives, newest (highest id) first, or one by id, optionally downloaded.

    :param download_to: with ``report_id``: a file path, or an existing directory (the file is then named
        ``<file_name>.<extension>`` inside it). A report that is not ready is not downloaded.
    :return: ``{'total', 'reports': [archive_row, ...], 'downloaded_to'}``; ``downloaded_to`` is the path written,
        or ``None``.
    :raises LookupError: for a ``report_id`` that is not one of your reports.
    :raises ValueError: for ``download_to`` without ``report_id``.
    """
    if download_to is not None and report_id is None:
        raise ValueError('download_to needs report_id.')
    archives = sorted(instance.report_archives(), key=lambda a: a.id, reverse=True)
    written = None
    if report_id is not None:
        found = next((a for a in archives if a.id == report_id), None)
        if found is None:
            raise LookupError(f'No report {report_id} among your reports ({", ".join(str(a.id) for a in archives) or "none"}).')
        if download_to is not None and found.downloadable:
            target = download_to
            if os.path.isdir(target):
                name = found.file_name if found.file_name.lower().endswith('.' + found.extension) \
                    else f'{found.file_name}.{found.extension}'
                target = str(safe_join(target, name))
            written = found.download(target)
        shown = [found]
    else:
        shown = archives[:limit]
    return {'total': len(archives), 'reports': [archive_row(a) for a in shown], 'downloaded_to': written}
