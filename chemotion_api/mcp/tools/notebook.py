"""Notebook tools (M4.4): ``check_entries`` and ``summarize_work``, read only."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import int_id
from chemotion_api.notebook import ALL_CHECKS, CHECKS, SUMMARY_TYPES

_TIME = {"type": "string", "maxLength": 40,
         "pattern": r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?$"}


def render_check_entries(args: dict[str, Any]) -> Snippet:
    """Template of ``check_entries``."""
    s = Snippet("check_entries", "read").add_import("chemotion_api.mcp.data", "notebook")
    options = [f"{key}={lit(args[key])}" for key in ("types", "checks", "updated_from", "updated_to") if key in args]
    options.append(f"limit={lit(args.get('limit', 200))}")
    collection = lit(args["collection_id"]) if "collection_id" in args else "None"
    s.assign("findings", f"instance.check_entries({collection}, {', '.join(options)})")
    return s.assign("result", "notebook.report(findings)")


def render_summarize_work(args: dict[str, Any]) -> Snippet:
    """Template of ``summarize_work``."""
    options = []
    if "until" in args:
        options.append(f"until={lit(args['until'])}")
    if "collection_id" in args:
        options.append(f"collection={lit(args['collection_id'])}")
    if "types" in args:
        options.append(f"types={lit(args['types'])}")
    options.append(f"limit={lit(args.get('limit', 200))}")
    s = Snippet("summarize_work", "read")
    return s.assign("result", f"instance.summarize_work({lit(args['since'])}, {', '.join(options)})")


_CATALOGUE = "; ".join(f"{check}: {text}" for group in CHECKS.values() for check, text in group.items())

TOOLS = [
    Tool(
        name="check_entries",
        description=(
            "Notebook check: scans reactions and samples the user may read for gaps in the lab records and reports "
            "them without changing anything. Which records: those the ELN lists for the type in the collection "
            "(default: All; it lists samples that stand on their own, not ones used only as reactant or solvent), "
            "newest change first, whose `updated_at` lies in `updated_from`..`updated_to` (open ends allowed; times "
            "without a zone are UTC), at most `limit` per type; each is loaded once. Checked fields, by check id: "
            + _CATALOGUE + ". `checks` selects some (default: all of the chosen types'). `result` is `{checked: "
            "{type: records examined}, truncated (more records matched than `limit`), count, findings: [{type, id, "
            "short_label, check, message}]}`."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Scan this collection (own or shared with you); default: All."),
                "types": {"type": "array", "minItems": 1, "maxItems": 2, "uniqueItems": True,
                          "items": {"enum": list(CHECKS)}, "description": "Record types to scan (default both)."},
                "checks": {"type": "array", "minItems": 1, "maxItems": len(ALL_CHECKS), "uniqueItems": True,
                           "items": {"enum": list(ALL_CHECKS)}, "description": "Checks to run (default all)."},
                "updated_from": {**_TIME, "description": "Only records updated at or after this ISO date or date-time."},
                "updated_to": {**_TIME, "description": "Only records updated at or before this ISO date-time (a date alone: the end of that day)."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 200,
                          "description": "Most records to examine per type."},
            },
            "additionalProperties": False,
        },
        effect="read", work_package="M4.4",
        calls=("Instance.check_entries", "notebook.report"), render=render_check_entries,
    ),
    Tool(
        name="summarize_work",
        description=(
            "Digest of the lab work in a time window, for progress reports. The window is `since`..`until` (default "
            "now), exact to the second; times without a zone are UTC. A record is `created` if its creation time "
            "is in the window, `updated` if its last change is in the window and it was created before it, so each "
            "counts once. Records are those the ELN lists for the type in the collection (default All); samples "
            "that exist only as reactant or solvent of a reaction are not listed by the ELN. `result` is `{window: "
            "{since, until}, counts: {type: {created, updated}}, items: [{type, id, short_label, name, status, "
            "change, created_at, updated_at}], truncated}`; items are newest change first, at most `limit` "
            "(counts are complete); `status` is a reaction's status. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "since": {**_TIME, "description": "Start of the window (ISO date-time)."},
                "until": {**_TIME, "description": "End of the window (ISO date-time; a date alone: the end of that day); default now."},
                "collection_id": int_id("Only this collection (own or shared with you); default: All."),
                "types": {"type": "array", "minItems": 1, "maxItems": len(SUMMARY_TYPES), "uniqueItems": True,
                          "items": {"enum": list(SUMMARY_TYPES)}, "description": "Record types (default sample, reaction)."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 200,
                          "description": "Most items to list."},
            },
            "required": ["since"],
            "additionalProperties": False,
        },
        effect="read", work_package="M4.4",
        calls=("Instance.summarize_work",), render=render_summarize_work,
    ),
]
