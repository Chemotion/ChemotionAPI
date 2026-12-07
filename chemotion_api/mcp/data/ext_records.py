"""Helpers of the extended record tools (M8.3): create samples and reactions, edit reaction materials, locate records.

Nothing here imports the MCP SDK. Snippets import the module as
``from chemotion_api.mcp.data import ext_records``.
"""
from __future__ import annotations

from typing import Any

from chemotion_api import Instance
from chemotion_api.collection import AbstractEditableCollection
from chemotion_api.elements.reaction import Reaction
from chemotion_api.elements.sample import Sample
from chemotion_api.mcp.data import elements, samples
from chemotion_api.mcp.data.common import plain

ROLES = ("starting_materials", "reactants", "products", "solvents", "purification_solvents")


def new_sample(collection: AbstractEditableCollection, spec: dict[str, Any]) -> Sample:
    """An unsaved sample in ``collection`` from ``spec``: one of ``smiles``, ``molfile`` or ``solvent``
    (a name of the ELN solvent list), plus optional ``fields``, ``amount`` and ``segments`` as in ``update_sample``.

    :raises ValueError: if the spec names no structure, or the client refuses a value
    """
    if "smiles" in spec:
        sample = collection.new_sample_smiles(spec["smiles"])
    elif "molfile" in spec:
        sample = collection.new_sample_molfile(spec["molfile"])
    elif "solvent" in spec:
        sample = collection.new_solvent(spec["solvent"])
    else:
        raise ValueError("A new sample needs one of smiles, molfile or solvent.")
    samples.apply_fields(sample, spec.get("fields"), spec.get("amount"), spec.get("segments"))
    return sample


def _row(sample: Sample) -> dict[str, Any]:
    molecule = sample.molecule
    return {"id": sample.id, "short_label": sample.short_label, "name": sample.name,
            "inchikey": molecule.get("inchikey") if molecule is not None else None}


def create_samples(collection: AbstractEditableCollection, specs: list[dict[str, Any]]) -> dict[str, Any]:
    """Create and save one sample per spec, one request each, in order.

    :return: ``{'collection_id', 'samples': [{'id', 'short_label', 'name', 'inchikey'}]}``
    :raises RuntimeError: naming the failed entry and the ids saved before it (those stay in the ELN)
    """
    done: list[dict[str, Any]] = []
    for index, spec in enumerate(specs):
        try:
            sample = new_sample(collection, spec)
            sample.save()
        except Exception as error:  # noqa: BLE001 - say what was written before the failure
            saved = ", ".join(str(r["id"]) for r in done) or "none"
            raise RuntimeError(f"Sample {index} was not created ({type(error).__name__}: {error}). "
                               f"Saved before it: {saved}.") from error
        done.append(_row(sample))
    return {"collection_id": collection.id, "samples": done}


def list_solvents(instance: Instance) -> list[str]:
    """The names of the ELN's predefined solvents (``create_samples`` takes them as ``solvent``)."""
    return list(instance.get_solvent_list())


def add_materials(instance: Instance, collection: AbstractEditableCollection | None, reaction: Reaction,
                  entries: list[dict[str, Any]]) -> list[tuple[str, Sample]]:
    """Add materials to the reaction's lists (the caller saves the reaction).

    An entry names a ``role`` and one of ``sample_id`` (an existing sample, which the ELN splits: the
    material is a new sub-sample of it, as in the UI; ``link: true`` links the sample itself instead),
    ``smiles``, ``molfile`` or ``solvent`` (a new sample created in ``collection``), plus optional
    ``fields``, ``amount``, ``equivalent``, ``reference`` and ``waste``.

    :return: ``(role, material)`` of each added material, in order
    :raises ValueError: for a new sample without a collection, or a value the client refuses
    """
    for entry in entries:
        _check_reference_role(entry["role"], entry)
    done: list[tuple[str, Sample, dict[str, Any]]] = []
    for entry in entries:
        role = entry["role"]
        materials = getattr(reaction, role)
        if "sample_id" in entry:
            sample = instance.get_sample(entry["sample_id"])
            if entry.get("link"):
                materials.append_no_split(sample)
            else:
                materials.append(sample)
            material = materials[-1]
            samples.apply_fields(material, entry.get("fields"), entry.get("amount"), None)
        else:
            if collection is None:
                raise ValueError("A new sample needs a collection: give collection_id.")
            sample = new_sample(collection, entry)
            materials.append_no_split(sample)
            material = materials[-1]
        done.append((role, material, entry))
    _link_fields(reaction, done)
    return [(role, material) for role, material, _ in done]


