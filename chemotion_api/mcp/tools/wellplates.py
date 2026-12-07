"""Wellplate and screen tools (M3.4): ``get_wellplate``, ``create_wellplate``, ``assign_wells``,
``remove_well_samples``, ``edit_readout_titles``, ``import_wellplate_spreadsheet``, ``edit_screen_contents``."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit

_ID = {"type": "integer", "minimum": 1, "description": "Id of the wellplate."}
_POSITION = {"type": "string", "pattern": "^[A-Za-z]{1,2}[0-9]{1,3}$",
             "description": "Well position: row letters, then the column from 1, e.g. 'A1' or 'H12'."}
_IDS = {"type": "array", "maxItems": 100, "uniqueItems": True, "items": {"type": "integer", "minimum": 1}}


def render_get_wellplate(args: dict[str, Any]) -> Snippet:
    """Template of ``get_wellplate``."""
    snippet = Snippet("get_wellplate", "read").add_import("chemotion_api.mcp.data", "wellplates")
    snippet.assign("plate", f"instance.get_wellplate({lit(args['id'])})")
    return snippet.assign("result", "wellplates.wellplate_data(plate)")


def render_create_wellplate(args: dict[str, Any]) -> Snippet:
    """Template of ``create_wellplate``."""
    snippet = Snippet("create_wellplate", "write").add_import("chemotion_api.mcp.data", "wellplates")
    snippet.assign("collection", f"instance.get_collection_by_id({lit(args['collection_id'])})")
    snippet.assign("plate", "collection.new_wellplate()")
    snippet.add(f"plate.properties['name'] = {lit(args['name'])}")
    if "description" in args:
        snippet.add(f"plate.properties['description'] = {lit(args['description'])}")
    snippet.add("plate.save()")
    if "width" in args or "height" in args:
        snippet.add(f"plate.resize({lit(args.get('width', 12))}, {lit(args.get('height', 8))})")
    return snippet.assign("result", "wellplates.written(plate, width=plate.width, height=plate.height)")


def render_assign_wells(args: dict[str, Any]) -> Snippet:
    """Template of ``assign_wells``."""
    snippet = Snippet("assign_wells", "write").add_import("chemotion_api.mcp.data", "wellplates")
    snippet.assign("plate", f"instance.get_wellplate({lit(args['id'])})")
    snippet.assign("changed", f"wellplates.assign(instance, plate, {lit(args['assignments'])})")
    snippet.add("plate.save()")
    return snippet.assign("result", "wellplates.written(plate, changed=changed)")


def render_remove_well_samples(args: dict[str, Any]) -> Snippet:
    """Template of ``remove_well_samples``."""
    text = (f"takes the samples out of wells {', '.join(args['positions'])} of wellplate {args['id']}; the ELN "
            "deletes the samples that are in no well afterwards (a well's sample is a split made for the plate).")
    snippet = Snippet("remove_well_samples", "destructive", text).add_import("chemotion_api.mcp.data", "wellplates")
    snippet.assign("plate", f"instance.get_wellplate({lit(args['id'])})")
    snippet.assign("removed", f"wellplates.remove_samples(plate, {lit(args['positions'])})")
    snippet.add("plate.save()")
    return snippet.assign("result", "wellplates.written(plate, removed=removed)")


def render_edit_readout_titles(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_readout_titles``."""
    snippet = Snippet("edit_readout_titles", "write").add_import("chemotion_api.mcp.data", "wellplates")
    snippet.assign("plate", f"instance.get_wellplate({lit(args['id'])})")
    snippet.add(f"plate.readout_titles = {lit(args['titles'])}")
    snippet.add("plate.save()")
    return snippet.assign("result", "wellplates.written(plate, readout_titles=plate.readout_titles)")


def render_import_wellplate_spreadsheet(args: dict[str, Any]) -> Snippet:
    """Template of ``import_wellplate_spreadsheet``."""
    text = (f"reads {args['path']} into wellplate {args['id']}: the readouts of every well and the readout titles "
            "are replaced by the sheet's, molarities of the samples in the wells are set when given, unsaved edits "
            "are dropped, and the file stays attached to the wellplate.")
    snippet = Snippet("import_wellplate_spreadsheet", "destructive", text).add_import(
        "chemotion_api.mcp.data", "wellplates")
    snippet.assign("plate", f"instance.get_wellplate({lit(args['id'])})")
    snippet.assign("plate", f"plate.import_spreadsheet({lit(args['path'])})")
    return snippet.assign("result", "wellplates.wellplate_data(plate)")


