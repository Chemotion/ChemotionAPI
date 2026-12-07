"""Collection tools (M2.1): browse, create and change collections, check rights, add or remove records."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import BUILTIN, int_id, record_ref_schema

WORK_PACKAGE = "M2.1"
_IMPORT = ("chemotion_api.mcp.data", "collections", "elements")
_LABEL = {"type": "string", "minLength": 1, "maxLength": 255, "pattern": r"^[^/]+$"}
_PARTS = ["sharing", "metadata", "inventory", "literature", "counts"]


def render_list_collections(args: dict[str, Any]) -> Snippet:
    """Template of ``list_collections``."""
    opts = f"include_shared={lit(args.get('include_shared', True))}, max_depth={lit(args.get('max_depth'))}"
    return (Snippet("list_collections", "read").add_import("chemotion_api.mcp.data", "collections")
            .assign("result", f"collections.list_collections(instance, {opts})"))


def render_get_collection(args: dict[str, Any]) -> Snippet:
    """Template of ``get_collection``."""
    which = f"id={lit(args['id'])}" if "id" in args else f"path={lit(args['path'])}"
    parts = f", parts={lit(args['parts'])}" if args.get("parts") else ""
    return (Snippet("get_collection", "read").add_import("chemotion_api.mcp.data", "collections")
            .assign("result", f"collections.get_collection(instance, {which}{parts})"))


def render_get_collection_graph(args: dict[str, Any]) -> Snippet:
    """Template of ``get_collection_graph``."""
    s = Snippet("get_collection_graph", "read").add_import("chemotion_api.mcp.data", "collections")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find(root, id={lit(args['collection_id'])})")
    return s.assign("result", "collection.graph()")


def _parent_lookup(parent: dict[str, Any] | None) -> str:
    if parent is None:
        return "root"
    if "id" in parent:
        return f"collections.find_own(root, id={lit(parent['id'])})"
    return f"collections.find_own(root, path={lit(parent['path'])})"


def render_create_collection(args: dict[str, Any]) -> Snippet:
    """Template of ``create_collection``."""
    s = Snippet("create_collection", "write").add_import("chemotion_api.mcp.data", "collections")
    s.assign("root", "instance.get_root_collection()")
    s.assign("parent", _parent_lookup(args.get("parent")))
    if args.get("allow_existing"):
        s.assign("new", f"parent.get_or_create_collection({lit(args['label'])})")
    else:
        s.assign("before", "collections.ids(root)")
        s.add(f"parent.add_collection({lit(args['label'])})", "root.save()")
        s.assign("new", "collections.created_since(root, before)")
    s.assign("result", "{'id': new.id, 'path': new.get_path()}")
    return s


def render_update_collection(args: dict[str, Any]) -> Snippet:
    """Template of ``update_collection``."""
    cid = lit(args["id"])
    s = Snippet("update_collection", "write").add_import("chemotion_api.mcp.data", "collections")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find_own(root, id={cid}, editable=True)")
    if "label" in args:
        s.add(f"collection.label = {lit(args['label'])}", "root.save()")
    elif "move_to" in args:
        dest = args["move_to"]
        if dest is None:
            s.assign("destination", "root")
        else:
            which = f"id={lit(dest['id'])}" if "id" in dest else f"path={lit(dest['path'])}"
            s.assign("destination", f"collections.find_own(root, {which}, editable=True)")
        s.add("collections.check_not_inside(collection, destination)",
              "collection.move(destination.get_path() or '/')", "root.save()")
    elif "position" in args:
        s.add(f"collections.place(collection, {lit(args['position'])})", "root.save()")
    else:
        s.add(f"collection.save_metadata({lit(args['metadata'])})")
    s.assign("result", f"collections.collection_row(instance.get_collection_by_id({cid}))")
    return s


def render_check_selection_rights(args: dict[str, Any]) -> Snippet:
    """Template of ``check_selection_rights``."""
    s = Snippet("check_selection_rights", "read").add_import(*_IMPORT)
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find(root, id={lit(args['collection_id'])})")
    s.assign("records", f"elements.get_many(instance, {lit(args['elements'])})")
    return s.assign("result", "collection.check_selection_rights(*records)")


def _source(args: dict[str, Any]) -> str:
    if args.get("source_collection_id") is None:
        return "root"
    return f"collections.find(root, id={lit(args['source_collection_id'])})"


def render_add_elements_to_collection(args: dict[str, Any]) -> Snippet:
    """Template of ``add_elements_to_collection``."""
    s = Snippet("add_elements_to_collection", "write").add_import(*_IMPORT)
    s.assign("root", "instance.get_root_collection()")
    s.assign("source", _source(args))
    s.assign("destination", f"collections.find(root, id={lit(args['destination_collection_id'])})")
    s.assign("records", f"elements.get_many(instance, {lit(args['elements'])})")
    s.add("source.assign_elements(destination, *records)")
    return s.assign("result", "{'destination': collections.collection_row(destination), "
                              "'added': elements.summaries(records)}")


def render_organize(args: dict[str, Any]) -> Snippet:
    """Template of ``organize``."""
    gn = {"generic_name": args["generic_name"]} if args.get("generic_name") else {}
    refs = lit([{"type": args["type"], "id": i} | gn for i in args["ids"]])
    cid = lit(args["collection_id"])
    if args["action"] == "add":
        s = Snippet("organize", "write").add_import(*_IMPORT)
        s.assign("root", "instance.get_root_collection()")
        s.assign("source", _source(args))
        s.assign("destination", f"collections.find(root, id={cid})")
        s.assign("records", f"elements.get_many(instance, {refs})")
        s.add("source.assign_elements(destination, *records)")
        return s.assign("result", "{'action': 'add', 'collection': collections.collection_row(destination), "
                                  "'records': elements.summaries(records)}")
    names = f"{len(args['ids'])} {args['type']} record(s) (ids {', '.join(str(i) for i in args['ids'])})"
    s = Snippet("organize", "destructive",
                f"removes {names} from collection {args['collection_id']}; the records are not deleted and stay "
                f"in 'All' and in their other collections.")
    s.add_import(*_IMPORT)
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find(root, id={cid}, allow_all=False)")
    s.assign("records", f"elements.get_many(instance, {refs})")
    s.assign("locked", "collection.remove_elements(*records)")
    return s.assign("result", "{'action': 'remove', 'collection': collections.collection_row(collection), "
                              "'removed': [r.id for r in records if r.id not in locked], "
                              "'locked_sample_ids': locked}")


def _id_or_path(description: str) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "description": description,
            "properties": {"id": int_id("Collection id."),
                           "path": {"type": "string", "minLength": 1, "maxLength": 2000,
                                    "description": "Absolute collection path such as '/Projects/Team'."}},
            "oneOf": [{"required": ["id"]}, {"required": ["path"]}]}


_ELEMENTS = {"type": "array", "minItems": 1, "maxItems": 100,
             "items": record_ref_schema(BUILTIN + ["generic"], "One record."),
             "description": "The records, up to 100."}

TOOLS = [
    Tool(
        name="list_collections",
        description=(
            "List the signed-in user's collections (own as a tree, plus those shared with them). `result` is a list "
            "of `{id, path, label, depth, shared_with_me, shared, is_locked, position, permission_level, owner}` "
            "in tree order, parents before children, own collections first; `permission_level` and `owner` are set "
            "only for collections shared with the user, `shared` says the user shared it with others. Address a "
            "collection by `id`: paths of shared collections can repeat those of own ones. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "include_shared": {"type": "boolean", "default": True,
                                   "description": "Also list the collections shared with the user."},
                "max_depth": {"type": "integer", "minimum": 1, "maximum": 20,
                              "description": "Only this many levels below the top (1 = top level only)."},
            },
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("collections.list_collections", "RootCollection.walk"),
        render=render_list_collections,
    ),
    Tool(
        name="get_collection",
        description=(
            "Read one collection: its place, its sharing, its metadata, its inventory and, with 'literature' in "
            "parts, the references cited on it and its elements. `result` is the collection's `{id, path, label, "
            "...}` (see list_collections) plus one key per requested part: `sharing` (the shares, own collections "
            "you manage only, else null), `metadata` (own collections only, else null), `inventory`, `literature` "
            "(`{collection, sample, reaction, research_plan}` lists of references) and `counts` (records per "
            "built-in type). Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "id": int_id("Collection id (own, shared with you, or the id of 'All')."),
                "path": {"type": "string", "minLength": 1, "maxLength": 2000,
                         "description": "Absolute path of an own collection, e.g. '/Projects/Team'."},
                "parts": {"type": "array", "items": {"enum": _PARTS}, "uniqueItems": True, "maxItems": 5,
                          "description": "What to add: sharing, metadata, inventory, literature, counts."},
            },
            "additionalProperties": False,
            "oneOf": [{"required": ["id"]}, {"required": ["path"]}],
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("collections.get_collection", "Collection.get_shares", "Collection.metadata",
               "Collection.inventory_label", "Collection.references"),
        render=render_get_collection,
    ),
    Tool(
        name="get_collection_graph",
        description=(
            "The graph of one collection as the sample explorer shows it: its samples, reactions and molecules. "
            "`result` is `{samples: [{id, ancestry, molecule_id, name, short_label, sample_svg_file}], reactions: "
            "[{id, name, short_label, starting_material_ids, reactant_ids, product_ids, created_at, updated_at, "
            "reaction_svg_file}], molecules: [{id, cano_smiles, inchikey, iupac_name}]}`. Fails with a clear "
            "message when the server has the sample explorer switched off. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {"collection_id": int_id("Id of the collection (own or shared with you).")},
            "required": ["collection_id"],
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find", "Collection.graph"),
        render=render_get_collection_graph,
    ),
    Tool(
        name="create_collection",
        description=(
            "Create a new collection (folder) in the user's ELN, at the top level or inside one of the user's own "
            "collections. `result` is `{id, path}` of the new collection. Writes one collection. With "
            "`allow_existing` an existing collection of that label under the parent is returned instead of "
            "creating a duplicate; without it a second collection with the same label is created."),
        input_schema={
            "type": "object",
            "properties": {
                "label": dict(_LABEL, description="Label of the new collection (no '/')."),
                "parent": {"description": "Where to create it: an own collection by id or path, or null for the "
                                          "top level.",
                           "anyOf": [{"type": "null"}, _id_or_path("The parent collection.")]},
                "allow_existing": {"type": "boolean", "default": False,
                                   "description": "Return the existing child with this label instead of "
                                                  "creating another."},
            },
            "required": ["label"],
            "additionalProperties": False,
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("collections.find_own", "collections.ids", "collections.created_since", "RootCollection.save",
               "Collection.add_collection",
               "AbstractCollection.get_or_create_collection", "Instance.get_root_collection",
               "AbstractCollection.get_path"),
        render=render_create_collection,
    ),
    Tool(
        name="update_collection",
        description=(
            "Change one of the user's own collections: rename, move, place among siblings, or write its "
            "publication metadata. Give exactly one of `label`, `move_to`, `position` or `metadata`. `result` is "
            "the updated collection `{id, path, label, ...}`. Writes the collection tree (saving the tree also "
            "renumbers the positions of own collections); `metadata` replaces the whole metadata dict. Locked "
            "collections are refused."),
        input_schema={
            "type": "object",
            "properties": {
                "id": int_id("Id of the own collection to change."),
                "label": dict(_LABEL, description="New label (no '/')."),
                "move_to": {"description": "New parent: an own collection by id or path, or null for the top level.",
                            "anyOf": [{"type": "null"}, _id_or_path("The new parent collection.")]},
                "position": {"type": "integer", "minimum": 1,
                             "description": "New place among the siblings, from 1."},
                "metadata": {"type": "object", "minProperties": 1,
                             "description": "Publication metadata (DataCite keys such as title, description, "
                                            "creators, subjects); replaces the stored metadata."},
            },
            "required": ["id"],
            "additionalProperties": False,
            "oneOf": [{"required": ["label"]}, {"required": ["move_to"]}, {"required": ["position"]},
                      {"required": ["metadata"]}],
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find_own", "collections.check_not_inside", "collections.place",
               "collections.collection_row", "AbstractCollection.get_root", "RootCollection.save",
               "AbstractCollection.get_path", "Collection.move", "Collection.save_metadata",
               "Instance.get_collection_by_id"),
        render=render_update_collection,
    ),
    Tool(
        name="check_selection_rights",
        description=(
            "Check whether you may delete, share, remove from the collection or edit a selection of records in "
            "one collection, and whether it holds a top-secret sample. `result` is `{deletion_allowed, "
            "sharing_allowed, remove_allowed, update_allowed, is_top_secret}`. Built-in types only. Changes "
            "nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Id of the collection that holds the records."),
                "elements": {"type": "array", "minItems": 1, "maxItems": 100,
                             "items": record_ref_schema(BUILTIN, "One record."),
                             "description": "The selection, up to 100 records."},
            },
            "required": ["collection_id", "elements"],
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find", "elements.get_many",
               "Collection.check_selection_rights"),
        render=render_check_selection_rights,
    ),
    Tool(
        name="add_elements_to_collection",
        description=(
            "Add existing records (samples, reactions, research plans, wellplates, screens, device descriptions, "
            "cell lines, macromolecule samples or generic elements) to a collection, as dragging them onto it in "
            "the UI does. The records stay where they are. `result` is `{destination, added}` (the collection and "
            "the records). Writes the membership of the records in the destination; fails if you may not add to "
            "it."),
        input_schema={
            "type": "object",
            "properties": {
                "destination_collection_id": int_id("Id of the collection that receives the records."),
                "source_collection_id": int_id("Id of a collection that holds the records; default 'All'."),
                "elements": _ELEMENTS,
            },
            "required": ["destination_collection_id", "elements"],
            "additionalProperties": False,
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find", "elements.get_many",
               "AbstractCollection.assign_elements", "collections.collection_row", "elements.summaries"),
        render=render_add_elements_to_collection,
    ),
    Tool(
        name="organize",
        description=(
            "Add existing records of one type to a collection, or remove them from one, as the ELN UI does. "
            "`result` is `{action, collection, ...}`: for `add` the records, for `remove` `removed` (ids) and "
            "`locked_sample_ids` (samples the ELN refused to remove, e.g. one that belongs to a reaction in the "
            "collection; a non-empty list means a partial result). Removing is destructive: it needs "
            "`confirm: true` and does not delete the records (they stay in 'All'); removing from 'All' is refused."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["add", "remove"], "description": "Add the records to the collection or remove them."},
                "collection_id": int_id("Id of the collection to add to or remove from."),
                "type": {"enum": BUILTIN + ["generic"], "description": "Element type of the records."},
                "generic_name": {"type": "string", "pattern": r"^\w{1,60}$",
                                 "description": "Klass name when type is 'generic'."},
                "ids": {"type": "array", "minItems": 1, "maxItems": 100, "uniqueItems": True,
                        "items": {"type": "integer", "minimum": 1}, "description": "Ids of the records, up to 100."},
                "source_collection_id": int_id("add only: a collection that holds the records; default 'All'."),
                "confirm": {"const": True, "description": "Must be true to remove records from a collection."},
            },
            "required": ["action", "collection_id", "type", "ids"],
            "additionalProperties": False,
            "allOf": [
                {"if": {"properties": {"action": {"const": "remove"}}, "required": ["action"]},
                 "then": {"required": ["confirm"], "not": {"required": ["source_collection_id"]}}},
                {"if": {"properties": {"type": {"const": "generic"}}, "required": ["type"]},
                 "then": {"required": ["generic_name"]}},
            ],
        },
        effect="destructive", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find", "elements.get_many",
               "AbstractCollection.assign_elements", "AbstractCollection.remove_elements",
               "collections.collection_row", "elements.summaries"),
        render=render_organize,
    ),
]
