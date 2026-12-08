"""Extended exchange tools (M8.3): import and export, structure images, file download, collection sharing.

Paths are paths in the caller's Python environment; the server never opens them.
"""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.data.ext_exchange import PERMISSIONS
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.reports import REACTION_SMILES_NOTATIONS
from chemotion_api.mcp.tools.elements import BUILTIN, generic_name_prop, int_id, needs_generic_name, record_ref_schema

WORK_PACKAGE = "M8.3"
_IMPORT = ("chemotion_api.mcp.data", "ext_exchange")
_CONFIRM = {"const": True, "description": "Must be true: confirms the destructive action."}
_PATH = {"type": "string", "minLength": 1, "maxLength": 4096}
_OVERWRITE = {"type": "boolean", "description": "Replace the target file when it exists (needs confirm); default false "
                                                "refuses an existing file."}


def _overwrite_rule() -> dict[str, Any]:
    return {"if": {"properties": {"overwrite": {"const": True}}, "required": ["overwrite"]},
            "then": {"required": ["confirm"]}}


def render_import_samples(args: dict[str, Any]) -> Snippet:
    """Template of ``import_samples``."""
    s = Snippet("import_samples", "write").add_import(*_IMPORT)
    s.assign("collection", f"instance.get_collection_by_id({lit(args['collection_id'])})")
    wait = lit(args.get("wait", True))
    s.assign("outcome", f"collection.import_samples({lit(args['path'])}, as_chemicals={lit(args.get('as_chemicals', False))}, "
                        f"wait={wait}, timeout={lit(args.get('timeout', 300))})")
    return s.assign("result", "ext_exchange.import_result(outcome)")


def render_export_records(args: dict[str, Any]) -> Snippet:
    """Template of ``export_records``."""
    s = Snippet("export_records", "read").add_import("chemotion_api.mcp.data", "collections", "elements", "ext_exchange")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find(root, id={lit(args['collection_id'])})")
    s.assign("records", f"elements.get_many(instance, {lit(args['records'])})")
    s.assign("target", f"ext_exchange.free_path({lit(args['path'])}, {lit(args.get('overwrite', False))})")
    if args["action"] == "elements":
        columns = f", columns={lit(args['columns'])}" if args.get("columns") else ""
        s.assign("saved", f"collection.export_elements(target, *records, file_format={lit(args.get('file_format', 'xlsx'))}{columns})")
    else:
        s.assign("saved", f"collection.export_reaction_smiles(target, *records, notation={lit(args.get('notation', 'SM>R>P'))})")
    return s.assign("result", "ext_exchange.written(saved)")


def render_transfer_collection_zip(args: dict[str, Any]) -> Snippet:
    """Template of ``transfer_collection_zip``."""
    s = Snippet("transfer_collection_zip", "write").add_import("chemotion_api.mcp.data", "collections", "ext_exchange")
    if args["action"] == "export":
        s.assign("root", "instance.get_root_collection()")
        s.assign("collection", f"collections.find_own(root, id={lit(args['collection_id'])})")
        s.assign("target", f"ext_exchange.free_path({lit(args['path'])}, False)")
        s.assign("saved", f"collection.export_zip(target, timeout={lit(args.get('timeout', 900))})")
        return s.assign("result", "ext_exchange.written(saved)")
    s.assign("created", f"instance.import_zip({lit(args['path'])})")
    return s.assign("result", "ext_exchange.imported_collections(created)")


def render_get_structure_image(args: dict[str, Any]) -> Snippet:
    """Template of ``get_structure_image``."""
    s = Snippet("get_structure_image", "read").add_import(*_IMPORT)
    products = f", products_only={lit(args['products_only'])}" if "products_only" in args else ""
    s.assign("svg", f"ext_exchange.structure_svg(instance, {lit(args['kind'])}, {lit(args['id'])}{products})")
    path = lit(args.get("path"))
    return s.assign("result", f"ext_exchange.deliver_svg(svg, {path}, {lit(args.get('overwrite', False))})")


def render_download_file(args: dict[str, Any]) -> Snippet:
    """Template of ``download_file``."""
    s = Snippet("download_file", "read").add_import("chemotion_api.mcp.data", "elements", "ext_exchange")
    generic = f", {lit(args['generic_name'])}" if args.get("generic_name") else ""
    s.assign("record", f"elements.get(instance, {lit(args['type'])}, {lit(args['id'])}{generic})")
    s.add("record.load()")
    s.assign("attachment", f"ext_exchange.find_file(record, {lit(args['attachment_id'])}, "
                           f"{lit(args.get('analysis_id'))}, {lit(args.get('dataset_id'))})")
    return s.assign("result", f"ext_exchange.download(attachment, {lit(args['directory'])}, {lit(args.get('overwrite', False))})")


