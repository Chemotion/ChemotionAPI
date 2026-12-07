"""Plain-data helpers of the sample tools (``get_sample``, ``update_sample``, ``change_sample_structure``).

Nothing here imports the MCP SDK. Snippets import the module as
``from chemotion_api.mcp.data import samples``.
"""
from typing import Any

from chemotion_api.elements.sample import Sample
from chemotion_api.mcp.data.common import plain

#: The parts of a sample ``get_sample`` can leave out or include.
PARTS = ("molecule", "amounts", "structure", "components", "reactions", "collections")

_FIELDS = ("name", "short_label", "external_label", "description", "location", "purity", "density",
           "boiling_point_lowerbound", "boiling_point_upperbound", "melting_point_lowerbound",
           "melting_point_upperbound", "stereo", "solvent", "is_top_secret", "is_restricted",
           "decoupled", "inventory_sample", "user_labels", "waste", "metrics", "sum_formula")

_MOLECULE = ("id", "cano_smiles", "inchikey", "sum_formular", "molecular_weight", "exact_molecular_weight",
             "iupac_name", "cas", "names", "density", "melting_point", "boiling_point")


def sample_data(sample: Sample, parts: list[str] | tuple[str, ...] = PARTS) -> dict[str, Any]:
    """One sample as plain data.

    Always: ``id``, ``type``, ``name``, ``short_label``, the form fields (``external_label``,
    ``description``, ``location``, ``purity``, ``density``, boiling/melting bounds, ``stereo``,
    ``solvent``, flags, ``user_labels``), ``molarity``, ``sample_type`` and ``xref``. The optional
    ``parts`` add ``molecule`` (identity of the structure), ``amounts`` (target and real amount and
    the amount in g, mol and l), ``structure`` (``structure_svg`` text, ``None`` without an image),
    ``components`` (a mixture's components), ``reactions`` (the reaction the ELN links the sample to,
    with its role) and ``collections`` (the collection labels of the sample).
    """
    props = sample.properties
    data: dict[str, Any] = {"id": sample.id, "type": sample.element_type}
    for key in _FIELDS:
        if key in props:
            data[key] = plain(props[key])
    data["molarity"] = plain(props["molarity"]) if "molarity" in props else None
    json_data = sample.json_data or {}
    data["sample_type"] = json_data.get("sample_type")
    data["xref"] = plain(json_data.get("xref") or {})
    if "molecule" in parts:
        molecule = sample.molecule
        data["molecule"] = {k: plain(molecule.get(k)) for k in _MOLECULE}
    if "amounts" in parts:
        data["amounts"] = {"target_amount": plain(props["target_amount"]), "real_amount": plain(props["real_amount"]),
                           "gram": sample.gram, "mol": sample.mol, "liter": sample.liter}
    if "structure" in parts:
        data["structure_svg"] = _svg(sample)
    if "components" in parts:
        data["components"] = [_component(c) for c in sample.components()] if sample.is_mixture else []
    if "reactions" in parts:
        data["reactions"] = _reactions(sample)
    if "collections" in parts:
        tag = json_data.get("tag") or {}
        data["collections"] = plain((tag.get("taggable_data") or {}).get("collection_labels") or [])
    return data


def _svg(sample: Sample) -> str | None:
    if not sample.svg_path:
        return None
    try:
        return str(sample.load_image().content.decode("utf-8"))
    except (ConnectionError, ValueError):
        return None


def _component(component: Any) -> dict[str, Any]:
    molecule = component.molecule
    return {"id": component.id, "name": component.name, "position": component.position,
            "inchikey": molecule.get("inchikey") if molecule is not None else None,
            "properties": plain(component.properties)}


def _reactions(sample: Sample) -> list[dict[str, Any]]:
    reaction = sample.reaction
    if reaction is None:
        return []
    return [{"id": reaction.id, "short_label": reaction.short_label, "name": reaction.name,
             "role": sample.role_in_reaction}]


def apply_fields(sample: Sample, fields: dict[str, Any] | None = None, amount: dict[str, Any] | None = None,
                 segments: dict[str, Any] | None = None) -> list[str]:
    """Set form fields, the amount and segment values on ``sample`` (no save).

    ``fields`` keys are sample property names (the ``update_sample`` schema limits them to the form
    fields). ``molarity`` is a number in M. ``solvent`` is a list of ``{"name"}`` (ELN solvent list)
    or ``{"smiles"}`` entries and replaces the current solvents. ``amount`` is ``{"value", "unit"}``
    (g, mol or l), ``segments`` ``{segment: {layer: {field: value}}}``.

    :return: what was set, for example ``["description", "amount", "segments.Seg.layer.field"]``
    :raises ValueError: for a value the client refuses (purity outside 0..1, an unknown unit, ...)
    :raises KeyError: for an unknown solvent name, segment, layer or field
    """
    changed: list[str] = []
    for key, value in (fields or {}).items():
        props = sample.properties
        if key == "molarity":
            props["molarity"] = {"value": value, "unit": "M"}
        elif key == "solvent":
            solvents = props["solvent"]
            del solvents[:]
            for entry in value:
                if "smiles" in entry:
                    solvents.add_new_smiles(entry["smiles"])
                else:
                    solvents.add_new_name(entry["name"])
        else:
            props[key] = value
        changed.append(key)
    if amount is not None:
        sample.set_amount(amount["value"], amount["unit"])
        changed.append("amount")
    for seg, layers in (segments or {}).items():
        segment = sample.segments.get(seg)
        for layer, values in layers.items():
            for field, value in values.items():
                segment[layer][field] = value
                changed.append(f"segments.{seg}.{layer}.{field}")
    return changed


def written(sample: Sample, changed: list[str]) -> dict[str, Any]:
    """The small result of ``update_sample``: the id, short label and what was changed."""
    return {"id": sample.id, "short_label": sample.short_label, "changed": changed}


def structure_result(sample: Sample, old_inchikey: str | None) -> dict[str, Any]:
    """The result of ``change_sample_structure``: the sample and its old and new structure."""
    molecule = sample.molecule
    return {"id": sample.id, "cano_smiles": molecule.get("cano_smiles"), "inchikey": molecule.get("inchikey"),
            "sum_formular": molecule.get("sum_formular"), "old_inchikey": old_inchikey}
