"""Research plan tools (M3.3): ``get_research_plan``, ``create_research_plan``, ``edit_research_plan_body``,
``list_table_layouts``."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit

_ID = {"type": "integer", "minimum": 1, "description": "Id of the research plan."}
_IDX = {"type": "integer", "minimum": 0, "description": "Position in the body, starting at 0."}
_AT = {"type": "integer", "minimum": 0, "description": "Position to insert at; default: append."}
_CELL = {"type": ["string", "number", "boolean", "null"]}


def _entry(kind: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": {"type": {"const": kind, "description": "Entry type."}, **props},
            "required": ["type", *required], "additionalProperties": False}


_ENTRY = {
    "description": "One body entry.",
    "oneOf": [
        _entry("richtext", {"text": {"type": "string", "maxLength": 100000, "description": "The text."}}, ["text"]),
        _entry("table", {"columns": {"type": "array", "maxItems": 50, "items": {"type": "string"},
                                     "description": "Column labels."},
                         "rows": {"type": "array", "maxItems": 1000,
                                  "items": {"type": "array", "maxItems": 50, "items": _CELL},
                                  "description": "Rows, one list of values in column order each."}}, []),
        _entry("image", {"path": {"type": "string", "minLength": 1,
                                  "description": "Path of an image file (png, jpg, jpeg, tiff, bmp, gif) in the "
                                                 "caller's environment; uploaded when the plan is saved."}}, ["path"]),
        _entry("sample", {"sample_id": {"type": "integer", "minimum": 1, "description": "Id of the sample."}},
               ["sample_id"]),
        _entry("reaction", {"reaction_id": {"type": "integer", "minimum": 1, "description": "Id of the reaction."}},
               ["reaction_id"]),
    ],
}


def _step(op: str, props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": {"op": {"const": op, "description": "The step."}, **props},
            "required": ["op", *required], "additionalProperties": False}


_COLUMN = {"type": "string", "minLength": 1, "description": "Column id (a letter) or label."}
_STEP = {
    "description": "One step of the body editor.",
    "oneOf": [
        _step("add_entry", {"entry": _ENTRY, "at_idx": _AT}, ["entry"]),
        _step("set_text", {"index": _IDX, "text": {"type": "string", "maxLength": 100000,
                                                   "description": "New text (formatting is dropped)."}},
              ["index", "text"]),
        _step("remove", {"index": _IDX}, ["index"]),
        _step("move", {"from_index": _IDX, "to_index": _IDX}, ["from_index", "to_index"]),
        _step("table_add_columns", {"index": _IDX, "labels": {"type": "array", "minItems": 1, "maxItems": 50,
                                                              "items": {"type": "string"},
                                                              "description": "Labels of the new columns."}},
              ["index", "labels"]),
        _step("table_remove_column", {"index": _IDX, "column": _COLUMN}, ["index", "column"]),
        _step("table_add_row", {"index": _IDX, "values": {"type": "array", "maxItems": 50, "items": _CELL,
                                                          "description": "Values in column order."}},
              ["index", "values"]),
        _step("table_set_entry", {"index": _IDX, "row": {"type": "integer", "minimum": 0,
                                                         "description": "Row, starting at 0."},
                                  "column": _COLUMN, "value": {**_CELL, "description": "The new value."}},
              ["index", "row", "column", "value"]),
        _step("table_remove_row", {"index": _IDX, "row": {"type": "integer", "minimum": 0,
                                                          "description": "Row, starting at 0."}}, ["index", "row"]),
    ],
}


def render_get_research_plan(args: dict[str, Any]) -> Snippet:
    """Template of ``get_research_plan``."""
    snippet = Snippet("get_research_plan", "read").add_import("chemotion_api.mcp.data", "research_plans")
    snippet.assign("plan", f"instance.get_research_plan({lit(args['id'])})")
    return snippet.assign("result", "research_plans.plan_data(plan)")


def render_create_research_plan(args: dict[str, Any]) -> Snippet:
    """Template of ``create_research_plan``."""
    snippet = Snippet("create_research_plan", "write").add_import("chemotion_api.mcp.data", "research_plans")
    snippet.assign("collection", f"instance.get_collection_by_id({lit(args['collection_id'])})")
    snippet.assign("plan", "collection.new_research_plan()")
    snippet.add(f"plan.name = {lit(args['name'])}")
    for spec in args.get("body", []):
        snippet.add(f"research_plans.add_entry(instance, plan, {lit(spec)})")
    snippet.add("plan.save()")
    return snippet.assign("result", "research_plans.written(plan)")


def render_edit_research_plan_body(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_research_plan_body``."""
    snippet = Snippet("edit_research_plan_body", "write").add_import("chemotion_api.mcp.data", "research_plans")
    snippet.assign("plan", f"instance.get_research_plan({lit(args['id'])})")
    snippet.assign("done", f"research_plans.apply_step(instance, plan, {lit(args['step'])})")
    snippet.add("plan.save()")
    return snippet.assign("result", "research_plans.written(plan, step=done)")