def _targets(args: dict[str, Any]) -> str:
    return f"ext_exchange.resolve_targets(instance, {lit(args['targets'])})"


def render_share_collection(args: dict[str, Any]) -> Snippet:
    """Template of ``share_collection``."""
    action = args["action"]
    effects = {
        "unshare": f"revokes the shares of collection {args['collection_id']} with "
                   f"{'everyone' if args.get('all') else lit(args.get('targets'))}; they lose access.",
        "take_ownership": f"makes you the owner of collection {args['collection_id']} and everything in it; the "
                          "former owner keeps a ManageShares share.",
    }
    effect = "destructive" if action in effects else ("read" if action == "list" else "write")
    s = Snippet("share_collection", effect, effects.get(action)).add_import("chemotion_api.mcp.data", "collections",
                                                                            "ext_exchange")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find(root, id={lit(args['collection_id'])}, allow_all=False)")
    if action == "list":
        return s.assign("result", "ext_exchange.share_rows(collection.get_shares())")
    if action == "share":
        s.assign("users", _targets(args))
        s.add(f"collection.share(ext_exchange.permission({lit(args['permission'])}), *users, "
              f"detail_level={lit(args['detail_level'])}, "
              f"apply_to_subcollections={lit(args.get('apply_to_subcollections', False))})")
        return s.assign("result", "ext_exchange.share_rows(collection.get_shares())")
    if action == "update":
        perm = f"ext_exchange.permission({lit(args['permission'])})" if "permission" in args else "None"
        s.assign("changed", f"collection.update_share({lit(args['share_id'])}, permission_level={perm}, "
                            f"detail_level={lit(args.get('detail_level'))}, "
                            f"apply_to_subcollections={lit(args.get('apply_to_subcollections', False))})")
        return s.assign("result", "ext_exchange.share_rows(collection.get_shares())")
    if action == "unshare":
        if args.get("all"):
            s.assign("removed", "collection.unshare(all=True)")
        else:
            s.assign("users", _targets(args))
            s.assign("removed", "collection.unshare(*users)")
        return s.assign("result", "{'removed': removed, 'shares': ext_exchange.share_rows(collection.get_shares())}")
    s.assign("taken", "collection.take_ownership()")
    return s.assign("result", "ext_exchange.ownership_row(collection, taken)")


_TARGETS = {
    "type": "array", "minItems": 1, "maxItems": 20,
    "items": {"type": "object", "additionalProperties": False,
              "properties": {"person": {"type": "string", "minLength": 2, "maxLength": 200,
                                        "description": "Full name or abbreviation of one person (must match exactly one)."},
                             "group_id": int_id("Id of one of your groups.")},
              "oneOf": [{"required": ["person"]}, {"required": ["group_id"]}]},
    "description": "People ({person: name}) and groups ({group_id}) to share with or revoke."}

