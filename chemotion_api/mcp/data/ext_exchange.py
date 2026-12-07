"""Helpers of the extended exchange tools (M8.3): import and export, structure images, file download, sharing.

Files are local paths in the caller's Python environment. Nothing here imports the MCP SDK.
Snippets import the module as ``from chemotion_api.mcp.data import ext_exchange``.
"""
from __future__ import annotations

import os
import typing
from typing import Any

from chemotion_api import Instance
from chemotion_api.collection import AbstractCollection, CollectionSharePermission, ImportResult
from chemotion_api.mcp.data import analyses
from chemotion_api.mcp.data.common import plain
from chemotion_api.user import Person, User
from chemotion_api.utils import safe_join


def free_path(path: str, overwrite: bool = False) -> str:
    """``path`` if nothing is there yet or ``overwrite`` is set.

    :raises FileExistsError: if the file exists and ``overwrite`` is false
    :raises NotADirectoryError: if the parent directory does not exist
    """
    parent = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(parent):
        raise NotADirectoryError(f"{parent} is not a directory")
    if os.path.exists(path) and not overwrite:
        raise FileExistsError(f"{path} exists; pass overwrite with confirm to replace it.")
    return path


def written(path: str | None) -> dict[str, Any]:
    """``{'path', 'bytes'}`` of a written file; ``path`` is ``None`` if the server had nothing to write."""
    if path is None:
        return {"path": None, "bytes": 0}
    return {"path": os.path.abspath(path), "bytes": os.path.getsize(path)}


def import_result(outcome: ImportResult | None) -> dict[str, Any]:
    """``{'level', 'message', 'ok'}`` of a finished sample import; ``None`` (not waited for) gives ``{'level': None}``."""
    if outcome is None:
        return {"level": None, "message": "The import was started; it is not waited for.", "ok": None}
    return {"level": outcome.level, "message": outcome.message, "ok": outcome.ok}


def imported_collections(collections: list[AbstractCollection]) -> list[dict[str, Any]]:
    """``[{'id', 'path', 'label'}]`` of collections an archive import created."""
    return [{"id": c.id, "path": c.get_path(), "label": c.label} for c in collections]


# --- structure images -----------------------------------------------------------------------

def structure_svg(instance: Instance, kind: str, id: int, products_only: bool = False) -> str:
    """The SVG text of a structure image.

    ``kind``: ``sample`` (the stored image of the sample), ``reaction`` (the stored image of the
    reaction) or ``reaction_scheme`` (the scheme rendered by the ELN from the reaction's current materials).

    :raises ValueError: for an unknown kind or a record without an image
    """
    if kind == "sample":
        return str(instance.get_sample(id).load_image().content.decode("utf-8"))
    reaction = instance.get_reaction(id)
    if kind == "reaction":
        return str(reaction.load_image().content.decode("utf-8"))
    if kind == "reaction_scheme":
        return str(reaction.render_scheme_svg(products_only=products_only))
    raise ValueError(f"Unknown image kind {kind!r}.")


def deliver_svg(svg: str, path: str | None = None, overwrite: bool = False) -> dict[str, Any]:
    """Return the SVG text, or write it to ``path`` and return the file."""
    if path is None:
        return {"svg": svg}
    with open(free_path(path, overwrite), "w", encoding="utf-8") as f:
        f.write(svg)
    return written(path)


# --- file download ----------------------------------------------------------------------------

def find_file(record: Any, attachment_id: int, analysis_id: int | None = None,
              dataset_id: int | None = None) -> Any:
    """A stored file of the record's Attachments tab, or of a dataset of one of its analyses.

    :raises LookupError: naming the ids it has
    """
    if analysis_id is None:
        return analyses.attachments_by_id(record, [attachment_id])[0]
    analysis = analyses.find(record, analysis_id)
    if dataset_id is None:
        raise ValueError("A file of an analysis needs dataset_id.")
    return analyses.find_attachment(analyses.find_dataset(analysis, dataset_id), attachment_id)


def download(attachment: Any, directory: str, overwrite: bool = False) -> dict[str, Any]:
    """Save the file under its stored name into ``directory``.

    :raises FileExistsError: if that file exists and ``overwrite`` is false
    """
    if os.path.isdir(directory):
        # The same name save_file writes to (it strips and sanitizes the stored name).
        target = str(safe_join(directory, attachment["filename"]))
        free_path(target, overwrite)
    saved = attachment.save_file(directory)
    return {"id": attachment.get("id"), "filename": attachment.get("filename"), **written(saved)}


# --- sharing --------------------------------------------------------------------------------

PERMISSIONS = [p.name for p in CollectionSharePermission]


def permission(name: str) -> CollectionSharePermission:
    """The share permission with this name (``ReadElements`` ... ``PassOwnership``)."""
    return CollectionSharePermission[name]


def resolve_targets(instance: Instance, targets: list[dict[str, Any]]) -> list[User]:
    """The people and groups a share names: ``{'person': name}`` (the ELN user search must find exactly one
    person whose name or abbreviation equals it, ignoring case) or ``{'group_id': id}`` (a group of the user).

    :raises LookupError: if one is not found or a name is ambiguous (nothing is shared then)
    """
    found: list[User] = []
    for target in targets:
        if "group_id" in target:
            groups = [g for g in typing.cast(Person, instance.get_user()).get_groups() if g.id == target["group_id"]]
            if not groups:
                raise LookupError(f"No group {target['group_id']} among your groups.")
            found.append(groups[0])
            continue
        wanted = target["person"].strip().lower()
        hits = [p for p in instance.find_user_by_name(target["person"])
                if wanted in (str(p.name).lower(), str(getattr(p, "name_abbreviation", "") or "").lower())]
        if len(hits) != 1:
            names = ", ".join(f"{p.name} (id {p.id})" for p in instance.find_user_by_name(target["person"])) or "none"
            raise LookupError(f"{target['person']!r} matches {len(hits)} people exactly (the search found: {names}).")
        found.append(hits[0])
    return found


def share_rows(shares: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The shares of a collection as plain data (what the server reports, ``id`` first)."""
    return [plain(s) for s in shares]


def ownership_row(collection: AbstractCollection, taken: dict[str, Any]) -> dict[str, Any]:
    """The result of taking ownership: the collection as the server lists it for the user."""
    return {"id": collection.id, "label": collection.label, "collection": plain(taken)}

