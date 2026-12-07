"""Extended history and deletion tools (M8.3): version history and revert, delete records, delete a collection."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.data.ext_history import VERSIONED
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import BUILTIN, int_id, record_ref_schema

WORK_PACKAGE = "M8.3"
_CONFIRM = {"const": True, "description": "Must be true: confirms the destructive action."}


def render_record_history(args: dict[str, Any]) -> Snippet:
    """Template of ``record_history``."""
    action = args["action"]
    if action == "list":
        s = Snippet("record_history", "read").add_import("chemotion_api.mcp.data", "elements", "ext_history")
        s.assign("record", f"elements.get(instance, {lit(args['type'])}, {lit(args['id'])})")
        s.assign("versions", "record.versions()")
        return s.assign("result", f"ext_history.history(versions, {lit(args.get('limit', 20))})")
    fields = args.get("fields")
    what = f"fields {', '.join(fields)} of " if fields else "every revertible field of "
    text = (f"reverts {what}version {args['version_id']} of {args['type']} {args['id']} "
            "(the ELN applies it completely or not at all and records it as a new change).")
    s = Snippet("record_history", "destructive", text).add_import("chemotion_api.mcp.data", "elements", "ext_history")
    s.assign("record", f"elements.get(instance, {lit(args['type'])}, {lit(args['id'])})")
    s.assign("version", f"ext_history.find_version(record.versions(), {lit(args['version_id'])}, {lit(fields)})")
    s.add(f"version.revert({lit(fields)})")
    return s.assign("result", f"ext_history.reverted(record, {lit(args['version_id'])}, {lit(fields)})")


def render_delete_records(args: dict[str, Any]) -> Snippet:
    """Template of ``delete_records``."""
    names = ", ".join(f"{r['type']} {r['id']}" for r in args["records"])
    text = (f"withdraws {names} from every collection you own and destroys those left in none "
            f"(in collection {args['collection_id']}); the web client cannot undo it.")
    s = Snippet("delete_records", "destructive", text).add_import("chemotion_api.mcp.data", "collections",
                                                                  "elements", "ext_history")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find(root, id={lit(args['collection_id'])})")
    s.assign("records", f"elements.get_many(instance, {lit(args['records'])})")
    s.assign("kept", f"collection.delete_elements(*records, delete_subsamples={lit(bool(args.get('delete_subsamples')))})")
    return s.assign("result", "ext_history.delete_result(collection, records, kept)")


def render_delete_collection(args: dict[str, Any]) -> Snippet:
    """Template of ``delete_collection``."""
    which = f"id={lit(args['id'])}" if "id" in args else f"path={lit(args['path'])}"
    text = (f"deletes your collection ({which}); its sub-collections are kept by the ELN at the top level, and the "
            "records in it stay in your 'All' collection if they are in no other collection of yours.")
    s = Snippet("delete_collection", "destructive", text).add_import("chemotion_api.mcp.data", "collections")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find_own(root, {which}, editable=True)")
    s.assign("deleted", "collections.collection_row(collection)")
    s.add("collection.delete()", "root.save()")
    return s.assign("result", "deleted")


TOOLS = [
    Tool(
        name="record_history",
        description=(
            "Read or revert the change history of a sample, reaction, research plan, screen or wellplate "
            "(generic elements have none). `action` list: `result` is {total, versions: [{id, time, user, changes: "
            "[{klass_name, db_id, name, fields: [{name, label, old_value, new_value, current_value, revertible}]}]}]}, "
            "newest first, the newest `limit` of them. `action` revert: undoes what version `version_id` changed "
            "(all its revertible fields, or the named `fields`) and returns {type, id, version_id, fields}. "
            "Effect of revert: one request that the ELN applies completely or not at all; later edits of the same "
            "fields are overwritten; the ELN logs the revert as a new change."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["list", "revert"], "description": "list the history or revert one version."},
                "type": {"enum": list(VERSIONED), "description": "Element type."},
                "id": int_id("Database id of the record."),
                "limit": {"type": "integer", "minimum": 1, "maximum": 200,
                          "description": "list: newest versions to return (default 20)."},
                "version_id": int_id("revert: the id of the version, from the list."),
                "fields": {"type": "array", "minItems": 1, "maxItems": 50, "items": {"type": "string", "minLength": 1},
                           "description": "revert: only these field names (default every revertible field)."},
                "confirm": _CONFIRM},
            "required": ["action", "type", "id"],
            "allOf": [{"if": {"properties": {"action": {"const": "revert"}}, "required": ["action"]},
                       "then": {"required": ["version_id", "confirm"], "properties": {"limit": False}},
                       "else": {"properties": {"version_id": False, "fields": False, "confirm": False}}}],
            "additionalProperties": False},
        effect="destructive", work_package=WORK_PACKAGE, extended=True,
        calls=("elements.get", "AbstractElement.versions", "ext_history.history", "ext_history.find_version",
               "Version.revert", "ext_history.reverted"),
        render=render_record_history),
    Tool(
        name="delete_records",
        description=(
            "Delete records of a collection the way the web client does: the ELN withdraws each from every "
            "collection you own and destroys it only when it is then in none. A sample still in a reaction or "
            "wellplate, and a record that only others' shares show you, are kept. `result` is {collection_id, "
            "deleted: [{type, id}], kept: [{type, id, name, short_label}]}. Effect: one delete request that the "
            "web client cannot undo; deleting a reaction also withdraws its reactants and solvents (all its samples "
            "with `delete_subsamples`)."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Id of the collection the records are selected in."),
                "records": {"type": "array", "minItems": 1, "maxItems": 100,
                            "items": record_ref_schema(BUILTIN + ["generic"], "One record."),
                            "description": "The records to delete, named one by one, up to 100."},
                "delete_subsamples": {"type": "boolean",
                                      "description": "Deleting a reaction: also withdraw all its samples, products included."},
                "confirm": _CONFIRM},
            "required": ["collection_id", "records", "confirm"], "additionalProperties": False},
        effect="destructive", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_root_collection", "collections.find", "elements.get_many", "Collection.delete_elements",
               "ext_history.delete_result"),
        render=render_delete_records),
    Tool(
        name="delete_collection",
        description=(
            "Delete one of your own collections, by id or path. `result` is the deleted collection's row {id, "
            "path, label, ...}. Effect: saves the collection tree without it; its sub-collections are not deleted, "
            "the ELN keeps them at the top level (delete them first to remove a branch); records in it stay in your "
            "'All' collection when no other collection of yours holds them (delete_records removes records). Locked "
            "collections and ones shared with you are refused."),
        input_schema={
            "type": "object",
            "properties": {
                "id": int_id("Id of the collection."),
                "path": {"type": "string", "minLength": 1, "maxLength": 2000,
                         "description": "Absolute collection path such as '/Projects/Team'."},
                "confirm": _CONFIRM},
            "required": ["confirm"],
            "oneOf": [{"required": ["id"]}, {"required": ["path"]}], "additionalProperties": False},
        effect="destructive", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_root_collection", "collections.find_own", "collections.collection_row",
               "Collection.delete", "RootCollection.save"),
        render=render_delete_collection),
]
