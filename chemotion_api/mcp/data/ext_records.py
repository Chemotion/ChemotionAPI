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
    added: list[tuple[str, Sample]] = []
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
        _link_fields(reaction, material, entry)
        added.append((role, material))
    return added


def _link_fields(reaction: Reaction, material: Sample, entry: dict[str, Any]) -> None:
    for key in ("equivalent", "waste"):
        if key in entry:
            material.properties[key] = entry[key]
    if entry.get("reference"):
        reaction.reference_sample = material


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
        found.append((match[0], match[1], update))
    for _, material, update in found:
        samples.apply_fields(material, update.get("fields"), update.get("amount"), None)
        _link_fields(reaction, material, update)
    return [(role, material) for role, material, _ in found]


def materials_result(reaction: Reaction, touched: list[tuple[str, Sample]]) -> dict[str, Any]:
    """The result of the reaction tools: the reaction and the touched materials (after the save)."""
    return {"id": reaction.id, "short_label": reaction.short_label, "name": reaction.name,
            "materials": [{"id": s.id, "short_label": s.properties["short_label"], "role": role,
                           "amount": plain(s.get_amount()), "equivalent": s.properties["equivalent"]}
                          for role, s in touched]}


def set_reaction_fields(reaction: Reaction, fields: dict[str, Any] | None) -> None:
    """Set reaction fields (no save)."""
    if fields:
        elements.set_fields(reaction, fields)


def locate_record(instance: Instance, record: Any, with_measurements: bool = False,
                  hierarchy: bool = True) -> dict[str, Any]:
    """Where a saved record lives: its web URL, a collection it is in and, for a sample, its measurements.

    :return: ``{'type', 'id', 'url', 'collection': {'id', 'path', 'label'}, 'measurements'?}``
    :raises KeyError: if the collection cannot be found
    """
    collection = instance.get_collection_of_element(record)
    data: dict[str, Any] = {"type": record.element_type, "id": record.id, "url": record.url(collection.id),
                            "collection": {"id": collection.id, "path": collection.get_path(),
                                           "label": collection.label}}
    if with_measurements:
        data["measurements"] = [
            {"id": m.id, "sample_id": m.sample_id, "description": m.description, "value": m.value,
             "unit": m.unit, "source_type": m.source_type, "source_id": m.source_id}
            for m in record.measurements(hierarchy=hierarchy)]
    return data