TOOLS = [
    Tool(
        name="import_samples",
        description=(
            "Import samples from an SDF, MOL, CSV or XLSX file into one of your collections (the file is a path in "
            "the caller's Python environment; spreadsheets use the ELN's import template columns). `result` is "
            "{level, message, ok}: the ELN's own report ('success', 'warning' for a partial import, 'error'), as "
            "found after polling your notifications up to `timeout` seconds. Effect: uploads the file in one request "
            "and the ELN creates the samples in a background job; a failure or timeout while waiting leaves what "
            "the job has imported. With wait false the import is only started."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Id of the collection to import into (one of your own)."),
                "path": {**_PATH, "description": "Local path of the .sdf, .mol, .csv or .xlsx file."},
                "as_chemicals": {"type": "boolean", "description": "Import as inventory chemicals (default false)."},
                "wait": {"type": "boolean", "description": "Wait for the ELN's report (default true)."},
                "timeout": {"type": "number", "minimum": 1, "maximum": 3600,
                            "description": "Seconds to wait for the report (default 300)."}},
            "required": ["collection_id", "path"], "additionalProperties": False},
        effect="write", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_collection_by_id", "Collection.import_samples", "ext_exchange.import_result"),
        render=render_import_samples),
    Tool(
        name="export_records",
        description=(
            "Export samples, reactions and wellplates of a collection to a local file. `action` elements writes a "
            "table (xlsx, or sdf for the samples) with the default columns or the given `columns`; "
            "reaction_smiles writes one reaction SMILES per line for reactions. `result` is {path, bytes}, "
            "path null when the ELN had nothing to export. Changes nothing in the ELN; writes the file at `path` "
            "(refused if it exists, unless `overwrite` with `confirm`)."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["elements", "reaction_smiles"], "description": "Table export or reaction SMILES."},
                "collection_id": int_id("Id of the collection the records are in."),
                "records": {"type": "array", "minItems": 1, "maxItems": 200,
                            "items": record_ref_schema(["sample", "reaction", "wellplate"], "One record."),
                            "description": "The records to export; reaction_smiles takes reactions only."},
                "path": {**_PATH, "description": "Local path of the file to write."},
                "file_format": {"enum": ["xlsx", "sdf"], "description": "elements: file format (default xlsx)."},
                "columns": {"type": "object", "maxProperties": 7,
                            "additionalProperties": {"type": "array", "maxItems": 200, "items": {"type": "string"}},
                            "description": "elements: {table: [column, ...]} for sample, molecule, reaction, "
                                           "wellplate, analyses, chemicals, components."},
                "notation": {"enum": list(REACTION_SMILES_NOTATIONS),
                             "description": "reaction_smiles: notation (default SM>R>P)."},
                "overwrite": _OVERWRITE, "confirm": _CONFIRM},
            "required": ["action", "collection_id", "records", "path"],
            "allOf": [_overwrite_rule()], "additionalProperties": False},
        effect="read", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_root_collection", "collections.find", "elements.get_many", "ext_exchange.free_path",
               "Collection.export_elements", "Collection.export_reaction_smiles", "ext_exchange.written"),
        render=render_export_records),
    Tool(
        name="transfer_collection_zip",
        description=(
            "Export one of your collections as the ELN's native ZIP archive to a local path, or import such an "
            "archive. export: `result` is {path, bytes}; the ELN builds it in a background job, emails you that "
            "it is ready, and the file is then downloaded (an existing file is never replaced). import: `result` is "
            "[{id, path, label}] of the collections that are new afterwards. Effect: export starts a server job and "
            "sends the email; import creates collections and their records."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["export", "import"], "description": "Export a collection or import an archive."},
                "collection_id": int_id("export: id of the collection."),
                "path": {**_PATH, "description": "export: local path of the ZIP to write; import: local path of the ZIP."},
                "timeout": {"type": "number", "minimum": 1, "maximum": 3600,
                            "description": "export: seconds to wait for the archive (default 900)."}},
            "required": ["action", "path"],
            "allOf": [{"if": {"properties": {"action": {"const": "export"}}, "required": ["action"]},
                       "then": {"required": ["collection_id"]},
                       "else": {"properties": {"collection_id": False, "timeout": False}}}],
            "additionalProperties": False},
        effect="write", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_root_collection", "collections.find_own", "ext_exchange.free_path",
               "Collection.export_zip", "ext_exchange.written", "Instance.import_zip",
               "ext_exchange.imported_collections"),
        render=render_transfer_collection_zip),
    Tool(
        name="get_structure_image",
        description=(
            "Get the structure image of a sample (its stored image) or a reaction (its stored image, or the scheme "
            "the ELN renders from the reaction's current materials with kind reaction_scheme) as SVG. `result` is "
            "{svg} with the SVG text, or, when `path` is given, the file is written there and `result` is "
            "{path, bytes}. Changes nothing in the ELN; a file at `path` is not replaced unless `overwrite` with "
            "`confirm`."),
        input_schema={
            "type": "object",
            "properties": {
                "kind": {"enum": ["sample", "reaction", "reaction_scheme"],
                         "description": "Which image: stored sample image, stored reaction image or rendered scheme."},
                "id": int_id("Id of the sample or reaction."),
                "products_only": {"type": "boolean", "description": "reaction_scheme: draw only the products."},
                "path": {**_PATH, "description": "Local path to write the SVG to instead of returning the text."},
                "overwrite": _OVERWRITE, "confirm": _CONFIRM},
            "required": ["kind", "id"], "allOf": [_overwrite_rule()], "additionalProperties": False},
        effect="read", work_package=WORK_PACKAGE, extended=True,
        calls=("ext_exchange.structure_svg", "ext_exchange.deliver_svg"), render=render_get_structure_image),
    Tool(
        name="download_file",
        description=(
            "Download a stored file into a local directory, under its stored name: a file of a record's Attachments "
            "tab (attachment_id; wellplates, research plans and the like, samples and reactions have none), or of a dataset of one of its analyses (with analysis_id and dataset_id; "
            "list_files shows the ids). `result` is {id, filename, path, bytes}. Changes nothing in the ELN; an "
            "existing local file is not replaced unless `overwrite` with `confirm`."),
        input_schema={
            "type": "object",
            "properties": {
                "type": {"enum": BUILTIN + ["generic"], "description": "Element type of the record."},
                "id": int_id("Database id of the record."),
                "generic_name": generic_name_prop(),
                "attachment_id": int_id("Id of the file."),
                "analysis_id": int_id("Id of the analysis, for a file of a dataset."),
                "dataset_id": int_id("Id of the dataset (with analysis_id)."),
                "directory": {**_PATH, "description": "Local directory to save into (it must exist)."},
                "overwrite": _OVERWRITE, "confirm": _CONFIRM},
            "required": ["type", "id", "attachment_id", "directory"],
            "dependentRequired": {"analysis_id": ["dataset_id"], "dataset_id": ["analysis_id"]},
            "allOf": [needs_generic_name(), _overwrite_rule()], "additionalProperties": False},
        effect="read", work_package=WORK_PACKAGE, extended=True,
        calls=("elements.get", "AbstractElement.load", "ext_exchange.find_file", "ext_exchange.download"),
        render=render_download_file),
    Tool(
        name="share_collection",
        description=(
            "List, create, change or revoke shares of one of your collections, or accept an ownership offer. "
            "`list` returns the shares; `share` gives people or groups (`targets`) a `permission` and a "
            "`detail_level` 0-10 for all element types (10 also lets them export; ELN v4 emails each recipient); "
            "`update` changes one share by `share_id`; `unshare` revokes the shares with `targets` or `all`; "
            "`take_ownership` makes you the owner of a collection shared with you at PassOwnership. `result` is "
            "the list of shares ({id, shared_with, shared_with_id, shared_with_type, permission_level, "
            "*_detail_level}); unshare returns {removed, shares}; take_ownership {id, label, collection}. "
            "Effect: `share`, `update`, `unshare` and `take_ownership` change who can see or edit the records; "
            "a person must match exactly one ELN user. unshare and take_ownership need `confirm`."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["list", "share", "update", "unshare", "take_ownership"],
                           "description": "What to do."},
                "collection_id": int_id("Id of the collection."),
                "targets": _TARGETS,
                "permission": {"enum": PERMISSIONS,
                               "description": "share (required) or update: the permission level, ReadElements < "
                                              "EditElements < AddElements < RemoveElements < ManageShares < PassOwnership."},
                "detail_level": {"type": "integer", "minimum": 0, "maximum": 10,
                                 "description": "share (required) or update: disclosure level 0-10 for every element type."},
                "apply_to_subcollections": {"type": "boolean", "description": "share or update: cascade to sub-collections."},
                "share_id": int_id("update: id of the share, from list."),
                "all": {"const": True, "description": "unshare: revoke every share of the collection."},
                "confirm": _CONFIRM},
            "required": ["action", "collection_id"],
            "allOf": [
                {"if": {"properties": {"action": {"const": "share"}}, "required": ["action"]},
                 "then": {"required": ["targets", "permission", "detail_level"]}},
                {"if": {"properties": {"action": {"const": "update"}}, "required": ["action"]},
                 "then": {"required": ["share_id"], "anyOf": [{"required": ["permission"]}, {"required": ["detail_level"]}]}},
                {"if": {"properties": {"action": {"const": "unshare"}}, "required": ["action"]},
                 "then": {"required": ["confirm"], "oneOf": [{"required": ["targets"]}, {"required": ["all"]}]}},
                {"if": {"properties": {"action": {"const": "take_ownership"}}, "required": ["action"]},
                 "then": {"required": ["confirm"]}},
            ],
            "additionalProperties": False},
        effect="destructive", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_root_collection", "collections.find", "Collection.get_shares", "ext_exchange.share_rows",
               "ext_exchange.resolve_targets", "ext_exchange.permission", "Collection.share", "Collection.update_share",
               "Collection.unshare", "Collection.take_ownership", "ext_exchange.ownership_row"),
        render=render_share_collection),
]
