"""Annotation tools (M2.4): comments, citations, private notes and labels."""
from typing import Any

from chemotion_api.elements.comments import SECTIONS
from chemotion_api.elements.literature import REFERENCE_TYPES, REFERENCEABLE_TYPES
from chemotion_api.elements.private_notes import NOTEABLE_TYPES
from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import int_id

WORK_PACKAGE = "M2.4"
_IMPORT = ("chemotion_api.mcp.data", "annotations", "elements")
_SECTION_TEXT = "; ".join(f"{t}: {', '.join(s)}" for t, s in SECTIONS.items())


def render_add_comment(args: dict[str, Any]) -> Snippet:
    """Template of ``add_comment``."""
    s = Snippet("add_comment", "write").add_import(*_IMPORT)
    s.assign("record", f"elements.get(instance, {lit(args['type'])}, {lit(args['id'])})")
    section = f", section={lit(args['section'])}" if args.get("section") else ""
    s.assign("comment", f"record.add_comment({lit(args['content'])}{section})")
    return s.assign("result", "annotations.comment_row(comment)")


def render_add_literature(args: dict[str, Any]) -> Snippet:
    """Template of ``add_literature``."""
    s = Snippet("add_literature", "write").add_import(*_IMPORT)
    litype = lit(args.get("litype", "citedOwn"))
    if "doi" in args:
        s.assign("bibtex", f"instance.doi_metadata({lit(args['doi'])})['bibtex']")
        cite = f"doi={lit(args['doi'])}, bibtex=bibtex"
    else:
        cite = f"url={lit(args['url'])}"
    s.assign("result", "[]")
    s.add(f"for record in elements.get_many(instance, {lit([{'type': args['type'], 'id': i} for i in args['ids']])}):")
    s.add(f"    references = record.add_reference({cite}, litype={litype})")
    s.add("    result += [{'type': record.element_type, 'id': record.id, "
          "'references': [annotations.reference_row(r) for r in references]}]")
    return s


