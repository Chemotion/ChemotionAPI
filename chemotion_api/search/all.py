"""Substring search over every element type and lookup by bar or QR code (G4).

``POST /api/v1/search/all`` is the UI's search box; ``GET /api/v1/code_logs/generic`` resolves the
digits of a printed bar or QR code.
"""
from __future__ import annotations

import re
from typing import Any

from chemotion_api.connection import Connection, request_error
from chemotion_api.element_manager import ElementManager
from chemotion_api.search.structure import StructureSearchResult, parse_search_result

_CODE = re.compile(r'\d{6,40}')

#: The element types a code log can point at, by the ``source`` the server stores.
CODE_SOURCES = ('sample', 'reaction', 'wellplate', 'screen', 'research_plan', 'device_description',
                'sequence_based_macromolecule_sample', 'cell_line')


def search_elements(connection: Connection, element_manager: ElementManager, term: str, collection_id: int,
                    element_types: list[str] | None = None, per_page: int = 15,
                    page: int = 1) -> StructureSearchResult:
    """Search every element type of a collection for ``term`` (case-insensitive substring).

    The server matches samples, reactions, wellplates, screens, SBMM samples, device descriptions
    and cell lines by their searchable text, and adds the elements associated with the matches
    (a sample's reactions and wellplates, and so on).

    :param element_types: keep only these types (client side); ``None`` keeps all.
    :raises ValueError: for an empty term, a bad page or an unknown type.
    :raises ConnectionError: if the request fails.
    """
    if not term or not term.strip():
        raise ValueError('Give a search term.')
    if per_page < 1 or page < 1:
        raise ValueError('per_page and page start at 1.')
    known = element_manager.all_classes
    unknown = [t for t in element_types or [] if t not in known]
    if unknown:
        raise ValueError(f'Unknown element type(s): {", ".join(unknown)}.')
    res = connection.post('/api/v1/search/all', data={
        'selection': {'elementType': 'all', 'search_by_method': 'substring', 'name': term, 'page_size': per_page},
        'collection_id': str(collection_id), 'page': page, 'per_page': per_page,
        'molecule_sort': False, 'is_public': False})
    if res.status_code not in (200, 201):
        raise request_error(res, f'searching for {term!r}')
    data: dict[str, Any] = res.json() or {}
    if element_types is not None:
        wanted = {f'{t}s' for t in element_types}
        data = {k: v for k, v in data.items() if k in wanted}
    return parse_search_result(connection, element_manager, collection_id, data)


def find_by_code(connection: Connection, code: str) -> dict[str, Any]:
    """Resolve the digits of a printed bar or QR code (``GET /api/v1/code_logs/generic``).

    :param code: 6 to 40 digits: 6 digits are the short bar code, 8 or more a prefix of the full
        code, 39 or more the whole code.
    :return: the code log: ``{'id', 'value', 'source', 'source_id', 'root_code', 'value_sm'}``;
        ``source`` is an element type (see :data:`CODE_SOURCES`) or ``'container'`` for an analysis.
    :raises ValueError: if ``code`` is not 6 to 40 digits, or no code matches (404).
    """
    if not _CODE.fullmatch(code or ''):
        raise ValueError('A code is 6 to 40 digits.')
    res = connection.get('/api/v1/code_logs/generic', params={'code': code})
    # The ELN answers 404 for an unknown code, but a 500 for an unknown 6-digit one (checked on 4.0.2).
    if res.status_code == 404 or (res.status_code == 500 and len(code) == 6):
        raise ValueError(f'No record has the code {code}.')
    if res.status_code != 200:
        raise request_error(res, f'looking up code {code}')
    return (res.json() or {}).get('code_log') or {}
