"""Plain-data helpers for the collection tools (M2.1)."""
from __future__ import annotations

import dataclasses
from typing import Any

from chemotion_api import Instance
from chemotion_api.collection import AbstractCollection, Collection, RootCollection
from chemotion_api.mcp.data.annotations import reference_row
from chemotion_api.mcp.data.common import plain
from chemotion_api.mcp.data.elements import BUILTIN_TYPES

PARTS = ('sharing', 'metadata', 'inventory', 'literature', 'counts')


def find(root: RootCollection, id: int | None = None, path: str | None = None, allow_all: bool = True) -> Any:
    """A collection of the user, from the tree ``root`` (``instance.get_root_collection()``), by id or path: an own one, the ``All`` collection (id of the root) or one
    shared with the user (by id only).

    :param allow_all: ``False`` refuses the ``All`` collection.
    :raises LookupError: if there is none, or ``All`` where ``allow_all`` is false.
    """
    if (id is None) == (path is None):
        raise ValueError('Give exactly one of id and path.')
    try:
        found = root.get_collection(path) if path is not None else next(iter(root.find(id=id)))
    except (ModuleNotFoundError, StopIteration):
        found = None
        if id is not None:
            found = next(iter(root.sync_root.find(id=id)), None)
    if found is None:
        raise LookupError(f'No collection {"with id " + str(id) if id is not None else repr(path)} '
                          f'(own or shared with you).')
    if not allow_all and isinstance(found, RootCollection):
        raise LookupError('This is the "All" collection; it cannot be used here.')
    return found


def find_own(root: RootCollection, id: int | None = None, path: str | None = None,
             editable: bool = False) -> Collection:
    """An own collection of the user (not ``All``, not shared with the user).

    :param editable: refuse the locked collections ('chemotion-repository.net', ...).
    :raises LookupError: if there is none or it is not editable.
    """
    found = find(root, id, path, allow_all=False)
    if found.is_sync:
        raise LookupError('This collection is shared with you; only your own collections can be used here.')
    if editable and found.is_locked:
        raise LookupError(f'Collection "{found.label}" is locked and cannot be changed.')
    return found


def collection_row(collection: AbstractCollection, depth: int | None = None) -> dict[str, Any]:
    """One collection as plain data.

    :return: ``{'id', 'path', 'label', 'depth', 'shared_with_me', 'shared', 'is_locked', 'position',
        'permission_level', 'owner'}``; ``shared`` is true when the user shared it with others,
        ``permission_level`` and ``owner`` are set only for collections shared with the user.
    """
    path = collection.get_path()
    return {
        'id': collection.id, 'path': path, 'label': collection.label,
        'depth': path.count('/') if depth is None else depth,
        'shared_with_me': bool(collection.is_sync),
        'shared': getattr(collection, 'shared', None), 'is_locked': getattr(collection, 'is_locked', None),
        'position': getattr(collection, 'position', None),
        'permission_level': getattr(collection, 'permission_level', None),
        'owner': getattr(collection, 'owner_name', None) or getattr(collection, 'owner', None),
    }


def list_collections(instance: Instance, include_shared: bool = True, max_depth: int | None = None) -> list[dict]:
    """The own collections as a tree in depth-first order (parents first), then the ones shared with the user."""
    root = instance.get_root_collection()
    rows = [collection_row(c) for c in root.walk(include_self=False, max_depth=max_depth)]
    if include_shared:
        rows += [collection_row(c) for c in root.sync_root.walk(include_self=False, max_depth=max_depth)]
    return rows


def get_collection(instance: Instance, id: int | None = None, path: str | None = None,
                   parts: list[str] | None = None) -> dict[str, Any]:
    """One collection with the requested ``parts`` (see :data:`PARTS`).

    Sharing and metadata are readable for own collections only (``None`` for a shared one or when
    the user may not manage the shares). ``counts`` is the number of records per built-in type.
    """
    collection = find(instance.get_root_collection(), id, path)
    is_all = isinstance(collection, RootCollection)
    own = not collection.is_sync and not is_all
    out: dict[str, Any] = collection_row(collection) if not is_all else {
        'id': collection.id, 'path': '/', 'label': 'All', 'depth': 0, 'shared_with_me': False, 'shared': None,
        'is_locked': True, 'position': None, 'permission_level': None, 'owner': None}
    wanted = set(parts or ())
    if 'sharing' in wanted:
        try:
            out['sharing'] = plain(collection.get_shares()) if own else None
        except (PermissionError, ConnectionError):
            out['sharing'] = None
    if 'metadata' in wanted:
        out['metadata'] = plain(collection.metadata()) if own else None
    if 'inventory' in wanted:
        label = collection.inventory_label() if not collection.is_sync else None
        out['inventory'] = None if label is None else plain(dataclasses.asdict(label))
    if 'literature' in wanted:
        refs = collection.references()
        out['literature'] = {kind: [reference_row(r) for r in items] for kind, items in refs.items()}
    if 'counts' in wanted:
        out['counts'] = {name: len(getattr(collection, getter[1])(per_page=1)) for name, getter in BUILTIN_TYPES.items()}
    return out


def check_not_inside(collection: Collection, destination: AbstractCollection) -> None:
    """Refuse moving a collection into itself or one of its descendants.

    :raises ValueError: in that case.
    """
    node: AbstractCollection | None = destination
    while node is not None:
        if node is collection:
            raise ValueError('A collection cannot be moved into itself or into one of its sub-collections.')
        node = node.parent


def place(collection: Collection, position: int) -> None:
    """Move a collection to ``position`` (from 1) among its siblings; nothing is sent until the tree is saved."""
    parent = collection.parent
    if parent is None:
        raise ValueError('This collection has no parent to place it in.')
    siblings = parent.children  # the live list
    siblings.remove(collection)
    siblings.insert(max(0, min(position - 1, len(siblings))), collection)


def ids(root: RootCollection) -> set[int]:
    """The ids of all own collections of the tree."""
    return {c.id for c in root.walk()}


def created_since(root: RootCollection, before: set[int]) -> AbstractCollection:
    """The one collection that is in the saved tree but not in ``before`` (see :func:`ids`).

    The object ``add_collection`` returned keeps a provisional id after the tree was saved, so the
    new collection is found by what changed.

    :raises LookupError: if there is not exactly one new collection.
    """
    new = [c for c in root.walk() if c.id not in before]
    if len(new) != 1:
        raise LookupError(f'Expected one new collection after saving, found {len(new)}.')
    return new[0]
