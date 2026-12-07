"""Variation tools (M3.5): ``design_experiments``, ``create_variation_screen``, ``edit_variation_rows``,
``analyze_screen``, ``reaction_series_table``. They work on the variations format of ELN 4.0.x; a reaction stored in
the diff-list format of newer ELN versions gives an error that says so."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit

_RID = {"type": "integer", "minimum": 1, "description": "Id of the reaction."}
_SID = {"type": "string", "pattern": "^[0-9]+$", "description": "Sample id of a material, as text."}
_QUANTITY = {"type": "object",
             "properties": {"value": {"type": "number", "minimum": 0, "description": "The amount."},
                            "unit": {"enum": ["g", "mol", "l", "yield"],
                                     "description": "Unit; yield (percent) only for a product, l only for a "
                                                    "material with a molarity or density."}},
             "required": ["value", "unit"], "additionalProperties": False}
_VALUES = {
    "temperature": {"type": "number", "minimum": -273.15, "description": "Temperature in degrees C."},
    "duration": {"type": "number", "minimum": 0, "description": "Duration in seconds."},
    "notes": {"type": "string", "maxLength": 5000, "description": "Notes of the row."},
    "equivalent": {"type": "object", "maxProperties": 20, "propertyNames": {"pattern": "^[0-9]+$"},
                   "additionalProperties": {"type": "number", "minimum": 0},
                   "description": "{sample id: equivalents} of starting materials and reactants that are not the "
                                  "reference; the amount follows the row's reference."},
    "quantity": {"type": "object", "maxProperties": 20, "propertyNames": {"pattern": "^[0-9]+$"},
                 "additionalProperties": _QUANTITY, "description": "{sample id: {value, unit}} amounts to set."},
}
_FACTOR = {
    "type": "object",
    "properties": {
        "factor": {"enum": ["temperature", "duration", "equivalent", "quantity", "notes"],
                   "description": "What the factor varies."},
        "values": {"type": "array", "minItems": 1, "maxItems": 20,
                   "items": {"type": ["number", "string"]}, "description": "The levels, in order."},
        "sample_id": {"type": "integer", "minimum": 1,
                      "description": "Material for equivalent and quantity factors."},
        "unit": {"enum": ["g", "mol", "l", "yield"], "description": "Unit of a quantity factor."}},
    "required": ["factor", "values"],
    "allOf": [{"if": {"properties": {"factor": {"enum": ["equivalent", "quantity"]}}},
               "then": {"required": ["sample_id"]}},
              {"if": {"properties": {"factor": {"const": "quantity"}}}, "then": {"required": ["unit"]}}],
    "additionalProperties": False}
_RUN = {"type": "object",
        "properties": {"run": {"type": "integer", "minimum": 1, "description": "Number of the run (ignored)."},
                       "label": {"type": "string", "description": "Label of the run (ignored)."}, **_VALUES},
        "additionalProperties": False}


def render_design_experiments(args: dict[str, Any]) -> Snippet:
    """Template of ``design_experiments``."""
    design = args.get("design", "full_factorial")
    snippet = Snippet("design_experiments", "read").add_import("chemotion_api.mcp.data", "variations")
    snippet.assign("reaction", f"instance.get_reaction({lit(args['reaction_id'])})")
    snippet.assign("runs", f"variations.design_runs(reaction, {lit(args['factors'])}, {lit(design)}, "
                           f"{lit(args.get('max_runs', 200))})")
    return snippet.assign("result", f"variations.design_result(reaction, runs, {lit(design)})")


def render_create_variation_screen(args: dict[str, Any]) -> Snippet:
    """Template of ``create_variation_screen``."""
    snippet = Snippet("create_variation_screen", "write").add_import("chemotion_api.mcp.data", "variations")
    snippet.assign("reaction", f"instance.get_reaction({lit(args['reaction_id'])})")
    snippet.assign("ids", f"variations.add_runs(reaction, {lit(args['runs'])})")
    snippet.add("reaction.save()")
    return snippet.assign("result", "variations.screen_result(reaction, ids)")


def render_edit_variation_rows(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_variation_rows``."""
    deleted = [e["row_id"] for e in args["edits"] if e["action"] == "delete"]
    if deleted:
        text = (f"deletes rows {', '.join(map(str, deleted))} of the variations of reaction {args['reaction_id']}; "
                "analyses linked to them stay with the reaction.")
        snippet = Snippet("edit_variation_rows", "destructive", text)
    else:
        snippet = Snippet("edit_variation_rows", "write")
    snippet.add_import("chemotion_api.mcp.data", "variations")
    snippet.assign("reaction", f"instance.get_reaction({lit(args['reaction_id'])})")
    snippet.assign("done", f"variations.edit_rows(reaction, {lit(args['edits'])})")
    snippet.add("reaction.save()")
    return snippet.assign("result", "variations.edit_result(reaction, done)")


def render_analyze_screen(args: dict[str, Any]) -> Snippet:
    """Template of ``analyze_screen``."""
    snippet = Snippet("analyze_screen", "read").add_import("chemotion_api.mcp.data", "variations")
    snippet.assign("reaction", f"instance.get_reaction({lit(args['reaction_id'])})")
    return snippet.assign("result", f"variations.analyze(reaction, {lit(args.get('product_id'))})")


def render_reaction_series_table(args: dict[str, Any]) -> Snippet:
    """Template of ``reaction_series_table``."""
    snippet = Snippet("reaction_series_table", "read").add_import("chemotion_api.mcp.data", "variations")
    snippet.assign("reactions", f"[instance.get_reaction(i) for i in {lit(args['reaction_ids'])}]")
    return snippet.assign("result", "variations.series_table(reactions)")


