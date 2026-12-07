"""Reaction tools (M3.2): ``get_reaction``, ``remove_materials``, ``calculate_stoichiometry``, ``scale_reaction``."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit

_RID = {"type": "integer", "minimum": 1, "description": "Id of the reaction."}
_AMOUNT = {"type": "object",
           "properties": {"value": {"type": "number", "minimum": 0, "description": "The amount."},
                          "unit": {"enum": ["g", "mol", "l", "Equivalent"],
                                   "description": "Unit; Equivalent sets the amount from the reference material."}},
           "required": ["value", "unit"], "additionalProperties": False}


def render_get_reaction(args: dict[str, Any]) -> Snippet:
    """Template of ``get_reaction``."""
    snippet = Snippet("get_reaction", "read").add_import("chemotion_api.mcp.data", "reactions")
    snippet.assign("reaction", f"instance.get_reaction({lit(args['id'])})")
    return snippet.assign("result", "reactions.reaction_data(reaction)")


def render_remove_materials(args: dict[str, Any]) -> Snippet:
    """Template of ``remove_materials``."""
    ids = args["sample_ids"]
    text = (f"removes the materials with sample ids {', '.join(map(str, ids))} from reaction {args['reaction_id']}; "
            "the ELN unlinks samples that other reactions use and deletes the others (soft delete).")
    snippet = Snippet("remove_materials", "destructive", text).add_import("chemotion_api.mcp.data", "reactions")
    snippet.assign("reaction", f"instance.get_reaction({lit(args['reaction_id'])})")
    snippet.assign("removed", f"reactions.remove_materials(reaction, {lit(ids)})")
    snippet.add("reaction.save()")
    return snippet.assign("result", "reactions.removal_result(reaction, removed)")


def render_calculate_stoichiometry(args: dict[str, Any]) -> Snippet:
    """Template of ``calculate_stoichiometry``."""
    snippet = Snippet("calculate_stoichiometry", "read").add_import("chemotion_api.mcp.data", "reactions")
    snippet.assign("reaction", f"instance.get_reaction({lit(args['reaction_id'])})")
    return snippet.assign("result", f"reactions.stoichiometry(reaction, {lit(args.get('overrides'))})")


def render_scale_reaction(args: dict[str, Any]) -> Snippet:
    """Template of ``scale_reaction``."""
    snippet = Snippet("scale_reaction", "write").add_import("chemotion_api.mcp.data", "reactions")
    snippet.assign("source", f"instance.get_reaction({lit(args['reaction_id'])})")
    snippet.assign("collection", f"instance.get_collection_by_id({lit(args['collection_id'])})")
    if "factor" in args:
        snippet.assign("factor", lit(float(args["factor"])))
    else:
        snippet.assign("factor", f"source.scale_factor({lit(args['target'])})")
    snippet.assign("new", f"source.scaled_copy(collection, factor=factor, include_products={lit(bool(args.get('include_products', False)))})")
    return snippet.assign("result", "reactions.copy_result(new, source, factor)")


TOOLS = [
    Tool(
        name="get_reaction",
        description=(
            "Get one reaction by id: all its fields and its materials with roles, equivalents and molecule data. "
            "`result` is a dict: id, type, the reaction fields (name, short_label, status, description, observation, "
            "conditions, duration, temperature, vessel_size, gaseous, yield, purification, rxno, ...), "
            "`reference_sample_id`, `variations` (number of rows) and the lists `starting_materials`, `reactants`, "
            "`products`, `solvents`, `purification_solvents` of material dicts (sample id, short_label, name, role, "
            "reference, equivalent, coefficient, purity, target_amount, real_amount, gram, mol, liter, gas_type, "
            "molecule). Changes nothing."),
        input_schema={"type": "object", "properties": {"id": _RID}, "required": ["id"],
                      "additionalProperties": False},
        effect="read", work_package="M3.2",
        calls=("Instance.get_reaction", "reactions.reaction_data"), render=render_get_reaction),
    Tool(
        name="remove_materials",
        description=(
            "Remove materials from a reaction by the sample id of each. `result` is {reaction_id, removed: [{id, "
            "short_label, role}]}. Effect: saves the reaction without them; the ELN unlinks a sample other reactions "
            "use and deletes the others. If the reference material is removed the reaction has none until you set "
            "another. Needs `confirm: true`; an id that is not a material of the reaction removes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "reaction_id": _RID,
                "sample_ids": {"type": "array", "minItems": 1, "maxItems": 50, "uniqueItems": True,
                               "items": {"type": "integer", "minimum": 1},
                               "description": "Sample ids of the materials to remove (any role)."},
                "confirm": {"const": True, "description": "Must be true: the removal deletes materials."}},
            "required": ["reaction_id", "sample_ids", "confirm"], "additionalProperties": False},
        effect="destructive", work_package="M3.2",
        calls=("Instance.get_reaction", "reactions.remove_materials", "Reaction.save", "reactions.removal_result"),
        render=render_remove_materials),
    Tool(
        name="calculate_stoichiometry",
        description=(
            "Compute a reaction's amounts with the ELN's own formulas. `result` is {reaction_id, reference, materials: "
            "[...]}, one dict per material with gram, mol, liter, coefficient, purity and `equivalent` (a product: "
            "`yield` as a fraction, `yield_percent` capped at 100, `max_amount_g`, and for a gas product "
            "`turnover_number` and `turnover_frequency`). `overrides` replace a material's amount in the calculation "
            "only (the others follow); nothing is saved."),
        input_schema={
            "type": "object",
            "properties": {
                "reaction_id": _RID,
                "overrides": {"type": "array", "maxItems": 50,
                              "items": {"type": "object",
                                        "properties": {"sample_id": {"type": "integer", "minimum": 1,
                                                                     "description": "Sample id of a material."},
                                                       "amount": _AMOUNT},
                                        "required": ["sample_id", "amount"], "additionalProperties": False},
                              "description": "Amounts to try instead of the stored ones; local, not saved."}},
            "required": ["reaction_id"], "additionalProperties": False},
        effect="read", work_package="M3.2",
        calls=("Instance.get_reaction", "reactions.stoichiometry"), render=render_calculate_stoichiometry),
    Tool(
        name="scale_reaction",
        description=(
            "Create a scaled copy of an existing reaction, with every amount multiplied by one factor or set to a "
            "target amount. This is not an ELN feature: the target amount of each starting material, reactant and "
            "solvent is multiplied by the factor in its own unit (equivalents stay); they are splits of the source "
            "samples, products are copies whose real amount is cleared (or, with include_products, the scaled source "
            "amount). Gas-schema reactions, mixtures and polymers are refused. `result` is {id, short_label, name, "
            "source_id, factor, materials}. Effect: creates a reaction and its split and copied samples in several "
            "calls; a failure part-way leaves the records written up to that point."),
        input_schema={
            "type": "object",
            "properties": {
                "reaction_id": _RID,
                "collection_id": {"type": "integer", "minimum": 1, "description": "Collection for the new reaction."},
                "factor": {"type": "number", "exclusiveMinimum": 0, "maximum": 1000,
                           "description": "Multiply every amount by this."},
                "target": {"type": "object",
                           "properties": {
                               "material_id": {"type": "integer", "minimum": 1,
                                               "description": "Sample id of a starting material, reactant or solvent."},
                               "value": {"type": "number", "exclusiveMinimum": 0, "description": "Wanted amount."},
                               "unit": {"enum": ["g", "mol", "l"], "description": "Unit of the wanted amount."}},
                           "required": ["material_id", "value", "unit"], "additionalProperties": False,
                           "description": "Alternative to factor: the amount this material should get."},
                "include_products": {"type": "boolean",
                                     "description": "Give products the scaled source amount instead of none. Default false."}},
            "required": ["reaction_id", "collection_id"],
            "oneOf": [{"required": ["factor"]}, {"required": ["target"]}],
            "additionalProperties": False},
        effect="write", work_package="M3.2",
        calls=("Instance.get_reaction", "Instance.get_collection_by_id", "Reaction.scale_factor",
               "Reaction.scaled_copy", "reactions.copy_result"),
        render=render_scale_reaction),
]
