"""Analysis and file tools (M4.1): the analyses tab of a record and the files of its Attachments tab.

An "element with an analyses tab" is a record of any type except vessels; records are looked up with the
helper of the record tools (``elements.get``), so a snippet works for every built-in type and generic elements.
"""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import BUILTIN, generic_name_prop, int_id, needs_generic_name

#: Record types that have an analyses tab (and an Attachments tab): every built-in type and generic elements.
RECORD_TYPES = [*BUILTIN, "generic"]
PATH = {"type": "string", "minLength": 1, "maxLength": 1024}


#: Types whose record has an Attachments tab (the ELN lists no attachments of the others).
FILE_TYPES = ["wellplate", "research_plan", "device_description", "sequence_based_macromolecule_sample", "generic"]


def record_props(what: str = "record", types: list[str] | None = None) -> dict[str, Any]:
    """The ``type`` / ``id`` / ``generic_name`` properties that select the record."""
    return {
        "type": {"enum": types or RECORD_TYPES,
                 "description": f"Type of the {what}: a built-in element type or 'generic' (a LabIMotion element; "
                                "then give generic_name)."},
        "id": int_id(f"Database id of the {what}."),
        "generic_name": generic_name_prop(),
    }


def _record(args: dict[str, Any]) -> str:
    extra = f", generic_name={lit(args['generic_name'])}" if args.get("generic_name") else ""
    return f"elements.get(instance, {lit(args['type'])}, {lit(args['id'])}{extra})"


def _start(name: str, effect: str, args: dict[str, Any], effect_text: str | None = None) -> Snippet:
    s = Snippet(name, effect, effect_text).add_import("chemotion_api.mcp.data", "analyses", "elements")
    return s.assign("record", _record(args))


def _where(args: dict[str, Any]) -> str:
    return f"{args['type']} {args['id']}"


ANALYSIS_PROPS: dict[str, Any] = {
    "name": {"type": "string", "minLength": 1, "maxLength": 255, "description": "Name of the analysis."},
    "description": {"type": "string", "maxLength": 10000, "description": "Description of the analysis."},
    "kind": {"type": "string", "maxLength": 500,
             "description": "Kind of the analysis as the analyses tab stores it; the ELN's list of kinds is a "
                            "setting of the server (e.g. 'CHMO:0000593 | 1H nuclear magnetic resonance "
                            "spectroscopy (1H NMR)'). Not checked here."},
    "status": {"type": "string", "maxLength": 100,
               "description": "Status of the analysis (the analyses tab offers 'Confirmed', 'Unconfirmed', "
                              "'Correct', ...). Not checked here."},
    "content": {"type": ["string", "object"],
                "description": "The analysis text (the tab's rich-text field): plain text, or a Quill delta "
                               "{'ops': [...]} object."},
    "report": {"type": "boolean", "description": "Whether the analysis goes into reports."},
}

_SELECT = ("`type`/`id` select the record (`generic_name` for generic elements); ")


def render_get_analyses(args: dict[str, Any]) -> Snippet:
    """Template of ``get_analyses``."""
    s = _start("get_analyses", "read", args)
    extra = f", analysis_id={lit(args['analysis_id'])}" if args.get("analysis_id") is not None else ""
    return s.assign("result", f"analyses.read_all(record{extra})")


def render_create_analysis(args: dict[str, Any]) -> Snippet:
    """Template of ``create_analysis``."""
    s = _start("create_analysis", "write", args)
    fields = {k: args[k] for k in ("description", "kind", "status", "content", "report") if k in args}
    s.assign("known", "analyses.ids(record)")
    s.assign("analysis", f"record.analyses.add_analyses({lit(args['name'])})")
    if fields:
        s.add(f"analyses.set_fields(analysis, {lit(fields)})")
    s.add("record.save_analyses()")
    return s.assign("result", "analyses.created(record, known)")


