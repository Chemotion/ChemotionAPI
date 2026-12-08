"""Plain-data helpers for the annotation tools (M2.4): comments, references, private notes, labels."""
from __future__ import annotations

from typing import Any

from chemotion_api import Instance
from chemotion_api.elements.comments import Comment
from chemotion_api.elements.literature import Reference
from chemotion_api.mcp.data.common import plain


def comment_row(comment: Comment) -> dict[str, Any]:
    """``{'id', 'content', 'section', 'status', 'submitter'}`` of a comment."""
    return {'id': comment.id, 'content': comment.content, 'section': comment.section, 'status': comment.status,
            'submitter': comment.submitter}


def reference_row(reference: Reference) -> dict[str, Any]:
    """``{'id', 'link_id', 'title', 'doi', 'url', 'litype'}`` of a reference; ``link_id`` is the element's
    own link to it (what ``edit_notes`` takes as ``item_id``)."""
    return {'id': reference.id, 'link_id': reference.link_id, 'title': reference.title, 'doi': reference.doi,
            'url': reference.url, 'litype': reference.litype}


def find_comment(record: Any, comment_id: int) -> Comment:
    """The comment ``comment_id`` on a record.

    :raises LookupError: if the record has no such comment.
    """
    for comment in record.comments():
        if comment.id == comment_id:
            return comment
    raise LookupError(f'{record.element_type} {record.id} has no comment {comment_id}.')


def find_reference(record: Any, link_id: int) -> Reference:
    """The reference of a record with element link ``link_id``.

    :raises LookupError: if the record does not cite it.
    """
    for reference in record.references():
        if reference.link_id == link_id:
            return reference
    raise LookupError(f'{record.element_type} {record.id} has no citation with link id {link_id}.')


def labels(instance: Instance, refresh: bool = False) -> list[dict[str, Any]]:
    """The labels the user can set: ``[{'id', 'title', 'color', 'description', 'access_level'}]``."""
    return [plain({'id': x.id, 'title': x.title, 'color': x.color, 'description': x.description,
                   'access_level': x.access_level}) for x in instance.get_user_labels(refresh=refresh)]