def render_list_table_layouts(args: dict[str, Any]) -> Snippet:
    """Template of ``list_table_layouts``."""
    return Snippet("list_table_layouts", "read").assign("result", "instance.research_plan_table_schemas()")


TOOLS = [
    Tool(
        name="get_research_plan",
        description=(
            "Get one research plan by id: name, short_label and its body as an ordered list of fields. `result` is "
            "{id, name, short_label, body, metadata}; each body entry has index, id, type and by type `text` "
            "(richtext, plain text), `columns` [{id, label}] and `rows` (table), `file_name` (image), `sample` or "
            "`reaction` (summary of the linked record). `metadata` is the publication metadata or null. "
            "Changes nothing."),
        input_schema={"type": "object", "properties": {"id": _ID}, "required": ["id"], "additionalProperties": False},
        effect="read", work_package="M3.3",
        calls=("Instance.get_research_plan", "research_plans.plan_data"), render=render_get_research_plan),
    Tool(
        name="create_research_plan",
        description=(
            "Create a research plan in a collection of the user's ELN. `body` gives its entries in order: text, "
            "table (columns and rows), image (a file path in the caller's environment), or a link to a sample or "
            "reaction. `result` is {id, short_label, name, entries}. Effect: creates the plan (images are uploaded "
            "with it)."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": {"type": "integer", "minimum": 1, "description": "Collection for the new plan."},
                "name": {"type": "string", "minLength": 1, "maxLength": 500, "description": "Name of the plan."},
                "body": {"type": "array", "maxItems": 100, "items": _ENTRY, "description": "Body entries in order."}},
            "required": ["collection_id", "name"], "additionalProperties": False},
        effect="write", work_package="M3.3",
        calls=("Instance.get_collection_by_id", "Collection.new_research_plan", "research_plans.add_entry",
               "ResearchPlan.save", "research_plans.written"),
        render=render_create_research_plan),
    Tool(
        name="edit_research_plan_body",
        description=(
            "Change the body of a research plan one step at a time, as its body editor does: add an entry (text, "
            "table, image, sample or reaction link) at a position, replace a text, remove or move an entry, add "
            "table columns or rows, set a table cell, remove a table row or column. `result` is {id, short_label, "
            "name, entries, step}. Effect: saves the plan with the change; a removed entry is gone from the plan "
            "(older versions are in its history)."),
        input_schema={"type": "object", "properties": {"id": _ID, "step": _STEP}, "required": ["id", "step"],
                      "additionalProperties": False},
        effect="write", work_package="M3.3",
        calls=("Instance.get_research_plan", "research_plans.apply_step", "ResearchPlan.save",
               "research_plans.written"),
        render=render_edit_research_plan_body),
    Tool(
        name="list_table_layouts",
        description=(
            "List the user's saved table layouts of research plan tables. `result` is a list of {id, name, value} "
            "(value holds the columns). Changes nothing."),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        effect="read", work_package="M3.3",
        calls=("Instance.research_plan_table_schemas",), render=render_list_table_layouts),
]
