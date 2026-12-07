"""Helpers of the extended history and deletion tools (M8.3): version history, revert, delete records or collections.

Nothing here imports the MCP SDK. Snippets import the module as
``from chemotion_api.mcp.data import ext_history``.
"""
from __future__ import annotations

from typing import Any

from chemotion_api.collection import AbstractCollection
from chemotion_api.elements.versions import Version
from chemotion_api.mcp.data.common import plain
from chemotion_api.mcp.data.elements import summaries

#: The element types that have a history.
VERSIONED = ("sample", "reaction", "research_plan", "screen", "wellplate")


def version_row(version: Version) -> dict[str, Any]:
    """One history entry: ``{'id', 'time', 'user', 'changes': [{'klass_name', 'db_id', 'name', 'fields': [...]}]}``.

    A field row has ``name``, ``label``, ``old_value``, ``new_value``, ``current_value``, ``revertible``.
    """
    return {"id": version.id, "time": version.time, "user": version.user,
            "changes": [{"klass_name": c.klass_name, "db_id": c.db_id, "name": plain(c.name),
                         "fields": [{"name": f.name, "label": f.label, "old_value": plain(f.old_value),
                                     "new_value": plain(f.new_value), "current_value": plain(f.current_value),
                                     "revertible": f.is_revertible} for f in c.fields.values()]}
                        for c in version.changes]}


def history(versions: list[Version], limit: int) -> dict[str, Any]:
    """``{'total', 'versions'}``: the newest ``limit`` entries, newest first."""
    return {"total": len(versions), "versions": [version_row(v) for v in versions[:limit]]}


def find_version(versions: list[Version], version_id: int, fields: list[str] | None = None) -> Version:
    """The history entry with this id; with ``fields``, each must be a revertible field of it.

    :raises LookupError: naming the ids the history has
    :raises ValueError: naming a field the version cannot revert (nothing is reverted then)
    """
    found = next((v for v in versions if v.id == version_id), None)
    if found is None:
        have = ", ".join(str(v.id) for v in versions) or "none"
        raise LookupError(f"The history has no version {version_id} (it has: {have}).")
    if fields:
        revertible = {f.name for c in found.changes for f in c.fields.values() if f.is_revertible}
        unknown = [f for f in fields if f not in revertible]
        if unknown:
            raise ValueError(f"Version {version_id} cannot revert {', '.join(unknown)} (revertible: "
                             f"{', '.join(sorted(revertible)) or 'none'}). Nothing was reverted.")
    return found


def reverted(record: Any, version_id: int, fields: list[str] | None) -> dict[str, Any]:
    """The result of a revert, read from the reloaded record."""
    record.load()
    return {"type": record.element_type, "id": record.id, "version_id": version_id, "fields": fields}


def delete_result(collection: AbstractCollection, records: list[Any], kept: list[Any]) -> dict[str, Any]:
    """``{'collection_id', 'deleted', 'kept'}``: the records the server withdrew and the ones it kept."""
    kept_keys = {(r.element_type, r.id) for r in kept}
    return {"collection_id": collection.id,
            "deleted": [{"type": r.element_type, "id": r.id} for r in records
                        if (r.element_type, r.id) not in kept_keys],
            "kept": summaries(list(kept))}