def render_edit_screen_contents(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_screen_contents``."""
    snippet = Snippet("edit_screen_contents", "write").add_import("chemotion_api.mcp.data", "wellplates")
    snippet.assign("screen", f"instance.get_screen({lit(args['id'])})")
    keys = ("add_wellplate_ids", "remove_wellplate_ids", "add_research_plan_ids", "remove_research_plan_ids",
            "component_graph")
    given = ", ".join(f"{k}={lit(args[k])}" for k in keys if k in args)
    snippet.assign("links", f"wellplates.edit_screen(screen{', ' + given if given else ''})")
    snippet.add("screen.save()")
    return snippet.assign("result", "wellplates.written(screen, **links)")


TOOLS = [
    Tool(
        name="get_wellplate",
        description=(
            "Read one wellplate: name, size, readout titles, attached files and every well that holds something. "
            "`result` is {id, name, short_label, description, width, height, size, readout_titles, attachments "
            "[{id, filename}], wells}; each well is {position ('A1'), x, row, sample {id, short_label, name} or null, "
            "label, additive, color_code, readouts [{value, unit}]}. Changes nothing."),
        input_schema={"type": "object", "properties": {"id": _ID}, "required": ["id"], "additionalProperties": False},
        effect="read", work_package="M3.4",
        calls=("Instance.get_wellplate", "wellplates.wellplate_data"), render=render_get_wellplate),
    Tool(
        name="create_wellplate",
        description=(
            "Create an empty wellplate in a collection of the user's ELN, with all its wells (12 x 8 unless width "
            "and height are given). `result` is {id, short_label, name, width, height}. Effect: creates the "
            "wellplate, then resizes it when another size is asked for (two requests)."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": {"type": "integer", "minimum": 1, "description": "Collection for the wellplate."},
                "name": {"type": "string", "minLength": 1, "maxLength": 500, "description": "Name of the wellplate."},
                "description": {"type": "string", "maxLength": 20000, "description": "Description (plain text)."},
                "width": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Columns; default 12."},
                "height": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Rows; default 8."}},
            "required": ["collection_id", "name"], "additionalProperties": False},
        effect="write", work_package="M3.4",
        calls=("Instance.get_collection_by_id", "Collection.new_wellplate", "Wellplate.save", "Wellplate.resize",
               "wellplates.written"),
        render=render_create_wellplate),
    Tool(
        name="assign_wells",
        description=(
            "Put samples into empty wells of a wellplate, swap the samples of two wells, and set the well details "
            "(label, additive, colour, readouts). A sample_id puts a split of that sample into an empty well (the "
            "source sample is saved); `swap_with` exchanges the samples of two occupied wells, because the ELN "
            "cannot empty a well by an update. `result` is {id, short_label, name, changed: [positions]}. Effect: "
            "saves the wellplate once; a split sample is created for each new sample."),
        input_schema={
            "type": "object",
            "properties": {
                "id": _ID,
                "assignments": {
                    "type": "array", "minItems": 1, "maxItems": 200,
                    "items": {
                        "type": "object",
                        "properties": {
                            "position": _POSITION,
                            "sample_id": {"type": "integer", "minimum": 1, "description": "Sample to put into the empty well."},
                            "swap_with": {**_POSITION, "description": "Other occupied well whose sample is exchanged with this well's."},
                            "label": {"type": "string", "maxLength": 200, "description": "Label of the well."},
                            "additive": {"type": ["string", "null"], "maxLength": 200, "description": "Additive of the well."},
                            "color_code": {"type": ["string", "null"], "pattern": "^#[0-9A-Fa-f]{6}$",
                                           "description": "Colour as #rrggbb, or null to clear."},
                            "readouts": {"type": "array", "maxItems": 20,
                                         "items": {"type": "object",
                                                   "properties": {"value": {"type": ["string", "number"], "description": "Readout value."},
                                                                  "unit": {"type": "string", "description": "Unit."}},
                                                   "additionalProperties": False},
                                         "description": "One entry per readout title of the wellplate, in order."}},
                        "required": ["position"], "additionalProperties": False},
                    "description": "What to do per well."}},
            "required": ["id", "assignments"], "additionalProperties": False},
        effect="write", work_package="M3.4",
        calls=("Instance.get_wellplate", "wellplates.assign", "Wellplate.save", "wellplates.written"),
        render=render_assign_wells),
    Tool(
        name="remove_well_samples",
        description=(
            "Take the samples off the given wells of a wellplate. `result` is {id, short_label, name, removed: "
            "[{position, sample_id}]}. Effect: saves the wellplate without those samples; the ELN deletes samples "
            "that are in no well afterwards. Needs `confirm: true`."),
        input_schema={
            "type": "object",
            "properties": {
                "id": _ID,
                "positions": {"type": "array", "minItems": 1, "maxItems": 96, "uniqueItems": True, "items": _POSITION,
                              "description": "Wells to empty."},
                "confirm": {"const": True, "description": "Must be true: the samples of the wells are deleted."}},
            "required": ["id", "positions", "confirm"], "additionalProperties": False},
        effect="destructive", work_package="M3.4",
        calls=("Instance.get_wellplate", "wellplates.remove_samples", "Wellplate.save", "wellplates.written"),
        render=render_remove_well_samples),
    Tool(
        name="edit_readout_titles",
        description=(
            "Change the readout titles of a wellplate and keep the wells' readouts in step: every well gets one "
            "readout per title (new ones empty, extra ones dropped). `result` is {id, short_label, name, "
            "readout_titles}. Effect: saves the wellplate."),
        input_schema={
            "type": "object",
            "properties": {"id": _ID,
                           "titles": {"type": "array", "minItems": 1, "maxItems": 20,
                                      "items": {"type": "string", "minLength": 1, "maxLength": 200},
                                      "description": "The readout titles in order; replace the current ones."}},
            "required": ["id", "titles"], "additionalProperties": False},
        effect="write", work_package="M3.4",
        calls=("Instance.get_wellplate", "Wellplate.save", "wellplates.written"), render=render_edit_readout_titles),
    Tool(
        name="import_wellplate_spreadsheet",
        description=(
            "Import a readout spreadsheet into a wellplate: its readouts, readout titles and sample molarities. The file is a path in the caller's environment; get "
            "the layout with Wellplate.download_template. `result` is the refreshed wellplate as in get_wellplate. "
            "Effect: attaches the file to the wellplate and replaces the readouts of every well and the readout "
            "titles by the sheet's (a sample's molarity is set when the sheet gives one); unsaved edits are "
            "dropped. Needs `confirm: true`."),
        input_schema={
            "type": "object",
            "properties": {"id": _ID,
                           "path": {"type": "string", "minLength": 1, "description": "Path of the .xlsx file in the caller's environment."},
                           "confirm": {"const": True, "description": "Must be true: the readouts of the wells are overwritten."}},
            "required": ["id", "path", "confirm"], "additionalProperties": False},
        effect="destructive", work_package="M3.4",
        calls=("Instance.get_wellplate", "Wellplate.import_spreadsheet", "wellplates.wellplate_data"),
        render=render_import_wellplate_spreadsheet),
    Tool(
        name="edit_screen_contents",
        description=(
            "Change what a screen holds: its wellplates, research plans and component graph. Ids to add are linked "
            "once, ids to remove are unlinked (the wellplates and plans stay), the graph replaces the current one. "
            "`result` is {id, short_label, name, wellplate_ids, research_plan_ids}. Effect: saves the screen."),
        input_schema={
            "type": "object",
            "properties": {
                "id": {"type": "integer", "minimum": 1, "description": "Id of the screen."},
                "add_wellplate_ids": {**_IDS, "description": "Wellplates to link."},
                "remove_wellplate_ids": {**_IDS, "description": "Wellplates to unlink."},
                "add_research_plan_ids": {**_IDS, "description": "Research plans to link."},
                "remove_research_plan_ids": {**_IDS, "description": "Research plans to unlink."},
                "component_graph": {
                    "type": "object",
                    "properties": {"nodes": {"type": "array", "maxItems": 500, "items": {"type": "object"}},
                                   "edges": {"type": "array", "maxItems": 2000, "items": {"type": "object"}}},
                    "required": ["nodes", "edges"], "additionalProperties": False,
                    "description": "The component graph {nodes, edges} as the ELN's screen editor stores it."}},
            "required": ["id"],
            "anyOf": [{"required": [k]} for k in ("add_wellplate_ids", "remove_wellplate_ids", "add_research_plan_ids",
                                                  "remove_research_plan_ids", "component_graph")],
            "additionalProperties": False},
        effect="write", work_package="M3.4",
        calls=("Instance.get_screen", "wellplates.edit_screen", "Screen.save", "wellplates.written"),
        render=render_edit_screen_contents),
]
