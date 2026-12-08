"""Extended record tools (M8.3): create samples and reactions, edit a reaction's materials, solvent list, locate a record."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.data.elements import BUILTIN_TYPES
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import generic_name_prop, int_id, needs_generic_name
from chemotion_api.mcp.tools.samples import _UPDATE_FIELDS

WORK_PACKAGE = "M8.3"
_IMPORT = ("chemotion_api.mcp.data", "ext_records")
ROLES = ["starting_materials", "reactants", "products", "solvents", "purification_solvents"]

_AMOUNT = {"type": "object",
           "properties": {"value": {"type": "number", "minimum": 0, "description": "The amount."},
                          "unit": {"enum": ["g", "mol", "l"], "description": "Unit of the amount."}},
           "required": ["value", "unit"], "additionalProperties": False,
           "description": "Amount of the sample (target amount)."}
_SAMPLE_FIELDS = {"type": "object", "properties": _UPDATE_FIELDS, "additionalProperties": False, "minProperties": 1,
                  "description": "Sample form fields to set, as in update_sample."}
_STRUCTURE = {
    "smiles": {"type": "string", "minLength": 1, "maxLength": 2000, "description": "Structure as SMILES."},
    "molfile": {"type": "string", "minLength": 1, "maxLength": 200000, "description": "Structure as molfile text."},
    "solvent": {"type": "string", "minLength": 1, "maxLength": 200,
                "description": "Name from the ELN solvent list (see list_solvents); creates a solvent sample."},
}
_ONE_STRUCTURE = [{"required": ["smiles"]}, {"required": ["molfile"]}, {"required": ["solvent"]}]

_NEW_SAMPLE = {
    "type": "object", "additionalProperties": False,
    "properties": {**_STRUCTURE, "fields": _SAMPLE_FIELDS, "amount": _AMOUNT},
    "oneOf": _ONE_STRUCTURE,
    "description": "A new sample: one of smiles, molfile, solvent, with optional fields and amount."}

_REACTION_FIELDS = {
    "name": {"type": "string", "description": "Reaction name."},
    "description": {"type": "string", "description": "Description."},
    "observation": {"type": "string", "description": "Observation."},
    "conditions": {"type": "string", "description": "Conditions."},
    "purification": {"type": "array", "maxItems": 10, "items": {"type": "string"},
                     "description": "Purification methods, e.g. ['Crystallisation']."},
    "status": {"type": "string", "description": "Status, e.g. 'Planned', 'Running', 'Done'."},
    "rxno": {"type": "string", "description": "Reaction type ontology id (RXNO)."},
    "tlc_description": {"type": "string", "description": "TLC description."},
    "tlc_solvents": {"type": "string", "description": "TLC solvents."},
    "rf_value": {"type": "string", "description": "Rf value."},
    "vessel_size": {"type": "object", "additionalProperties": False,
                    "properties": {"amount": {"type": "number", "description": "Size."},
                                   "unit": {"type": "string", "description": "Unit, e.g. 'ml'."}},
                    "description": "Vessel size."},
}
_REACTION_FIELDS_SCHEMA = {"type": "object", "properties": _REACTION_FIELDS, "additionalProperties": False,
                           "minProperties": 1, "description": "Reaction fields to set."}

_MATERIAL_COMMON = {
    "role": {"enum": ROLES, "description": "The list of the reaction the material goes into."},
    "fields": _SAMPLE_FIELDS,
    "amount": _AMOUNT,
    "equivalent": {"type": "number", "minimum": 0, "description": "Equivalent relative to the reference material."},
    "reference": {"type": "boolean", "description": "Make this material the reference of the reaction."},
    "waste": {"type": "boolean", "description": "Mark the material as waste."},
}
_MATERIAL = {
    "type": "object", "additionalProperties": False,
    "properties": {
        **_MATERIAL_COMMON, **_STRUCTURE,
        "sample_id": int_id("Id of an existing sample; the ELN makes a new sub-sample of it the material."),
        "link": {"type": "boolean",
                 "description": "With sample_id: link the sample itself instead of splitting it (default false)."}},
    "required": ["role"],
    "oneOf": [{"required": ["sample_id"]}, *_ONE_STRUCTURE],
    "description": "One material: a role plus an existing sample_id or a new sample (smiles, molfile or solvent)."}


def render_create_samples(args: dict[str, Any]) -> Snippet:
    """Template of ``create_samples``."""
    s = Snippet("create_samples", "write").add_import(*_IMPORT)
    s.assign("collection", f"instance.get_collection_by_id({lit(args['collection_id'])})")
    return s.assign("result", f"ext_records.create_samples(collection, {lit(args['samples'])})")


def render_create_reaction(args: dict[str, Any]) -> Snippet:
    """Template of ``create_reaction``."""
    s = Snippet("create_reaction", "write").add_import(*_IMPORT)
    s.assign("collection", f"instance.get_collection_by_id({lit(args['collection_id'])})")
    s.assign("reaction", "collection.new_reaction()")
    if args.get("fields"):
        s.add(f"ext_records.set_reaction_fields(reaction, {lit(args['fields'])})")
    s.assign("added", f"ext_records.add_materials(instance, collection, reaction, {lit(args.get('materials', []))})")
    s.add("reaction.save()")
    return s.assign("result", "ext_records.materials_result(reaction, added)")


def render_edit_reaction_materials(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_reaction_materials``."""
    s = Snippet("edit_reaction_materials", "write").add_import(*_IMPORT)
    s.assign("reaction", f"instance.get_reaction({lit(args['reaction_id'])})")
    if args["action"] == "add":
        collection = (f"instance.get_collection_by_id({lit(args['collection_id'])})"
                      if "collection_id" in args else "None")
        s.assign("collection", collection)
        s.assign("touched", f"ext_records.add_materials(instance, collection, reaction, {lit(args['materials'])})")
    else:
        s.assign("touched", f"ext_records.update_materials(reaction, {lit(args['updates'])})")
    s.add("reaction.save()")
    return s.assign("result", "ext_records.materials_result(reaction, touched)")


