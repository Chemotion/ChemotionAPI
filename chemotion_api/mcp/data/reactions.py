"""Plain-data helpers of the reaction tools (``get_reaction``, ``remove_materials``,
``calculate_stoichiometry``, ``scale_reaction``).

Nothing here imports the MCP SDK. Snippets import the module as
``from chemotion_api.mcp.data import reactions``.
"""
from typing import Any

from chemotion_api.elements.reaction import Reaction
from chemotion_api.elements.sample import Sample
from chemotion_api.mcp.data.common import plain

ROLES = ("starting_materials", "reactants", "products", "solvents", "purification_solvents")

_FIELDS = ("name", "short_label", "status", "description", "observation", "conditions", "duration", "temperature",
           "vessel_size", "gaseous", "yield", "dangerous_products", "purification", "rxno", "user_labels",
           "timestamp_start", "timestamp_stop", "tlc_description", "tlc_solvents", "rf_value")

_MOLECULE = ("id", "cano_smiles", "inchikey", "sum_formular", "molecular_weight", "iupac_name", "cas")


def _molecule(sample: Sample) -> dict[str, Any]:
    molecule = sample.molecule
    return {k: plain(molecule.get(k)) for k in _MOLECULE}


def material_data(sample: Sample, role: str) -> dict[str, Any]:
    """One material of a reaction: the sample and its place in the reaction.

    Keys: ``id``, ``short_label``, ``name``, ``role``, ``reference``, ``equivalent`` (for a product
    the yield as a fraction), ``coefficient``, ``purity``, ``waste``, ``position``,
    ``target_amount``, ``real_amount``, ``gram``, ``mol``, ``liter``, ``gas_type`` and ``molecule``.
    """
    props = sample.properties
    return {
        "id": sample.id, "short_label": props["short_label"], "name": props["name"], "role": role,
        "reference": bool(props["reference"]), "equivalent": props["equivalent"],
        "coefficient": props["coefficient"], "purity": props["purity"], "waste": props["waste"],
        "position": props["position"], "target_amount": plain(props["target_amount"]),
        "real_amount": plain(props["real_amount"]), "gram": sample.gram, "mol": sample.mol,
        "liter": sample.liter, "gas_type": plain(props["gas_type"]), "molecule": _molecule(sample),
    }


def reaction_data(reaction: Reaction) -> dict[str, Any]:
    """One reaction as plain data.

    ``id``, ``type``, the reaction fields (name, short_label, status, description, observation,
    conditions, duration, temperature, vessel_size, gaseous, yield, purification, rxno, ...),
    ``reference_sample_id``, ``variations`` (number of rows) and one list of
    :func:`material_data` dicts for each of the five roles.
    """
    props = reaction.properties
    data: dict[str, Any] = {"id": reaction.id, "type": reaction.element_type, "name": reaction.name,
                            "short_label": reaction.short_label}
    for key in _FIELDS:
        if key in props:
            data[key] = plain(props[key])
    reference = reaction.reference_sample
    data["reference_sample_id"] = None if reference is None else reference.id
    for role in ROLES:
        data[role] = [material_data(s, role) for s in getattr(reaction, role)]
    # Counted from the stored rows: parsing them (reaction.variations) fails for the diff-list format of
    # newer ELNs and for materials without a molecule, and a plain read must not.
    data["variations"] = len((reaction.json_data or {}).get("variations") or [])
    return data


def _materials(reaction: Reaction) -> list[tuple[str, Sample]]:
    return [(role, s) for role in ROLES for s in getattr(reaction, role)]


def stoichiometry(reaction: Reaction, overrides: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The amounts of a reaction by the ELN's formulas, computed locally (nothing is saved).

    ``overrides`` is a list of ``{"sample_id", "amount": {"value", "unit"}}`` (unit g, mol, l or
    Equivalent): each is applied to the loaded material first, so the others follow (equivalents,
    yields, and the amounts of the materials set by equivalent). The result has the ``reference``
    id and one dict per material: ``id``, ``short_label``, ``role``, ``gram``, ``mol``, ``liter``,
    ``equivalent`` (a product: ``yield`` as fraction and ``yield_percent``, at most 100 %),
    ``max_amount_g`` (a product's theoretical maximum), ``coefficient``, ``purity`` and for a gas
    product ``turnover_number`` and ``turnover_frequency``.

    :raises ValueError: for an override naming a sample that is not in the reaction, or one the
        client refuses (a unit the role cannot have)
    """
    by_id = {s.id: s for _, s in _materials(reaction)}
    for item in overrides or []:
        sample = by_id.get(item["sample_id"])
        if sample is None:
            raise ValueError(f"Sample {item['sample_id']} is not a material of reaction {reaction.id}.")
        sample.set_amount(item["amount"]["value"], item["amount"]["unit"])
    reference = reaction.reference_sample
    rows = []
    for role, sample in _materials(reaction):
        row: dict[str, Any] = {"id": sample.id, "short_label": sample.properties["short_label"], "role": role,
                               "reference": bool(sample.properties["reference"]), "gram": sample.gram,
                               "mol": sample.mol, "liter": sample.liter, "coefficient": sample.properties["coefficient"],
                               "purity": sample.properties["purity"]}
        equivalent = sample.properties["equivalent"]
        if role == "products":
            row["yield"] = equivalent
            row["yield_percent"] = None if equivalent is None else equivalent * 100
            row["max_amount_g"] = sample.max_amount
            if sample.gas_type.value == "gas":
                row["turnover_number"] = sample.calculate_turnover_number()
                row["turnover_frequency"] = sample.calculate_turnover_frequency()
        else:
            row["equivalent"] = equivalent
        rows.append(row)
    return {"reaction_id": reaction.id, "reference": None if reference is None else reference.id, "materials": rows}


def remove_materials(reaction: Reaction, sample_ids: list[int]) -> list[dict[str, Any]]:
    """Take the materials with these sample ids out of the reaction's lists (the caller saves).

    Nothing is removed if one id is not a material of the reaction. Removing the reference leaves
    the reaction without one until another is set.

    :return: what was removed: ``{"id", "short_label", "role"}`` each
    :raises ValueError: naming the ids that are no material of the reaction
    """
    wanted = set(sample_ids)
    found = [(role, s) for role, s in _materials(reaction) if s.id in wanted]
    missing = wanted - {s.id for _, s in found}
    if missing:
        raise ValueError(f"Not materials of reaction {reaction.id}: {sorted(missing)}. Nothing was removed.")
    removed = []
    for role, sample in found:
        materials = getattr(reaction, role)
        for i, item in enumerate(materials):
            if item is sample:
                del materials[i]
                break
        removed.append({"id": sample.id, "short_label": sample.properties["short_label"], "role": role})
    return removed


def removal_result(reaction: Reaction, removed: list[dict[str, Any]]) -> dict[str, Any]:
    """The small result of ``remove_materials``: the reaction and the removed materials."""
    return {"reaction_id": reaction.id, "removed": removed}


def copy_result(new: Reaction, source: Reaction, factor: float) -> dict[str, Any]:
    """The result of ``scale_reaction``: the new reaction, its source, the factor and the new materials' amounts."""
    return {"id": new.id, "short_label": new.short_label, "name": new.name, "source_id": source.id,
            "factor": factor,
            "materials": [{"id": s.id, "short_label": s.properties["short_label"], "role": role,
                           "amount": plain(s.get_amount())} for role, s in _materials(new)]}