def render_update_analysis(args: dict[str, Any]) -> Snippet:
    """Template of ``update_analysis``."""
    s = _start("update_analysis", "write", args)
    fields = {k: args[k] for k in analyses_fields() if k in args}
    s.assign("analysis", f"analyses.find(record, {lit(args['analysis_id'])})")
    if fields:
        s.add(f"analyses.set_fields(analysis, {lit(fields)})")
    if args.get("datasets"):
        s.add(f"analyses.set_datasets(analysis, {lit(args['datasets'])})")
    s.add("record.save_analyses()")
    return s.assign("result", f"analyses.written(record, {lit(args['analysis_id'])})")


def analyses_fields() -> tuple[str, ...]:
    """The analysis fields ``update_analysis`` can change."""
    return ("name", "description", "kind", "status", "content", "report")


def render_delete_analysis(args: dict[str, Any]) -> Snippet:
    """Template of ``delete_analysis``."""
    analysis_id, dataset_id, file_id = args["analysis_id"], args.get("dataset_id"), args.get("attachment_id")
    where = _where(args)
    if file_id is not None:
        text = (f"deletes file {file_id} of dataset {dataset_id} of analysis {analysis_id} of {where}, "
                "and its stored file; it cannot be restored.")
    elif dataset_id is not None:
        text = f"deletes dataset {dataset_id} of analysis {analysis_id} of {where}, with its files; it cannot be restored."
    else:
        text = f"deletes analysis {analysis_id} of {where}, with its datasets and files; it cannot be restored."
    s = _start("delete_analysis", "destructive", args, text)
    s.assign("analysis", f"analyses.find(record, {lit(analysis_id)})")
    if file_id is not None:
        s.assign("dataset", f"analyses.find_dataset(analysis, {lit(dataset_id)})")
        s.assign("file", f"analyses.find_attachment(dataset, {lit(file_id)})")
        s.add("file.delete()")
        return s.assign("result", f"{{'deleted': 'file', 'id': {lit(file_id)}}}")
    if dataset_id is not None:
        s.assign("dataset", f"analyses.find_dataset(analysis, {lit(dataset_id)})")
        s.add("record.delete_dataset(analysis, dataset)")
        return s.assign("result", f"{{'deleted': 'dataset', 'id': {lit(dataset_id)}}}")
    s.add("record.delete_analysis(analysis)")
    return s.assign("result", f"{{'deleted': 'analysis', 'id': {lit(analysis_id)}}}")


def render_attach_files(args: dict[str, Any]) -> Snippet:
    """Template of ``attach_files``."""
    s = _start("attach_files", "write", args)
    s.assign("analysis", f"analyses.find(record, {lit(args['analysis_id'])})")
    s.assign("known", "analyses.dataset_ids(analysis)")
    s.add(f"for path in analyses.check_paths({lit(args['paths'])}):", "    analysis.add_dataset(path)")
    s.add("record.save_analyses()")
    return s.assign("result", f"analyses.attached(record, {lit(args['analysis_id'])}, known)")


def render_record_files(args: dict[str, Any]) -> Snippet:
    """Template of ``record_files``."""
    where = _where(args)
    if args["action"] == "remove":
        text = f"deletes file(s) {', '.join(map(str, args['attachment_ids']))} of {where} and the stored files; it cannot be restored."
        s = _start("record_files", "destructive", args, text)
        s.assign("before", "analyses.file_ids(record)")
        s.assign("files", f"analyses.attachments_by_id(record, {lit(args['attachment_ids'])})")
        s.add("for file in files:", "    file.delete()")
        s.assign("record", _record(args))
        return s.assign("result", "analyses.recorded(record, 'remove', before)")
    s = _start("record_files", "write", args)
    s.assign("before", "analyses.file_ids(record)")
    s.add(f"for path in analyses.check_paths({lit(args['paths'])}):", "    record.attachments.add_file(path)")
    s.add("record.save()")
    s.assign("record", _record(args))
    return s.assign("result", "analyses.recorded(record, 'add', before)")


def _schema(properties: dict[str, Any], required: list[str], extra: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False,
            "allOf": [needs_generic_name(), *(extra or [])]}