#: The roles a reaction's reference material can have (the ELN's reference is a starting material or reactant).
_REFERENCE_ROLES = ("starting_materials", "reactants")


def _check_reference_role(role: str, entry: dict[str, Any]) -> None:
    if entry.get("reference") and role not in _REFERENCE_ROLES:
        raise ValueError(f"Only a starting material or reactant can be the reference, not one of {role}. "
                         "Nothing was changed.")


def _link_fields(reaction: Reaction, done: list[tuple[str, Sample, dict[str, Any]]]) -> None:
    """Set the reference first, then equivalents and waste flags, so that every equivalent is relative to
    the reference the call leaves, whatever the order of the entries."""
    for _, material, entry in done:
        if entry.get("reference"):
            reaction.reference_sample = material
        elif "reference" in entry and reaction.reference_sample is material:
            reaction.reference_sample = None
    for _, material, entry in done:
        if "equivalent" in entry and reaction.reference_sample is None:
            raise ValueError("An equivalent is relative to the reaction's reference material, and the reaction "
                             "has none: make a starting material or reactant the reference.")
        for key in ("equivalent", "waste"):
            if key in entry:
                material.properties[key] = entry[key]


def update_materials(reaction: Reaction, updates: list[dict[str, Any]]) -> list[tuple[str, Sample]]:
    """Change materials of the reaction in place (the caller saves). An update names the material's
    ``sample_id`` and any of ``amount``, ``equivalent``, ``reference``, ``waste``, ``fields``.

    :raises ValueError: naming a sample id that is no material of the reaction (nothing is changed then)
    """
    found: list[tuple[str, Sample, dict[str, Any]]] = []
    for update in updates:
        match = next(((role, s) for role in ROLES for s in getattr(reaction, role) if s.id == update["sample_id"]), None)
        if match is None:
            raise ValueError(f"Sample {update['sample_id']} is no material of reaction {reaction.id}. "
                             "Nothing was changed.")
        _check_reference_role(match[0], update)
        found.append((match[0], match[1], update))
    for _, material, update in found:
        samples.apply_fields(material, update.get("fields"), update.get("amount"), None)
    _link_fields(reaction, found)
    return [(role, material) for role, material, _ in found]


def _saved_material(reaction: Reaction, role: str, material: Sample) -> Sample:
    """The reaction's material, as reloaded, that ``material`` became: the same id, else (a sample new
    with this save) the same place in the list."""
    current = list(getattr(reaction, role))
    if material.id is not None:
        found = next((s for s in current if s.id == material.id), None)
        if found is not None:
            return found
    position = material.properties.get("position")
    return next((s for s in current if s.properties.get("position") == position), material)


def materials_result(reaction: Reaction, touched: list[tuple[str, Sample]]) -> dict[str, Any]:
    """The result of the reaction tools: the reaction and the touched materials, read from the reaction
    reloaded after the save (a save does not give the material objects made before it their new ids)."""
    reaction.load()
    saved = [(role, _saved_material(reaction, role, s)) for role, s in touched]
    return {"id": reaction.id, "short_label": reaction.short_label, "name": reaction.name,
            "materials": [{"id": s.id, "short_label": s.properties["short_label"], "role": role,
                           "amount": plain(s.get_amount()), "equivalent": s.properties["equivalent"]}
                          for role, s in saved]}


def set_reaction_fields(reaction: Reaction, fields: dict[str, Any] | None) -> None:
    """Set reaction fields (no save)."""
    if fields:
        elements.set_fields(reaction, fields)


def locate_record(instance: Instance, record: Any, with_measurements: bool = False,
                  hierarchy: bool = True) -> dict[str, Any]:
    """Where a saved record lives: its web URL, a collection it is in and, for a sample, its measurements.

    :return: ``{'type', 'id', 'url', 'collection': {'id', 'path', 'label'}, 'measurements'?}``
    :raises KeyError: if the collection cannot be found (also when the record's first collection is not one
        of your own, e.g. a record shared with you)
    """
    try:
        collection = instance.get_collection_of_element(record)
    except IndexError:
        raise KeyError(f"{record.element_type} {record.id} is in none of your own collections.") from None
    data: dict[str, Any] = {"type": record.element_type, "id": record.id, "url": record.url(collection.id),
                            "collection": {"id": collection.id, "path": collection.get_path(),
                                           "label": collection.label}}
    if with_measurements:
        data["measurements"] = [
            {"id": m.id, "sample_id": m.sample_id, "description": m.description, "value": m.value,
             "unit": m.unit, "source_type": m.source_type, "source_id": m.source_id}
            for m in record.measurements(hierarchy=hierarchy)]
    return data
