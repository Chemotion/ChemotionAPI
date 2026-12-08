"""Offline tests of the extended record tools (M8.3): create samples and reactions, edit materials, locate."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mcp_m3_helpers import HOSTILE, check, hostile_stays_literal, rejects  # noqa: E402

from chemotion_api.mcp import catalog  # noqa: E402
from chemotion_api.mcp.tools import ext_records  # noqa: E402

NAMES = ["create_samples", "create_reaction", "edit_reaction_materials", "list_solvents", "locate_record"]


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


def test_tools_are_extended_m83():
    tools = {t.name: t for t in ext_records.TOOLS}
    assert list(tools) == NAMES
    assert all(t.extended and t.work_package == "M8.3" for t in tools.values())
    assert {n: t.effect for n, t in tools.items()} == {
        "create_samples": "write", "create_reaction": "write", "edit_reaction_materials": "write",
        "list_solvents": "read", "locate_record": "read"}
    catalog.build_registry(ext_records.TOOLS)  # every schema passes the registration rules


def test_not_offered_without_extended():
    catalog.set_extended(False)
    with pytest.raises(catalog.UnknownTool):
        catalog.call("create_samples", {"collection_id": 1, "samples": [{"smiles": "C"}]})


def test_create_samples_renders():
    source = check("create_samples", {"collection_id": 4, "samples": [
        {"smiles": "CCO", "fields": {"name": "e"}, "amount": {"value": 1, "unit": "g"}},
        {"molfile": "m"}, {"solvent": "Chloroform-d1 (CDCl3)"}]})
    assert "instance.get_collection_by_id(4)" in source and "ext_records.create_samples(collection" in source
    assert "'CCO'" in source and "'molfile'" in source
    assert source.splitlines()[0].endswith("create_samples (write)")


@pytest.mark.parametrize("args", [
    {}, {"collection_id": 1}, {"collection_id": 1, "samples": []}, {"collection_id": 0, "samples": [{"smiles": "C"}]},
    {"collection_id": 1, "samples": [{}]},                                         # no structure
    {"collection_id": 1, "samples": [{"smiles": "C", "molfile": "m"}]},             # two structures
    {"collection_id": 1, "samples": [{"smiles": "C", "x": 1}]},
    {"collection_id": 1, "samples": [{"smiles": "C", "amount": {"value": 1, "unit": "x"}}]},
    {"collection_id": 1, "samples": [{"smiles": "C"}] * 51},
])
def test_create_samples_rejects(args):
    rejects("create_samples", args)


def test_create_samples_hostile():
    hostile_stays_literal("create_samples", {"collection_id": 1, "samples": [{"smiles": HOSTILE}]})
    hostile_stays_literal("create_samples", {"collection_id": 1, "samples": [{"smiles": "C", "fields": {"name": HOSTILE}}]})


def test_create_reaction_renders():
    source = check("create_reaction", {"collection_id": 2, "fields": {"name": "r"}, "materials": [
        {"role": "starting_materials", "sample_id": 7, "amount": {"value": 1, "unit": "g"}, "reference": True},
        {"role": "products", "smiles": "CC"}]})
    assert "collection.new_reaction()" in source and "reaction.save()" in source
    assert "ext_records.set_reaction_fields(reaction, {'name': 'r'})" in source
    assert source.index("add_materials") < source.index("reaction.save()")
    assert "set_reaction_fields" not in check("create_reaction", {"collection_id": 2})


@pytest.mark.parametrize("args", [
    {}, {"collection_id": 1, "fields": {}}, {"collection_id": 1, "fields": {"nope": 1}},
    {"collection_id": 1, "materials": [{"role": "starting_materials"}]},                    # no sample
    {"collection_id": 1, "materials": [{"role": "bogus", "sample_id": 1}]},
    {"collection_id": 1, "materials": [{"role": "reactants", "sample_id": 1, "smiles": "C"}]},
    {"collection_id": 1, "materials": [{"sample_id": 1}]},
])
def test_create_reaction_rejects(args):
    rejects("create_reaction", args)


def test_create_reaction_hostile():
    hostile_stays_literal("create_reaction", {"collection_id": 1, "fields": {"name": HOSTILE}})


def test_edit_reaction_materials_add_and_update():
    add = check("edit_reaction_materials", {"reaction_id": 3, "action": "add", "collection_id": 2, "materials": [
        {"role": "reactants", "solvent": "x"}]})
    assert "instance.get_collection_by_id(2)" in add and "add_materials" in add
    assert "collection = None" in check("edit_reaction_materials", {
        "reaction_id": 3, "action": "add", "materials": [{"role": "reactants", "sample_id": 5, "link": True}]})
    update = check("edit_reaction_materials", {"reaction_id": 3, "action": "update", "updates": [
        {"sample_id": 5, "amount": {"value": 2, "unit": "mol"}, "equivalent": 1.5}]})
    assert "ext_records.update_materials(reaction" in update and "reaction.save()" in update


@pytest.mark.parametrize("args", [
    {"reaction_id": 1, "action": "add"}, {"reaction_id": 1, "action": "update"},
    {"reaction_id": 1, "action": "add", "materials": [{"role": "reactants", "sample_id": 1}], "updates": [{"sample_id": 1}]},
    {"reaction_id": 1, "action": "update", "updates": [{"sample_id": 1}], "materials": [{"role": "reactants", "sample_id": 1}]},
    {"reaction_id": 1, "action": "update", "updates": [{"sample_id": 1}], "collection_id": 1},
    {"reaction_id": 1, "action": "delete"}, {"action": "add", "materials": []},
    {"reaction_id": 1, "action": "update", "updates": [{"amount": {"value": 1, "unit": "g"}}]},
])
def test_edit_reaction_materials_rejects(args):
    rejects("edit_reaction_materials", args)


def test_list_solvents_and_locate():
    assert "ext_records.list_solvents(instance)" in check("list_solvents", {})
    rejects("list_solvents", {"x": 1})
    source = check("locate_record", {"type": "sample", "id": 3, "measurements": True, "hierarchy": False})
    assert "with_measurements=True, hierarchy=False" in source
    assert "with_measurements" not in check("locate_record", {"type": "reaction", "id": 3})
    assert "'wrk'" in check("locate_record", {"type": "generic", "id": 3, "generic_name": "wrk"})
    rejects("locate_record", {"type": "generic", "id": 3})
    rejects("locate_record", {"type": "vessel", "id": 3})
    rejects("locate_record", {"type": "sample"})


def test_locate_record_outside_own_collections_is_a_key_error():
    """A record whose collection is not the user's own once failed with a bare IndexError."""
    from types import SimpleNamespace

    from chemotion_api.mcp.data import ext_records

    def not_own(record):
        raise IndexError("list index out of range")
    instance = SimpleNamespace(get_collection_of_element=not_own)
    with pytest.raises(KeyError, match="none of your own collections"):
        ext_records.locate_record(instance, SimpleNamespace(element_type="sample", id=5))


def test_reference_only_for_starting_materials_and_reactants():
    """A product made the reference once cleared the reaction's real reference."""
    from chemotion_api.mcp.data import ext_records
    with pytest.raises(ValueError, match="Only a starting material or reactant"):
        ext_records.update_materials(_FakeReaction(), [{"sample_id": 2, "reference": True}])


class _FakeReaction:
    id = 1
    starting_materials = [type("S", (), {"id": 1, "properties": {}})()]
    reactants: list = []
    products = [type("S", (), {"id": 2, "properties": {}})()]
    solvents: list = []
    purification_solvents: list = []
