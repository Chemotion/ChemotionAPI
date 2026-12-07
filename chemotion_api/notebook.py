"""Notebook checks and a work digest over the records you can read (read only).

* :func:`check_entries` scans reactions and samples for gaps in the lab record and reports them as
  :class:`Finding` dicts; it changes nothing.
* :func:`summarize_work` counts and lists the records created or changed in a time window.

Both read the ELN's listings (``GET /api/v1/<type>s.json``, paged) and, for the checks, load each record
once. They see the records of one collection (default: ``All``) that the listings give you: the
server lists the samples that stand on their own (not those used only as reactant or solvent of a
reaction).

Times: ELN timestamps are UTC. A time without a zone is taken as UTC. The window is exact: the
server's date filter is only used to narrow the listing (it widens the upper bound by one day), the
records' own ``updated_at`` / ``created_at`` decide.
"""
from __future__ import annotations

import typing
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

from chemotion_api.elements import ElementSet
from chemotion_api.utils import quill_to_text

if typing.TYPE_CHECKING:
    from chemotion_api import Instance
    from chemotion_api.collection import AbstractCollection


class Finding(TypedDict):
    """One gap found by :func:`check_entries`."""
    type: str
    id: int
    short_label: str | None
    check: str
    message: str


#: The checks, by element type: ``{check id: what it flags}``. ``check_entries(checks=...)`` selects among them.
CHECKS: dict[str, dict[str, str]] = {
    'reaction': {
        'reaction_no_status': "the reaction's status is empty",
        'reaction_no_description': 'both description and observation are empty',
        'reaction_no_conditions': 'neither a temperature nor a duration is recorded',
        'reaction_no_products': 'the reaction has no product',
        'reaction_product_no_amount': 'a product has no real amount (missing or 0)',
        'reaction_no_analyses': 'the reaction has no analysis',
        'reaction_successful_no_analyses': "the status is 'Successful' but the reaction has no analysis",
    },
    'sample': {
        'sample_unnamed': 'the sample has neither a name nor an external label',
        'sample_no_cas': 'neither the molecule nor the sample has a CAS number',
        'sample_no_purity': 'the purity is not set',
        'sample_no_analyses': 'the sample has no analysis',
        'sample_product_no_real_amount': 'a sample that is a product of a reaction has no real amount (missing or 0)',
    },
}
ALL_CHECKS = tuple(c for group in CHECKS.values() for c in group)
#: Record types :func:`summarize_work` can list.
SUMMARY_TYPES = ('sample', 'reaction', 'wellplate', 'screen', 'research_plan')


class Findings(list):
    """The result of :func:`check_entries`: a list of :class:`Finding`, plus how far the scan went.

    :ivar checked: ``{type: number of records examined}``
    :ivar truncated: whether more records matched than ``limit`` allowed examining
    """
    checked: dict[str, int]
    truncated: bool

    def __init__(self) -> None:
        super().__init__()
        self.checked = {}
        self.truncated = False