ANALYSIS_ID = int_id("Database id of the analysis (see get_analyses).")

TOOLS = [
    Tool(
        name="get_analyses",
        description=(
            "Get the analyses of an element that has an analyses tab (any record type but vessels). `result` is "
            "`{type, id, short_label, analyses: [{id, name, description, kind, status, report, content, "
            "has_preview, datasets: [{id, name, description, metadata, files: [{id, filename, content_type, "
            "filesize, aasm_state, thumb, previewable}]}]}]}`; `content` is the analysis text as plain text, "
            "`metadata` the dataset's `{layer: {field: value}}` (empty when it has no template). Files are not "
            "downloaded. Changes nothing."),
        input_schema=_schema(
            {**record_props(), "analysis_id": int_id("Only this analysis (default: all of the record's).")},
            ["type", "id"]),
        effect="read", work_package="M4.1",
        calls=("elements.get", "analyses.read_all"), render=render_get_analyses,
    ),
    Tool(
        name="create_analysis",
        description=(
            "Add an analysis to an element with an analyses tab (any record type but vessels). It is added to the "
            "record's analyses and saved with the analyses tab's own call, which sends only the analyses, not "
            "other unsaved changes. `result` is `{type, id, analyses: [{id, name}]}` of the new analysis. Add "
            "files with attach_files. Writes one analysis."),
        input_schema=_schema({**record_props(), **ANALYSIS_PROPS}, ["type", "id", "name"]),
        effect="write", work_package="M4.1",
        calls=("elements.get", "analyses.ids", "AnalysesList.add_analyses", "analyses.set_fields",
               "AbstractElement.save_analyses", "analyses.created"),
        render=render_create_analysis,
    ),
    Tool(
        name="update_analysis",
        description=(
            "Change an analysis of an element with an analyses tab, as its analyses tab does: name, description, "
            "kind, status, content, the report flag, and name, description and metadata fields of its datasets "
            "(`datasets: [{dataset_id, name, description, metadata: {layer: {field: value}}}]`; a dataset has "
            "metadata fields only when it has a template). Only what is given changes. `result` is `{type, id, "
            "analysis: {id, name, kind, status}, datasets: [ids]}`. Writes the analysis; an unknown dataset, "
            "layer or field is refused before anything is sent."),
        input_schema=_schema(
            {**record_props(), "analysis_id": ANALYSIS_ID,
             **{k: v for k, v in ANALYSIS_PROPS.items()},
             "datasets": {
                 "type": "array", "minItems": 1, "maxItems": 50,
                 "description": "Changes to datasets of the analysis.",
                 "items": {
                     "type": "object", "additionalProperties": False, "required": ["dataset_id"],
                     "minProperties": 2,
                     "properties": {
                         "dataset_id": int_id("Id of the dataset (see get_analyses)."),
                         "name": {"type": "string", "minLength": 1, "maxLength": 255, "description": "New name."},
                         "description": {"type": "string", "maxLength": 10000, "description": "New description."},
                         "metadata": {"type": "object", "minProperties": 1,
                                      "description": "Layer name -> {field name -> value}, as in get_analyses."},
                     }}}},
            ["type", "id", "analysis_id"],
            [{"anyOf": [{"required": [k]} for k in (*analyses_fields(), "datasets")]}]),
        effect="write", work_package="M4.1",
        calls=("elements.get", "analyses.find", "analyses.set_fields", "analyses.set_datasets",
               "AbstractElement.save_analyses", "analyses.written"),
        render=render_update_analysis,
    ),
    Tool(
        name="delete_analysis",
        description=(
            "Delete an analysis, a dataset or one file of a dataset of an element with an analyses tab. Give "
            "`analysis_id` to delete the analysis with its datasets and files, add `dataset_id` to delete only "
            "that dataset, and `attachment_id` as well to delete only that file (it needs `dataset_id`). Files "
            "cannot be restored. `result` is `{deleted: 'analysis'|'dataset'|'file', id}`. Deletes at once."),
        input_schema=_schema(
            {**record_props(), "analysis_id": ANALYSIS_ID,
             "dataset_id": int_id("Delete only this dataset of the analysis."),
             "attachment_id": int_id("Delete only this file of the dataset (needs dataset_id)."),
             "confirm": {"const": True, "description": "Must be true: the deletion cannot be undone."}},
            ["type", "id", "analysis_id", "confirm"],
            [{"if": {"required": ["attachment_id"]}, "then": {"required": ["dataset_id"]}}]),
        effect="destructive", work_package="M4.1",
        calls=("elements.get", "analyses.find", "analyses.find_dataset", "analyses.find_attachment",
               "Attachment.delete", "AbstractElement.delete_dataset", "AbstractElement.delete_analysis"),
        render=render_delete_analysis,
    ),
    Tool(
        name="attach_files",
        description=(
            "Add files to an existing analysis of any element with an analyses tab. `paths` are paths in the "
            "caller's Python environment (the server never opens them); each file becomes its own dataset of the "
            "analysis, named after the file, and is uploaded when the analyses are saved (the ELN's converter "
            "profile, if one fits, may fill in metadata). All paths are checked before anything is sent. `result` "
            "is `{type, id, analysis_id, datasets: [{id, name, files: [...]}]}` of the new datasets. Uploads files; "
            "a failure part-way may leave some datasets saved."),
        input_schema=_schema(
            {**record_props(), "analysis_id": ANALYSIS_ID,
             "paths": {"type": "array", "minItems": 1, "maxItems": 20, "items": PATH,
                       "description": "Paths of the files to upload, in the Python environment that runs the snippet."}},
            ["type", "id", "analysis_id", "paths"]),
        effect="write", work_package="M4.1",
        calls=("elements.get", "analyses.find", "analyses.dataset_ids", "analyses.check_paths", "Analyses.add_dataset",
               "AbstractElement.save_analyses", "analyses.attached"),
        render=render_attach_files,
    ),
    Tool(
        name="record_files",
        description=(
            "Add files to, or remove files from, the Attachments tab of a record itself (not of one of its "
            "analyses; see attach_files for those). Only wellplates, research plans, device descriptions, "
            "macromolecule samples and generic elements have such a tab; the ELN lists no files for the other types. `add` takes `paths` (paths in the caller's Python environment; "
            "all are checked first), uploads them and saves the record; `remove` takes `attachment_ids` of files "
            "on the tab and needs `confirm: true` (the files are deleted, not restorable). `result` is `{type, id, "
            "action, files}`: the new files with their ids, or the removed ids. Saving the record also saves "
            "unsaved changes of its properties."),
        input_schema=_schema(
            {**record_props(types=FILE_TYPES),
             "action": {"enum": ["add", "remove"], "description": "Add files, or remove them."},
             "paths": {"type": "array", "minItems": 1, "maxItems": 20, "items": PATH,
                       "description": "add: paths of the files, in the Python environment that runs the snippet."},
             "attachment_ids": {"type": "array", "minItems": 1, "maxItems": 50, "uniqueItems": True,
                                "items": {"type": "integer", "minimum": 1},
                                "description": "remove: ids of files of the record's Attachments tab."},
             "confirm": {"const": True, "description": "remove: must be true, the deletion cannot be undone."}},
            ["type", "id", "action"],
            [{"if": {"properties": {"action": {"const": "add"}}}, "then": {"required": ["paths"],
                                                                           "properties": {"attachment_ids": False}}},
             {"if": {"properties": {"action": {"const": "remove"}}},
              "then": {"required": ["attachment_ids", "confirm"], "properties": {"paths": False}}}]),
        effect="destructive", work_package="M4.1",
        calls=("elements.get", "analyses.file_ids", "analyses.check_paths", "Attachments.add_file",
               "AbstractElement.save", "analyses.attachments_by_id", "Attachment.delete",
               "analyses.recorded"),
        render=render_record_files,
    ),
]
