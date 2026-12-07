"""Sample tools (M3.1): ``get_sample``, ``update_sample``, ``change_sample_structure``."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.data.samples import PARTS
from chemotion_api.mcp.render import Snippet, lit

_ID = {"type": "integer", "minimum": 1, "description": "Id of the sample."}

_UPDATE_FIELDS: dict[str, Any] = {
    "name": {"type": "string", "description": "Sample name."},
    "external_label": {"type": "string", "description": "External label."},
    "description": {"type": "string", "description": "Description (plain text)."},
    "location": {"type": "string", "description": "Storage location."},
    "purity": {"type": "number", "exclusiveMinimum": 0, "maximum": 1, "description": "Purity as a fraction, 0 < p <= 1."},
    "density": {"type": "number", "minimum": 0, "description": "Density in g/ml (clears the molarity in the ELN)."},
    "molarity": {"type": "number", "minimum": 0, "description": "Molarity in mol/l."},
    "boiling_point_lowerbound": {"type": "number", "description": "Lower boiling point bound in degrees C."},
    "boiling_point_upperbound": {"type": "number", "description": "Upper boiling point bound in degrees C."},
    "melting_point_lowerbound": {"type": "number", "description": "Lower melting point bound in degrees C."},
    "melting_point_upperbound": {"type": "number", "description": "Upper melting point bound in degrees C."},
    "stereo": {
        "type": "object",
        "properties": {"abs": {"type": "string", "description": "Absolute configuration, e.g. 'any', 'rac', '(S)'."},
                       "rel": {"type": "string", "description": "Relative configuration, e.g. 'any', 'cis', 'syn'."}},
        "additionalProperties": False, "description": "Stereochemistry; give both keys."},
    "solvent": {
        "type": "array", "maxItems": 10,
        "items": {"type": "object",
                  "properties": {"name": {"type": "string", "description": "Name from the ELN solvent list."},
                                 "smiles": {"type": "string", "description": "SMILES of the solvent."}},
                  "minProperties": 1, "maxProperties": 1, "additionalProperties": False},
        "description": "Solvents of the sample; replaces the current ones. Each entry has `name` or `smiles`."},
    "is_top_secret": {"type": "boolean", "description": "Top secret flag."},
    "inventory_sample": {"type": "boolean", "description": "Whether the sample is part of the inventory."},
    "user_labels": {"type": "array", "maxItems": 50, "items": {"type": "integer", "minimum": 1},
                    "description": "Ids of the user labels; replaces the current ones."},
}


def render_get_sample(args: dict[str, Any]) -> Snippet:
    """Template of ``get_sample``."""
    parts = args.get("parts", list(PARTS))
    snippet = Snippet("get_sample", "read").add_import("chemotion_api.mcp.data", "samples")
    snippet.assign("sample", f"instance.get_sample({lit(args['id'])})")
    return snippet.assign("result", f"samples.sample_data(sample, {lit(parts)})")


def render_update_sample(args: dict[str, Any]) -> Snippet:
    """Template of ``update_sample``."""
    snippet = Snippet("update_sample", "write").add_import("chemotion_api.mcp.data", "samples")
    snippet.assign("sample", f"instance.get_sample({lit(args['id'])})")
    snippet.assign("changed", "samples.apply_fields(sample, "
                   f"{lit(args.get('fields'))}, {lit(args.get('amount'))}, {lit(args.get('segments'))})")
    snippet.add("sample.save()")
    return snippet.assign("result", "samples.written(sample, changed)")


def render_change_sample_structure(args: dict[str, Any]) -> Snippet:
    """Template of ``change_sample_structure``."""
    snippet = Snippet("change_sample_structure", "write").add_import("chemotion_api.mcp.data", "samples")
    if "smiles" in args:
        snippet.assign("molecule", f"instance.molecule().create_molecule_by_smiles({lit(args['smiles'])})")
    else:
        snippet.assign("molecule", f"instance.molecule().create_molecule_by_molfile({lit(args['molfile'])})")
    snippet.assign("sample", f"instance.get_sample({lit(args['id'])})")
    snippet.assign("old_inchikey", "sample.molecule.get('inchikey')")
    snippet.add("sample.molecule = molecule")
    snippet.add("sample.save()")
    return snippet.assign("result", "samples.structure_result(sample, old_inchikey)")


TOOLS = [
    Tool(
        name="get_sample",
        description=(
            "Get one sample by id: molecule data, CAS number, amounts, structure, stereo, solvents, xref, labels, "
            "collections and reactions it takes part in. `result` is a dict: id, type, name, short_label, the form "
            "fields (external_label, description, location, purity, density, molarity, boiling/melting bounds, "
            "stereo, solvent, flags, user_labels), sample_type, xref, and the requested `parts`: `molecule` (cano_smiles, "
            "inchikey, sum_formular, molecular_weight, cas, names, ...), `amounts` (target_amount, real_amount, "
            "gram, mol, liter), `structure` (`structure_svg`, the SVG text or null), `components` (of a mixture), "
            "`reactions` (the reaction the ELN links the sample to, with its role; a list of at most one) and "
            "`collections` (collection labels). Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "id": _ID,
                "parts": {"type": "array", "maxItems": len(PARTS), "uniqueItems": True,
                          "items": {"enum": list(PARTS)},
                          "description": "Parts to include besides the basic fields; default all of them. "
                                         "Leave `structure` out to skip the SVG request."}},
            "required": ["id"], "additionalProperties": False},
        effect="read", work_package="M3.1",
        calls=("Instance.get_sample", "samples.sample_data"), render=render_get_sample),
    Tool(
        name="update_sample",
        description=(
            "Change fields of one existing sample: the plain ones and the others of the sample form. Give any of "
            "`fields`, an `amount` and `segments` ({segment: {layer: {field: value}}}). Fields of a sample's place in "
            "a reaction (equivalent, coefficient, reference, waste, position) are not accepted; change them on the "
            "reaction. `result` is {id, short_label, changed}. Effect: saves the sample (one request; a value the "
            "client refuses stops before anything is saved)."),
        input_schema={
            "type": "object",
            "properties": {
                "id": _ID,
                "fields": {"type": "object", "properties": _UPDATE_FIELDS, "additionalProperties": False,
                           "minProperties": 1, "description": "Form fields to set."},
                "amount": {"type": "object",
                           "properties": {"value": {"type": "number", "minimum": 0, "description": "The amount."},
                                          "unit": {"enum": ["g", "mol", "l"], "description": "Unit of the amount."}},
                           "required": ["value", "unit"], "additionalProperties": False,
                           "description": "The amount of the sample (target amount; real amount for a product)."},
                "segments": {"type": "object", "maxProperties": 20,
                             "additionalProperties": {"type": "object", "maxProperties": 50,
                                                      "additionalProperties": {"type": "object", "maxProperties": 100}},
                             "description": "Segment values {segment label: {layer: {field: value}}}."}},
            "required": ["id"],
            "anyOf": [{"required": ["fields"]}, {"required": ["amount"]}, {"required": ["segments"]}],
            "additionalProperties": False},
        effect="write", work_package="M3.1",
        calls=("Instance.get_sample", "samples.apply_fields", "Sample.save", "samples.written"),
        render=render_update_sample),
    Tool(
        name="change_sample_structure",
        description=(
            "Replace the structure of one existing sample with a new one, given as smiles or molfile. `result` is "
            "{id, cano_smiles, inchikey, sum_formular, old_inchikey}. Effect: creates the molecule in the ELN if it "
            "is new (shared record), then saves the sample with it; analyses stay. The previous structure is kept "
            "only in the sample's version history."),
        input_schema={
            "type": "object",
            "properties": {
                "id": _ID,
                "smiles": {"type": "string", "minLength": 1, "maxLength": 2000, "description": "New structure as SMILES."},
                "molfile": {"type": "string", "minLength": 1, "maxLength": 200000, "description": "New structure as molfile text."}},
            "required": ["id"],
            "oneOf": [{"required": ["smiles"]}, {"required": ["molfile"]}],
            "additionalProperties": False},
        effect="write", work_package="M3.1",
        calls=("Instance.molecule", "MoleculeManager.create_molecule_by_smiles",
               "MoleculeManager.create_molecule_by_molfile", "Instance.get_sample", "Molecule.get", "Sample.save",
               "samples.structure_result"),
        render=render_change_sample_structure),
]