def _utc(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _utc_end(value: datetime | str | None) -> datetime | None:
    """:func:`_utc` for the end of a window: a date without a time means the end of that day."""
    end = _utc(value)
    if end is not None and isinstance(value, str) and len(value.strip()) == 10:
        end += timedelta(days=1, microseconds=-1)
    return end


def parse_eln_time(text: Any) -> datetime | None:
    """An ELN timestamp (``'07.12.2026, 11:46:48 +0000'`` or ISO) as an aware datetime, else ``None``."""
    if not isinstance(text, str):
        return None
    for fmt in ('%d.%m.%Y, %H:%M:%S %z', '%d.%m.%Y, %H:%M:%S'):
        try:
            return _utc(datetime.strptime(text, fmt))
        except ValueError:
            continue
    try:
        return _utc(text)
    except ValueError:
        return None


def _listing(collection: AbstractCollection, type_name: str, start: datetime | None, end: datetime | None,
             created: bool = False, product_only: bool = False, per_page: int = 100) -> Iterator[Any]:
    """The records of a type in a collection (all pages), newest change first; the server narrows by date."""
    root = collection.get_root()
    element_type = root._element_manager.all_classes.get(type_name)
    if element_type is None:
        raise ValueError(f'The server has no element type "{type_name}".')
    records = ElementSet(root._session, element_type, typing.cast(int, collection.id))
    records.load_elements(per_page, end, start, product_only, filter_created_at=created)
    yield from records


def _in_window(stamp: datetime | None, start: datetime | None, end: datetime | None) -> bool:
    if stamp is None:
        return start is None and end is None
    return (start is None or stamp >= start) and (end is None or stamp <= end)


def _resolve(instance: Instance, collection: AbstractCollection | int | None) -> AbstractCollection:
    if collection is None:
        return instance.get_root_collection()
    if isinstance(collection, int):
        root = instance.get_root_collection()
        if collection == root.id:
            return root
        found = next(iter(root.find(id=collection)), None)
        if found is None:
            raise LookupError(f'You have no collection with id {collection}.')
        return typing.cast('AbstractCollection', found)
    return collection


def check_entries(instance: Instance, collection: AbstractCollection | int | None = None,
                  types: typing.Iterable[str] = ('reaction', 'sample'), checks: typing.Iterable[str] | None = None,
                  updated_from: datetime | str | None = None, updated_to: datetime | str | None = None,
                  limit: int = 200) -> Findings:
    """Scan reactions and samples you can read for gaps in the lab record. Changes nothing.

    Which records: those the listing of ``collection`` (default ``All``) gives for each of ``types``,
    newest change first, whose ``updated_at`` lies in ``[updated_from, updated_to]`` (open ends allowed),
    at most ``limit`` per type. Each is loaded once. Which checks: ``checks`` (default: all of
    :data:`CHECKS`); a check of a type not in ``types`` is not run. Records you cannot read are not listed.

    :param collection: a collection, its id, or ``None`` for ``All``.
    :param checks: check ids from :data:`CHECKS`.
    :param updated_from: ISO date-time or datetime (no zone: UTC).
    :param limit: the most records to examine per type (1-500).
    :return: :class:`Findings`: ``{'type', 'id', 'short_label', 'check', 'message'}`` dicts, one per gap, ordered by
        record then check, with ``.checked`` and ``.truncated``.
    :raises ValueError: for an unknown type or check, or a ``limit`` outside 1-500.
    """
    types = tuple(types)
    unknown_types = [t for t in types if t not in CHECKS]
    if unknown_types:
        raise ValueError(f'Cannot check {", ".join(unknown_types)}; use {", ".join(CHECKS)}.')
    selected = tuple(checks) if checks is not None else ALL_CHECKS
    unknown = [c for c in selected if c not in ALL_CHECKS]
    if unknown:
        raise ValueError(f'Unknown check {", ".join(unknown)}; use {", ".join(ALL_CHECKS)}.')
    if not 1 <= limit <= 500:
        raise ValueError('limit is between 1 and 500.')
    start, end = _utc(updated_from), _utc_end(updated_to)
    col = _resolve(instance, collection)
    found = Findings()
    for type_name in types:
        active = [c for c in selected if c in CHECKS[type_name]]
        found.checked[type_name] = 0
        if not active:
            continue
        product_ids: set[int] = set()
        if 'sample_product_no_real_amount' in active:
            product_ids = {r.id for r in _listing(col, 'sample', start, end, product_only=True)}
        for record in _listing(col, type_name, start, end):
            if not _in_window(parse_eln_time((record.json_data or {}).get('updated_at')), start, end):
                continue
            if found.checked[type_name] >= limit:
                found.truncated = True
                break
            found.checked[type_name] += 1
            record.load()
            for check, message in _run(record, type_name, active, product_ids):
                found.append(Finding(type=type_name, id=record.id, short_label=record.short_label,
                                     check=check, message=message))
    return found


def _empty(value: Any) -> bool:
    return value is None or value == '' or value == [] or value == {}


def _amount_missing(value: Any) -> bool:
    try:
        return not float(value)
    except (TypeError, ValueError):
        return True


def _run(record: Any, type_name: str, active: list[str], product_ids: set[int]) -> list[tuple[str, str]]:
    data = record.json_data
    hits: list[tuple[str, str]] = []

    def hit(check: str, message: str) -> None:
        if check in active:
            hits.append((check, message))

    n_analyses = len(record.analyses)
    if type_name == 'reaction':
        status = data.get('status')
        if _empty(status):
            hit('reaction_no_status', 'The status is empty.')
        if not quill_to_text(data.get('description')).strip() and not quill_to_text(data.get('observation')).strip():
            hit('reaction_no_description', 'Neither description nor observation is written.')
        temperature = data.get('temperature') or {}
        if _empty(temperature.get('data')) and not str(temperature.get('userText') or '').strip() \
                and not str(data.get('duration') or '').strip():
            hit('reaction_no_conditions', 'No temperature and no duration are recorded.')
        products = data.get('products') or []
        if not products:
            hit('reaction_no_products', 'The reaction has no product.')
        for product in products:
            if _amount_missing(product.get('real_amount_value')):
                label = product.get('short_label') or product.get('id')
                hit('reaction_product_no_amount', f'Product {label} has no real amount.')
        if n_analyses == 0:
            hit('reaction_no_analyses', 'The reaction has no analysis.')
            if status == 'Successful':
                hit('reaction_successful_no_analyses', "The status is 'Successful' but there is no analysis.")
    else:
        if not str(data.get('name') or '').strip() and not str(data.get('external_label') or '').strip():
            hit('sample_unnamed', 'The sample has no name and no external label.')
        molecule = data.get('molecule') or {}
        if _empty(molecule.get('cas')) and _empty((data.get('xref') or {}).get('cas')):
            hit('sample_no_cas', 'No CAS number.')
        if data.get('purity') is None:
            hit('sample_no_purity', 'The purity is not set.')
        if n_analyses == 0:
            hit('sample_no_analyses', 'The sample has no analysis.')
        if record.id in product_ids and _amount_missing(data.get('real_amount_value')):
            hit('sample_product_no_real_amount', 'A product of a reaction without a real amount.')
    return hits


def summarize_work(instance: Instance, since: datetime | str, until: datetime | str | None = None,
                   collection: AbstractCollection | int | None = None,
                   types: typing.Iterable[str] = ('sample', 'reaction'), limit: int = 200) -> dict[str, Any]:
    """The records created or changed in a time window, counted and listed. Changes nothing.

    A record counts as ``created`` if its ``created_at`` lies in the window, as ``updated`` if its
    ``updated_at`` does and it was created before the window (so each record is counted once). The window
    is ``[since, until]`` (``until`` defaults to now), exact to the second.

    :param since: ISO date-time or datetime (no zone: UTC).
    :param collection: a collection, its id, or ``None`` for ``All``.
    :param types: some of :data:`SUMMARY_TYPES`.
    :param limit: the most items to list (the counts are always complete).
    :return: ``{'window': {'since', 'until'}, 'counts': {type: {'created', 'updated'}}, 'items': [{'type', 'id',
        'short_label', 'name', 'status', 'change', 'created_at', 'updated_at'}], 'truncated'}``, items newest change
        first; ``status`` is a reaction's, otherwise ``None``.
    :raises ValueError: for an unknown type or a window that ends before it starts.
    """
    types = tuple(types)
    unknown = [t for t in types if t not in SUMMARY_TYPES]
    if unknown:
        raise ValueError(f'Cannot summarise {", ".join(unknown)}; use {", ".join(SUMMARY_TYPES)}.')
    start = _utc(since)
    end = _utc_end(until) or datetime.now(UTC)
    if start is None or end < start:
        raise ValueError('The window must end after it starts.')
    col = _resolve(instance, collection)
    counts: dict[str, dict[str, int]] = {}
    items: list[dict[str, Any]] = []
    for type_name in types:
        seen: dict[int, dict[str, Any]] = {}
        for created in (True, False):
            for record in _listing(col, type_name, start, end, created=created):
                data = record.json_data or {}
                made, changed = parse_eln_time(data.get('created_at')), parse_eln_time(data.get('updated_at'))
                if record.id in seen:
                    continue
                if _in_window(made, start, end):
                    change = 'created'
                elif _in_window(changed, start, end) and made is not None and made < start:
                    change = 'updated'
                else:
                    continue
                seen[record.id] = {'type': type_name, 'id': record.id, 'short_label': data.get('short_label'),
                                   'name': data.get('name') or None, 'status': data.get('status') or None,
                                   'change': change, 'created_at': made.isoformat() if made else None,
                                   'updated_at': changed.isoformat() if changed else None}
        counts[type_name] = {'created': sum(1 for i in seen.values() if i['change'] == 'created'),
                             'updated': sum(1 for i in seen.values() if i['change'] == 'updated')}
        items.extend(seen.values())
    items.sort(key=lambda i: (i['updated_at'] or '', i['id']), reverse=True)
    return {'window': {'since': start.isoformat(), 'until': end.isoformat()}, 'counts': counts,
            'items': items[:limit], 'truncated': len(items) > limit}
