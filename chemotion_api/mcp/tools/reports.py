"""Import preview and report tools (M4.3)."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.analyses import PATH
from chemotion_api.mcp.tools.elements import int_id
from chemotion_api.reports import REACTION_SETTINGS, REPORT_TYPES, SAMPLE_SETTINGS, SI_REACTION_SETTINGS

_FORMATS = {"standard": "Word (.docx)", "spectrum": "Word (.docx)", "supporting_information": "Word (.docx)",
            "supporting_information_std_rxn": "Word (.docx)", "rxn_list_xlsx": "spreadsheet (.xlsx)",
            "rxn_list_csv": "CSV (.csv)", "rxn_list_html": "HTML (.html)"}


def render_preview_import(args: dict[str, Any]) -> Snippet:
    """Template of ``preview_import``."""
    limit = args.get("limit", 100)
    s = Snippet("preview_import", "read").add_import("chemotion_api", "imports").add_import("chemotion_api.mcp.data", "reports")
    s.assign("rows", f"imports.preview_sample_file({lit(args['path'])}, {lit(limit + 1)})")
    return s.assign("result", f"reports.import_summary({lit(args['path'])}, rows, {lit(limit)})")


def _settings(names: tuple[str, ...], what: str) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False,
            "properties": {n: {"type": "boolean"} for n in names},
            "description": f"{what}: which parts to include, {{name: true|false}}; all are on by default. "
                           f"Names: {', '.join(names)}."}


def render_create_report(args: dict[str, Any]) -> Snippet:
    """Template of ``create_report``."""
    s = Snippet("create_report", "write").add_import("chemotion_api.mcp.data", "reports")
    s.assign("elements", f"reports.reportables(instance, {lit(args.get('sample_ids', []))}, "
                         f"{lit(args.get('reaction_ids', []))})")
    options = [f"template={lit(args.get('template', 'standard'))}", "wait=False"]
    for key in ("file_name", "description", "sample_settings", "reaction_settings", "si_reaction_settings",
                "page_break", "all_chemicals_in_schemes", "image_format"):
        if key in args:
            options.append(f"{key}={lit(args[key])}")
    s.assign("archive", f"instance.create_report(*elements, {', '.join(options)})")
    return s.assign("result", "reports.created(archive)")


def render_list_reports(args: dict[str, Any]) -> Snippet:
    """Template of ``list_reports``."""
    s = Snippet("list_reports", "read").add_import("chemotion_api.mcp.data", "reports")
    options = [f"limit={lit(args.get('limit', 20))}"]
    for key in ("report_id", "download_to"):
        if args.get(key) is not None:
            options.append(f"{key}={lit(args[key])}")
    return s.assign("result", f"reports.list_reports(instance, {', '.join(options)})")


TOOLS = [
    Tool(
        name="preview_import",
        description=(
            "Read an SDF, CSV or XLSX file of samples and show, row by row, what an import would create. This is a "
            "LOCAL parse of the file, in the Python environment that runs the snippet: nothing is sent to the ELN "
            "and nothing is written (there is no import tool after it). It applies the ELN importer's row rules "
            "(a `sample id` updates, a structure column, CAS or decoupled flag creates, other rows with content "
            "become decoupled samples, empty rows are ignored; xlsx sheet 'sample', 'sample_chemicals' or the first) "
            "but it cannot know what only the server resolves: structure recognition (SMILES, molfile), CAS number "
            "lookup, whether a `sample id` names a sample you may change, value and unit coercion, duplicates. "
            "`result` is `{file, rows: [{row, action: would_create|would_update|skipped, sample_id, structure: "
            "molfile|smiles|cas|none, values, unrecognised, notes}], counts, truncated, not_simulated}`; `row` is the "
            "sheet row (SDF: record number). Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "path": {**PATH, "description": "Path of the .sdf, .mol, .csv or .xlsx file, in the Python "
                                                "environment that runs the snippet."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "default": 100,
                          "description": "Return at most this many rows (the first ones)."},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        effect="read", work_package="M4.3",
        calls=("imports.preview_sample_file", "reports.import_summary"), render=render_preview_import,
    ),
    Tool(
        name="create_report",
        description=(
            "Generate a report of samples and reactions (a Word file, or a spreadsheet for the reaction-list "
            "templates), made in the background and listed by list_reports. `template` picks the ELN's report "
            "type: " + "; ".join(f"'{k}' gives {v}" for k, v in _FORMATS.items()) + ". The server queues the "
            "report at once and starts generating it after about 30 s, so `result` is `{id, file_name, template, "
            "extension, ready: false, description, objects, note}`: a queued report, not a finished one. Poll with "
            "list_reports (`report_id`) until `ready` is true, then download it. Writes one report archive of "
            "yours."),
        input_schema={
            "type": "object",
            "properties": {
                "sample_ids": {"type": "array", "maxItems": 100, "uniqueItems": True,
                               "items": {"type": "integer", "minimum": 1}, "description": "Ids of samples."},
                "reaction_ids": {"type": "array", "maxItems": 100, "uniqueItems": True,
                                 "items": {"type": "integer", "minimum": 1}, "description": "Ids of reactions."},
                "template": {"enum": list(REPORT_TYPES), "default": "standard", "description": "Report type."},
                "file_name": {"type": "string", "minLength": 1, "maxLength": 200,
                              "description": "Name of the report (default: ELN_Report_<time>)."},
                "description": {"type": "string", "maxLength": 2000, "description": "Description of the report."},
                "sample_settings": _settings(SAMPLE_SETTINGS, "Sample parts"),
                "reaction_settings": _settings(REACTION_SETTINGS, "Reaction parts"),
                "si_reaction_settings": _settings(SI_REACTION_SETTINGS, "Supporting information columns"),
                "page_break": {"type": "boolean", "description": "Page break between items (default true)."},
                "all_chemicals_in_schemes": {"type": "boolean",
                                             "description": "Whole reaction diagrams (default true), else products only."},
                "image_format": {"enum": ["png", "eps", "emf"], "description": "Format of the images (default png)."},
            },
            "additionalProperties": False,
            "anyOf": [{"required": ["sample_ids"], "properties": {"sample_ids": {"minItems": 1}}},
                      {"required": ["reaction_ids"], "properties": {"reaction_ids": {"minItems": 1}}}],
        },
        effect="write", work_package="M4.3",
        calls=("reports.reportables", "Instance.create_report", "reports.created"), render=render_create_report,
    ),
    Tool(
        name="list_reports",
        description=(
            "List the user's generated reports, newest first, and optionally download a ready one to a local path. "
            "`result` is `{total, reports: [{id, file_name, template, extension, ready, description, objects}], "
            "downloaded_to}`; `ready` false is a queued report that is not generated yet. With `report_id` only "
            "that report is returned; with `download_to` as well (a file path, or an existing directory, in the "
            "Python environment that runs the snippet) a ready report is written there and `downloaded_to` is the "
            "path; a report that is not ready is not downloaded (`downloaded_to` null). Changes nothing in the ELN; "
            "writes the local file."),
        input_schema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20,
                          "description": "Return at most this many reports (without report_id)."},
                "report_id": int_id("Return only this report (see list_reports)."),
                "download_to": {**PATH, "description": "With report_id: file path or existing directory to save "
                                                       "the ready report to, in the Python environment that runs "
                                                       "the snippet."},
            },
            "additionalProperties": False,
            "dependentRequired": {"download_to": ["report_id"]},
        },
        effect="read", work_package="M4.3",
        calls=("reports.list_reports",), render=render_list_reports,
    ),
]
