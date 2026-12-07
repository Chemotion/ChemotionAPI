"""Plain-data helpers for the record tools (M2.2): look records up by type, list, read, write fields."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from chemotion_api import Instance
from chemotion_api.collection import AbstractCollection
from chemotion_api.mcp.data.common import element_summary, plain
from chemotion_api.vessels import VESSEL_FIELDS, Vessel

#: The built-in element types: the ``Instance`` getter and the ``Collection`` list method of each.
BUILTIN_TYPES: dict[str, tuple[str, str]] = {
    'sample': ('get_sample', 'get_samples'),
    'reaction': ('get_reaction', 'get_reactions'),
    'research_plan': ('get_research_plan', 'get_research_plans'),
    'wellplate': ('get_wellplate', 'get_wellplates'),
    'screen': ('get_screen', 'get_screens'),
    'device_description': ('get_device_description', 'get_device_descriptions'),
    'cell_line': ('get_cell_line', 'get_cell_lines'),
    'sequence_based_macromolecule_sample': ('get_sbmm_sample', 'get_sbmm_samples'),
}


def get(instance: Instance, type: str, id: int | str, generic_name: str | None = None) -> Any:
    """One record by type and id, not loaded yet.

    ``type`` is a built-in element type, ``'vessel'`` (``id`` is its UUID string) or ``'generic'``
    (``generic_name`` is the template's klass name, e.g. ``'wrk'``).

    :raises ValueError: for an unknown type or a missing ``generic_name``.
    """
    if type in BUILTIN_TYPES:
        return getattr(instance, BUILTIN_TYPES[type][0])(id)
    if type == 'vessel':
        return instance.get_vessel(str(id))
    if type == 'generic':
        if not generic_name:
            raise ValueError("A generic element needs generic_name, the template's klass name.")
        return instance.get_generic_by_name(generic_name, int(id))
    raise ValueError(f'Unknown element type {type!r}.')


def get_many(instance: Instance, records: list[dict[str, Any]]) -> list[Any]:
    """The records ``[{'type', 'id', 'generic_name'?}, ...]``, in order, not loaded yet."""
    return [get(instance, r['type'], r['id'], r.get('generic_name')) for r in records]


def summary(record: Any) -> dict[str, Any]:
    """``{'type', 'id', 'name', 'short_label'}`` of a record, also of a vessel."""
    if isinstance(record, Vessel):
        return {'type': 'vessel', 'id': record.id, 'name': record.name, 'short_label': record.short_label}
    return element_summary(record)


def summaries(records: list[Any]) -> list[dict[str, Any]]:
    """:func:`summary` of each record."""
    return [summary(r) for r in records]


def _row(record: Any, type_name: str) -> dict[str, Any]:
    data = getattr(record, 'json_data', None) or {}
    return {'id': record.id, 'short_label': data.get('short_label') or getattr(record, 'short_label', None),
            'name': data.get('name') or getattr(record, 'name', None), 'element_type': type_name,
            'updated_at': plain(data.get('updated_at'))}


def _parse_time(text: str | None) -> datetime | None:
    if text is None:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f'Not an ISO date-time: {text!r}') from None


def list_elements(collection: AbstractCollection, type: str, page: int = 1, per_page: int = 25,
                  generic_name: str | None = None, updated_from: str | None = None,
                  updated_to: str | None = None, product_only: bool = False) -> dict[str, Any]:
    """One page of the records of a type in a collection, as compact entries.

    :return: ``{'total', 'page', 'pages', 'items': [{'id', 'short_label', 'name', 'element_type',
        'updated_at'}]}``; a vessel listing has no paging (everything is page 1).
    :raises IndexError: if the page does not exist.
    """
    if type == 'vessel':
        vessels = collection.get_vessels()
        chunk = vessels[(page - 1) * per_page: page * per_page]
        if page > 1 and not chunk:
            raise IndexError(f'There are {-(-len(vessels) // per_page)} page(s); page {page} does not exist.')
        return {'total': len(vessels), 'page': page, 'pages': max(1, -(-len(vessels) // per_page)),
                'items': [_row(v, 'vessel') for v in chunk]}
    start, end = _parse_time(updated_from), _parse_time(updated_to)
    if type == 'generic':
        if not generic_name:
            raise ValueError("A generic element needs generic_name, the template's klass name.")
        found = collection.get_generics_by_name(generic_name, per_page, end, start)
    elif type == 'sample':
        found = collection.get_samples(per_page, end, start, product_only)
    elif type in BUILTIN_TYPES:
        found = getattr(collection, BUILTIN_TYPES[type][1])(per_page, end, start)
    else:
        raise ValueError(f'Unknown element type {type!r}.')
    if page > 1:
        found.page = page
    name = generic_name if type == 'generic' and generic_name else type
    return {'total': len(found), 'page': found.page, 'pages': found.max_page,
            'items': [_row(r, name) for r in list.__iter__(found)]}


def read(record: Any, fields: list[str] | None = None) -> dict[str, Any]:
    """A record's data: its raw server JSON, or with ``fields`` only those entries of ``properties``.

    :return: ``{'type', 'id', 'name', 'short_label', 'data'}``; ``data`` is the JSON (a vessel: its
        fields) or ``{field: value}`` for ``fields`` (``None`` for a field the record lacks).
    """
    if isinstance(record, Vessel):
        raw = {k: getattr(record, k) for k in ('id', 'short_label', *VESSEL_FIELDS)}
        data = {f: raw.get(f) for f in fields} if fields else raw
        return summary(record) | {'data': plain(data)}
    record.load()
    if fields:
        props = record.properties
        data = {f: plain(props[f] if f in props else (record.name if f == 'name' else None)) for f in fields}
    else:
        data = plain(record.json_data)
    return summary(record) | {'data': data}


def set_fields(record: Any, fields: dict[str, Any]) -> None:
    """Assign ``fields`` to a record's properties; a dict value merges into a dict property (generic
    layers). Nothing is sent: call ``record.save()`` afterwards. A vessel takes only its own fields.

    :raises ValueError: for a vessel field that does not exist.
    """
    if isinstance(record, Vessel):
        unknown = sorted(set(fields) - set(VESSEL_FIELDS))
        if unknown:
            raise ValueError(f'A vessel has no field {", ".join(unknown)}; use {", ".join(VESSEL_FIELDS)}.')
        for key, value in fields.items():
            setattr(record, key, value)
        return
    properties = record.properties
    if 'name' in fields and 'name' not in properties:
        record.name = fields['name']  # e.g. a research plan keeps its name outside of the properties
        fields = {k: v for k, v in fields.items() if k != 'name'}
    _merge(properties, fields)


def _merge(target: Any, fields: dict[str, Any]) -> None:
    for key, value in fields.items():
        current = target.get(key)
        if isinstance(value, dict) and isinstance(current, Mapping):
            _merge(current, value)
        else:
            target[key] = value


def create_vessel(collection: AbstractCollection, template_id: str, fields: dict[str, Any]) -> Any:
    """Create one vessel of a template right away (the client's own field check applies)."""
    return collection.new_vessel(template_id, **fields)


def written(record: Any) -> dict[str, Any]:
    """The small result of a write: :func:`summary`, with ``short_label`` read after the save."""
    return summary(record)
