"""Plain-data helpers for the search tools (M2.3)."""
from __future__ import annotations

from typing import Any

from chemotion_api import Instance
from chemotion_api.elements import ElementSet
from chemotion_api.mcp.data.common import plain
from chemotion_api.search.structure import StructureSearchResult
from chemotion_api.search.utils import EnumConnector, EnumMatch

#: The text fields ``search_text`` looks in, per type: the keyword of the sample/reaction searcher.
TEXT_FIELDS: dict[str, tuple[str, ...]] = {
    'sample': ('name', 'short_label', 'external_label', 'description', 'private_note'),
    'reaction': ('name', 'short_label', 'conditions', 'description', 'observation', 'private_note'),
}


def hit_row(record: Any) -> dict[str, Any]:
    """``{'id', 'short_label', 'name'}`` of a search hit, from the listing (no request)."""
    data = getattr(record, 'json_data', None) or {}
    return {'id': record.id, 'short_label': plain(data.get('short_label')), 'name': plain(data.get('name'))}


def rows(found: ElementSet) -> list[dict[str, Any]]:
    """:func:`hit_row` of each element of a search result set."""
    return [hit_row(r) for r in list.__iter__(found)]


def structure_hits(result: StructureSearchResult) -> dict[str, Any]:
    """``{type: {'total', 'items': [...]}}`` for every type with matches."""
    out: dict[str, Any] = {}
    for type_name in result.types:
        try:
            items = rows(result[type_name])
        except KeyError:  # a type the client does not model: counted only
            items = []
        out[type_name] = {'total': result.total(type_name), 'items': items}
    return out


def search_elements(instance: Instance, text: str, collection: Any = None, types: list[str] | None = None,
                    per_page: int = 15) -> dict[str, Any]:
    """The hits of the substring search per type, see :func:`structure_hits`."""
    return structure_hits(instance.search_elements(text, collection, types, per_page))


def find_code(instance: Instance, code: str) -> dict[str, Any]:
    """Resolve a bar or QR code: ``{'code', 'source', 'source_id', 'record'}``; ``record`` is the
    ``{'type', 'id', 'name', 'short_label'}`` of the record, ``None`` for an analysis code."""
    from chemotion_api.mcp.data import elements
    log = instance.find_by_code(code)
    source = log.get('source')
    record = None
    if source in elements.BUILTIN_TYPES:
        found = elements.get(instance, source, log['source_id'])
        record = {'type': source, 'id': found.id, 'name': plain(found.name), 'short_label': plain(found.short_label)}
    return {'code': code, 'source': source, 'source_id': log.get('source_id'), 'record': record}


def search_text(instance: Instance, text: str, collection_id: int, types: list[str], fields: list[str] | None = None,
                limit: int = 25) -> dict[str, Any]:
    """Find samples and reactions with ``text`` in a text field, and say which field matched.

    One advanced search per field (case-insensitive substring). ``limit`` is the most hits per field.

    :return: ``{'hits': [{'type', 'id', 'short_label', 'name', 'matched_fields'}], 'not_searched':
        {'<type>.<field>': reason}}``; a field is not searched when the collection's detail level forbids it.
    """
    hits: dict[tuple[str, int], dict[str, Any]] = {}
    skipped: dict[str, str] = {}
    for type_name in types:
        for field in TEXT_FIELDS[type_name]:
            if fields and field not in fields:
                continue
            searcher: Any = instance.search_sample() if type_name == 'sample' else instance.search_reaction()
            searcher.in_collection(collection_id).find_max(limit)
            condition: dict[str, Any] = {field: text}
            searcher.add_search_condition(EnumMatch.LIKE, EnumConnector.AND, **condition)
            try:
                found = searcher.request()
            except (PermissionError, ConnectionError) as error:
                skipped[f'{type_name}.{field}'] = str(error)
                continue
            for row in rows(found):
                entry = hits.setdefault((type_name, row['id']), {'type': type_name} | row | {'matched_fields': []})
                entry['matched_fields'].append(field)
    return {'hits': list(hits.values()), 'not_searched': skipped}


def advanced_hits(searcher: Any, found: ElementSet) -> dict[str, Any]:
    """``{'total', 'items': [{'id', 'short_label', 'name'}]}`` of an advanced search that was run."""
    return {'total': searcher.total, 'items': rows(found)}


def reaction_hits(reactions: list[Any]) -> list[dict[str, Any]]:
    """``[{'id', 'short_label', 'name', 'status', 'matched_roles'}]`` of the reactions found by structure."""
    return [hit_row(r) | {'status': plain((r.json_data or {}).get('status')),
                          'matched_roles': list(getattr(r, 'matched_roles', []))} for r in reactions]