_EDIT = {
    "type": "object",
    "properties": {"row_id": {"type": "integer", "minimum": 1, "description": "Id of the variation row."},
                   "action": {"enum": ["set", "delete"], "description": "Change the row or delete it."},
                   **_VALUES},
    "required": ["row_id", "action"], "additionalProperties": False}

TOOLS = [
    Tool(
        name="design_experiments",
        description=(
            "Design a screen of runs for a reaction (Design of Experiments). Factors: temperature (degrees C), "
            "duration (s), notes, equivalent of a non-reference starting material or reactant, quantity of a material "
            "(g, mol, l, or yield for a product). Designs: full_factorial (every combination) or "
            "one_factor_at_a_time (a baseline of the first values, then one factor changed per run). `result` is "
            "{reaction_id, design, count, runs}; each run is in the format of create_variation_screen. Changes "
            "nothing. Variations are supported in the ELN 4.0.x format."),
        input_schema={
            "type": "object",
            "properties": {
                "reaction_id": _RID,
                "factors": {"type": "array", "minItems": 1, "maxItems": 6, "items": _FACTOR,
                            "description": "The factors and their levels."},
                "design": {"enum": ["full_factorial", "one_factor_at_a_time"],
                           "description": "Default full_factorial."},
                "max_runs": {"type": "integer", "minimum": 1, "maximum": 200,
                             "description": "Refuse designs with more runs than this; default 200."}},
            "required": ["reaction_id", "factors"], "additionalProperties": False},
        effect="read", work_package="M3.5",
        calls=("Instance.get_reaction", "variations.design_runs", "variations.design_result"),
        render=render_design_experiments),
    Tool(
        name="create_variation_screen",
        description=(
            "Add a screen's runs as rows of a reaction's variations table, one row per run, after the existing rows. "
            "Each row starts with the amounts of the reaction's materials; a run sets temperature, duration, notes, "
            "equivalents and quantities (reference quantities first, so the equivalents follow). `result` is "
            "{reaction_id, row_ids, rows_total}. Effect: saves the reaction with the new rows (one request). "
            "Variations are supported in the ELN 4.0.x format; mixtures cannot be quantified."),
        input_schema={
            "type": "object",
            "properties": {"reaction_id": _RID,
                           "runs": {"type": "array", "minItems": 1, "maxItems": 200, "items": _RUN,
                                    "description": "The runs, e.g. from design_experiments."}},
            "required": ["reaction_id", "runs"], "additionalProperties": False},
        effect="write", work_package="M3.5",
        calls=("Instance.get_reaction", "variations.add_runs", "Reaction.save", "variations.screen_result"),
        render=render_create_variation_screen),
    Tool(
        name="edit_variation_rows",
        description=(
            "Change or delete single rows of a reaction's variations table. A `set` edit carries the same values as "
            "a run of create_variation_screen; a `delete` removes the row (needs `confirm: true`). A row id that does "
            "not exist changes nothing. `result` is {reaction_id, updated, deleted, rows_total}. Effect: saves the "
            "reaction with the changed rows."),
        input_schema={
            "type": "object",
            "properties": {
                "reaction_id": _RID,
                "edits": {"type": "array", "minItems": 1, "maxItems": 200, "items": _EDIT,
                          "description": "Edits applied in order."},
                "confirm": {"const": True, "description": "Must be true when an edit deletes a row."}},
            "required": ["reaction_id", "edits"],
            "if": {"properties": {"edits": {"contains": {"properties": {"action": {"const": "delete"}},
                                                          "required": ["action"]}}}},
            "then": {"required": ["confirm"]},
            "additionalProperties": False},
        effect="destructive", work_package="M3.5",
        calls=("Instance.get_reaction", "variations.edit_rows", "Reaction.save", "variations.edit_result"),
        render=render_edit_variation_rows),
    Tool(
        name="analyze_screen",
        description=(
            "Analyze a reaction's variations (e.g. yields across a screening). The yield of each row is recomputed "
            "from its amounts with the ELN's formulas (reference of the row, stoichiometric coefficients, capped at "
            "100 %). `result` is {reaction_id, product, rows, summary}: `rows` are the numbers per row (mass, mmol, "
            "equivalents, yields, gas TON and TOF), `summary` has count, best, worst, mean, median, min, max, range, "
            "std_sample, std_population and the replicate groups, or is null without a yield. Changes nothing. "
            "Variations are supported in the ELN 4.0.x format."),
        input_schema={
            "type": "object",
            "properties": {"reaction_id": _RID,
                           "product_id": {"type": "integer", "minimum": 1,
                                          "description": "Sample id of the product to rank by; default the first."}},
            "required": ["reaction_id"], "additionalProperties": False},
        effect="read", work_package="M3.5",
        calls=("Instance.get_reaction", "variations.analyze"), render=render_analyze_screen),
    Tool(
        name="reaction_series_table",
        description=(
            "Comparison table of a reaction series (optimisation, screening or substrate scope). One reaction gives "
            "its variation rows; several give one row per reaction (reference, product, yield). Units: g, mmol, ml, "
            "percent, equivalents. `result` is {kind, columns, varying, rows}; rows are dicts keyed by column, the "
            "columns that differ between rows come first. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {"reaction_ids": {"type": "array", "minItems": 1, "maxItems": 50, "uniqueItems": True,
                                            "items": {"type": "integer", "minimum": 1},
                                            "description": "One reaction (its variation rows) or several (one row each)."}},
            "required": ["reaction_ids"], "additionalProperties": False},
        effect="read", work_package="M3.5",
        calls=("Instance.get_reaction", "variations.series_table"), render=render_reaction_series_table),
]