def render_list_solvents(args: dict[str, Any]) -> Snippet:
    """Template of ``list_solvents``."""
    return Snippet("list_solvents", "read").add_import(*_IMPORT).assign("result", "ext_records.list_solvents(instance)")


def render_locate_record(args: dict[str, Any]) -> Snippet:
    """Template of ``locate_record``."""
    s = Snippet("locate_record", "read").add_import("chemotion_api.mcp.data", "elements", "ext_records")
    generic = f", {lit(args['generic_name'])}" if args.get("generic_name") else ""
    s.assign("record", f"elements.get(instance, {lit(args['type'])}, {lit(args['id'])}{generic})")
    opts = ""
    if args.get("measurements"):
        opts = f", with_measurements=True, hierarchy={lit(args.get('hierarchy', True))}"
    return s.assign("result", f"ext_records.locate_record(instance, record{opts})")


TOOLS = [
    Tool(
        name="create_samples",
        description=(
            "Create new samples in one of your collections, one per entry of `samples`: from SMILES, molfile or a "
            "name of the ELN solvent list, with optional form fields (as in update_sample) and an amount. "
            "`result` is {collection_id, samples: [{id, short_label, name, inchikey}]}. Effect: saves one sample per "
            "request, in order; creates the molecule if it is new (shared record). A failure part-way stops the "
            "run and leaves the samples saved before it (the error names their ids)."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Id of the collection to create the samples in (one of your own)."),
                "samples": {"type": "array", "minItems": 1, "maxItems": 50, "items": _NEW_SAMPLE,
                            "description": "The samples to create, up to 50."}},
            "required": ["collection_id", "samples"], "additionalProperties": False},
        effect="write", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_collection_by_id", "ext_records.create_samples"), render=render_create_samples),
    Tool(
        name="create_reaction",
        description=(
            "Create a new reaction in one of your collections with optional fields and materials. A material is an "
            "existing sample (the ELN makes a sub-sample of it, as in the UI) or a new sample from SMILES, molfile "
            "or solvent name, placed in a role list with optional amount, equivalent, reference and waste flags. "
            "`result` is {id, short_label, name, materials: [{id, short_label, role, amount, equivalent}]}. Effect: "
            "saves the new materials and the reaction in one save request; a refused value stops before anything is "
            "saved."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Id of the collection to create the reaction in (one of your own)."),
                "fields": _REACTION_FIELDS_SCHEMA,
                "materials": {"type": "array", "maxItems": 40, "items": _MATERIAL,
                              "description": "Materials to add, up to 40."}},
            "required": ["collection_id"], "additionalProperties": False},
        effect="write", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_collection_by_id", "Collection.new_reaction", "ext_records.set_reaction_fields",
               "ext_records.add_materials", "Reaction.save", "ext_records.materials_result"),
        render=render_create_reaction),
    Tool(
        name="edit_reaction_materials",
        description=(
            "Add materials to an existing reaction, or change the amount, equivalent, reference and waste flag of "
            "materials it already has (remove_materials removes them). `action` is `add` (give `materials`, as in "
            "create_reaction; `collection_id` is needed when a material is a new sample) or `update` (give "
            "`updates`, each naming the material's sample id; an `equivalent` makes the ELN derive the amount from the "
            "reference material, so give an amount or an equivalent, not both). `result` is {id, short_label, name, materials} for the "
            "touched materials. Effect: saves the reaction (one request for the reaction; new samples of `add` "
            "are saved with it)."),
        input_schema={
            "type": "object",
            "properties": {
                "reaction_id": int_id("Id of the reaction."),
                "action": {"enum": ["add", "update"], "description": "add materials or update existing ones."},
                "collection_id": int_id("Collection to create new samples in (action add with a new sample)."),
                "materials": {"type": "array", "minItems": 1, "maxItems": 40, "items": _MATERIAL,
                              "description": "Materials to add (action add)."},
                "updates": {"type": "array", "minItems": 1, "maxItems": 40,
                            "items": {"type": "object", "additionalProperties": False,
                                      "properties": {
                                          "sample_id": int_id("Sample id of the material in the reaction."),
                                          "fields": _SAMPLE_FIELDS, "amount": _AMOUNT,
                                          "equivalent": _MATERIAL_COMMON["equivalent"],
                                          "reference": _MATERIAL_COMMON["reference"],
                                          "waste": _MATERIAL_COMMON["waste"]},
                                      "required": ["sample_id"]},
                            "description": "Changes to materials (action update)."}},
            "required": ["reaction_id", "action"],
            "allOf": [{"if": {"properties": {"action": {"const": "add"}}, "required": ["action"]},
                       "then": {"required": ["materials"], "properties": {"updates": False}},
                       "else": {"required": ["updates"], "properties": {"materials": False, "collection_id": False}}}],
            "additionalProperties": False},
        effect="write", work_package=WORK_PACKAGE, extended=True,
        calls=("Instance.get_reaction", "Instance.get_collection_by_id", "ext_records.add_materials",
               "ext_records.update_materials", "Reaction.save", "ext_records.materials_result"),
        render=render_edit_reaction_materials),
    Tool(
        name="list_solvents",
        description=("List the names of the ELN's predefined solvents, which create_samples accepts as `solvent`. "
                     "`result` is a list of strings. Changes nothing."),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
        effect="read", work_package=WORK_PACKAGE, extended=True,
        calls=("ext_records.list_solvents",), render=render_list_solvents),
    Tool(
        name="locate_record",
        description=(
            "Find where a saved record lives: its address in the web client, one collection it is in and, for a "
            "sample when asked, its measurements. `result` is {type, id, url, collection: {id, path, label}} plus "
            "`measurements` ([{id, sample_id, description, value, unit, source_type, source_id}]). The URL is built "
            "from the connection's host; it is not issued by the server. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "type": {"enum": list(BUILTIN_TYPES) + ["generic"], "description": "Element type."},
                "id": int_id("Database id of the record."),
                "generic_name": generic_name_prop(),
                "measurements": {"type": "boolean", "description": "Also list the measurements of a sample (default false)."},
                "hierarchy": {"type": "boolean",
                              "description": "With measurements: include the sample's whole split family (default true)."}},
            "required": ["type", "id"], "allOf": [needs_generic_name()], "additionalProperties": False},
        effect="read", work_package=WORK_PACKAGE, extended=True,
        calls=("elements.get", "Instance.get_collection_of_element", "AbstractElement.url",
               "AbstractElement.measurements", "ext_records.locate_record"),
        render=render_locate_record),
]