def render_edit_notes(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_notes``."""
    target, action = args["target"], args["action"]
    where = f"{args['type']} {args['id']}"
    s: Snippet
    if target == "comment":
        text = {"update": f"changes the text of comment {args.get('item_id')} on {where}",
                "resolve": f"marks comment {args.get('item_id')} on {where} as resolved",
                "delete": f"deletes comment {args.get('item_id')} on {where}"}[action]
    elif target == "citation":
        text = {"set_type": f"changes the type of citation {args.get('item_id')} on {where}",
                "delete": f"removes citation {args.get('item_id')} from {where} (the literature record stays)"
                }.get(action, "")
    else:
        text = {"update": f"writes your private note on {where}",
                "delete": f"deletes your private note on {where}"}[action]
    if action == "delete":
        s = Snippet("edit_notes", "destructive", text)
    else:
        s = Snippet("edit_notes", "write")
    s.add_import(*_IMPORT)
    s.assign("record", f"elements.get(instance, {lit(args['type'])}, {lit(args['id'])})")
    item = lit(args.get("item_id"))
    if target == "comment":
        s.assign("comment", f"annotations.find_comment(record, {item})")
        if action == "update":
            s.add(f"comment.update({lit(args['text'])})")
        elif action == "resolve":
            s.add("comment.resolve()")
        else:
            s.add("comment.delete()")
        if action == "delete":
            s.assign("result", f"{{'target': 'comment', 'action': 'delete', 'item_id': {item}}}")
        else:
            s.assign("result", "annotations.comment_row(comment)")
    elif target == "citation":
        s.assign("reference", f"annotations.find_reference(record, {item})")
        if action == "delete":
            s.add("record.remove_reference(reference)")
            s.assign("result", f"{{'target': 'citation', 'action': 'delete', 'item_id': {item}}}")
        else:
            s.assign("references", f"record.set_reference_type(reference, {lit(args['litype'])})")
            s.assign("result", "[annotations.reference_row(r) for r in references if r.link_id == "
                               f"{item}]")
    else:
        if action == "update":
            s.add(f"record.set_private_note({lit(args['text'])})")
            s.assign("result", "{'target': 'private_note', 'action': 'update', 'text': record.private_note()}")
        else:
            s.assign("result", "{'target': 'private_note', 'action': 'delete', 'deleted': "
                               "record.delete_private_note()}")
    return s


def render_list_labels(args: dict[str, Any]) -> Snippet:
    """Template of ``list_labels``."""
    return (Snippet("list_labels", "read").add_import("chemotion_api.mcp.data", "annotations")
            .assign("result", f"annotations.labels(instance, refresh={lit(args.get('refresh', False))})"))


def _type(types: Any, description: str) -> dict[str, Any]:
    return {"enum": list(types), "description": description}


TOOLS = [
    Tool(
        name="add_comment",
        description=(
            "Add a comment to a sample, reaction, research plan, wellplate, screen, device description, "
            "macromolecule sample or cell line the user may edit. `result` is the new comment `{id, content, "
            "section, status, submitter}`. Writes one comment (visible to everyone who can read the record; "
            "the ELN notifies the collection owners). `section` is a part of the record, default the record as "
            "a whole (`header`); sections per type: " + _SECTION_TEXT + "."),
        input_schema={
            "type": "object",
            "properties": {
                "type": _type(SECTIONS, "Element type of the record."),
                "id": int_id("Database id of the record."),
                "content": {"type": "string", "minLength": 1, "maxLength": 5000, "description": "The comment text."},
                "section": {"type": "string", "minLength": 1, "maxLength": 100,
                            "description": "Section to comment on (see the tool description); default header."},
            },
            "required": ["type", "id", "content"],
            "additionalProperties": False,
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("elements.get", "AbstractElement.add_comment", "annotations.comment_row"),
        render=render_add_comment,
    ),
    Tool(
        name="add_literature",
        description=(
            "Cite one paper on one element, or on up to 50 elements of one type, by its DOI or its https URL (give "
            "exactly one). `result` is a list with one entry per element: `{type, id, references}` where "
            "`references` are all of its citations `{id, link_id, title, doi, url, litype}`. With a DOI the "
            "BibTeX is fetched through the ELN from doi.org. Writes the citations one element after the other: "
            "a failure part-way leaves the elements already done cited. The ELN reuses an existing literature "
            "record with the same DOI or URL. A cell line's citation is filed on its cell line material, so it "
            "shows on every cell line sample of that material."),
        input_schema={
            "type": "object",
            "properties": {
                "type": _type(REFERENCEABLE_TYPES, "Element type of all the records."),
                "ids": {"type": "array", "minItems": 1, "maxItems": 50, "uniqueItems": True,
                        "items": {"type": "integer", "minimum": 1}, "description": "Ids of the records to cite on."},
                "doi": {"type": "string", "pattern": r"^10\.\S+/\S+$", "maxLength": 300,
                        "description": "DOI such as 10.1000/xyz123."},
                "url": {"type": "string", "pattern": r"^https://\S+$", "maxLength": 2000,
                        "description": "https URL of the paper."},
                "litype": {"enum": list(REFERENCE_TYPES), "default": "citedOwn",
                           "description": "How the record cites it."},
            },
            "required": ["type", "ids"],
            "additionalProperties": False,
            "oneOf": [{"required": ["doi"]}, {"required": ["url"]}],
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("elements.get_many", "Instance.doi_metadata", "AbstractElement.add_reference",
               "annotations.reference_row"),
        render=render_add_literature,
    ),
    Tool(
        name="edit_notes",
        description=(
            "Change one comment, citation or private note per call. `target` picks the kind: comment (action "
            "update with `text`, resolve, or delete; `item_id` is the comment id; only the author can update or "
            "delete, and a resolved comment cannot be updated), citation (action set_type with `litype`, or "
            "delete; `item_id` is the `link_id` of the citation; on a cell line this changes the citation of its "
            "cell line material, for every sample of it) or private_note (action update with `text`, "
            "which creates or replaces your note, or delete; no `item_id`; samples, reactions, wellplates, "
            "screens and research plans only). `result` is the changed item (a deletion: what was deleted). "
            "Delete is destructive and needs `confirm: true`."),
        input_schema={
            "type": "object",
            "properties": {
                "type": _type(SECTIONS, "Element type of the record."),
                "id": int_id("Database id of the record."),
                "target": {"enum": ["comment", "citation", "private_note"], "description": "What to change."},
                "action": {"enum": ["update", "resolve", "delete", "set_type"], "description": "What to do."},
                "item_id": int_id("Comment id, or citation link_id."),
                "text": {"type": "string", "minLength": 1, "maxLength": 5000, "description": "New text."},
                "litype": {"enum": list(REFERENCE_TYPES), "description": "New citation type (set_type)."},
                "confirm": {"const": True, "description": "Must be true for action delete."},
            },
            "required": ["type", "id", "target", "action"],
            "additionalProperties": False,
            "allOf": [
                {"if": {"properties": {"target": {"const": "comment"}}, "required": ["target"]},
                 "then": {"properties": {"action": {"enum": ["update", "resolve", "delete"]}},
                          "required": ["item_id"]}},
                {"if": {"properties": {"target": {"const": "citation"}}, "required": ["target"]},
                 "then": {"properties": {"action": {"enum": ["set_type", "delete"]}}, "required": ["item_id"]}},
                {"if": {"properties": {"target": {"const": "private_note"}}, "required": ["target"]},
                 "then": {"properties": {"action": {"enum": ["update", "delete"]},
                                         "type": {"enum": list(NOTEABLE_TYPES)}}, "not": {"required": ["item_id"]}}},
                {"if": {"properties": {"action": {"const": "update"}}, "required": ["action"]},
                 "then": {"required": ["text"]}},
                {"if": {"properties": {"action": {"const": "set_type"}}, "required": ["action"]},
                 "then": {"required": ["litype"]}},
                {"if": {"properties": {"action": {"const": "delete"}}, "required": ["action"]},
                 "then": {"required": ["confirm"]}},
            ],
        },
        effect="destructive", work_package=WORK_PACKAGE,
        calls=("elements.get", "annotations.find_comment", "annotations.find_reference", "annotations.comment_row",
               "annotations.reference_row", "Comment.update", "Comment.resolve", "Comment.delete",
               "AbstractElement.remove_reference", "AbstractElement.set_reference_type",
               "AbstractElement.set_private_note", "AbstractElement.private_note",
               "AbstractElement.delete_private_note"),
        render=render_edit_notes,
    ),
    Tool(
        name="list_labels",
        description=(
            "List the labels you can set on records: own, global and public labels. `result` is a list of "
            "`{id, title, color, description, access_level}` (access_level 0 is private, 1 or 2 shared). "
            "Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {"refresh": {"type": "boolean", "default": False,
                                       "description": "Fetch the labels again instead of using the cached list."}},
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("annotations.labels", "Instance.get_user_labels"),
        render=render_list_labels,
    ),
]
