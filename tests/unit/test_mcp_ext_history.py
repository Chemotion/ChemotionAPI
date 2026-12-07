"""Offline tests of the extended history and deletion tools (M8.3)."""
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mcp_m3_helpers import HOSTILE, check, hostile_stays_literal, rejects  # noqa: E402

from chemotion_api.mcp import catalog  # noqa: E402
from chemotion_api.mcp.data import ext_history  # noqa: E402
from chemotion_api.mcp.tools import ext_history as tools  # noqa: E402


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


def test_tools_are_extended_m83():
    assert {t.name: t.effect for t in tools.TOOLS} == {
        "record_history": "destructive", "delete_records": "destructive", "delete_collection": "destructive"}
    assert all(t.extended and t.work_package == "M8.3" for t in tools.TOOLS)
    catalog.build_registry(tools.TOOLS)


def test_history_list_needs_no_confirm():
    source = check("record_history", {"action": "list", "type": "sample", "id": 3, "limit": 5})
    assert source.splitlines()[0].endswith("record_history (read)") and "# Effect" not in source
    assert "record.versions()" in source and "ext_history.history(versions, 5)" in source
    assert "revert" not in source.replace("# ", "")


def test_history_revert_needs_confirm_and_names_effect():
    args = {"action": "revert", "type": "reaction", "id": 3, "version_id": 4}
    rejects("record_history", args)
    rejects("record_history", args | {"confirm": False})
    source = check("record_history", args | {"confirm": True, "fields": ["name"]})
    assert source.splitlines()[0].endswith("record_history (destructive)")
    assert source.splitlines()[1].startswith("# Effect: reverts fields name of version 4 of reaction 3")
    assert "version.revert(['name'])" in source
    assert "version.revert(None)" in check("record_history", args | {"confirm": True})


@pytest.mark.parametrize("args", [
    {"action": "revert", "type": "sample", "id": 1, "confirm": True},                       # no version
    {"action": "list", "type": "sample", "id": 1, "version_id": 2},
    {"action": "list", "type": "sample", "id": 1, "confirm": True},
    {"action": "list", "type": "generic", "id": 1}, {"action": "list", "type": "vessel", "id": 1},
    {"action": "list", "type": "sample", "id": 1, "limit": 0},
    {"action": "revert", "type": "sample", "id": 1, "version_id": 1, "confirm": True, "fields": []},
    {"action": "undo", "type": "sample", "id": 1},
])
def test_history_rejects(args):
    rejects("record_history", args)


def test_history_hostile_field():
    hostile_stays_literal("record_history", {"action": "revert", "type": "sample", "id": 1, "version_id": 1,
                                             "confirm": True, "fields": [HOSTILE]})


def test_delete_records():
    args = {"collection_id": 3, "records": [{"type": "sample", "id": 5}, {"type": "reaction", "id": 6}]}
    rejects("delete_records", args)
    rejects("delete_records", args | {"confirm": False})
    source = check("delete_records", args | {"confirm": True, "delete_subsamples": True})
    assert "# Effect: withdraws sample 5, reaction 6 from every collection you own" in source
    assert "delete_subsamples=True" in source and "collection.delete_elements(*records" in source
    rejects("delete_records", {"collection_id": 3, "records": [], "confirm": True})
    rejects("delete_records", {"collection_id": 3, "records": [{"type": "generic", "id": 1}], "confirm": True})


def test_delete_collection():
    rejects("delete_collection", {"id": 4})
    rejects("delete_collection", {"id": 4, "confirm": False})
    rejects("delete_collection", {"confirm": True})
    rejects("delete_collection", {"id": 4, "path": "/a", "confirm": True})
    source = check("delete_collection", {"id": 4, "confirm": True})
    assert "find_own(root, id=4, editable=True)" in source and "collection.delete()" in source
    assert source.index("collection.delete()") < source.index("root.save()")
    assert "path='/a/b'" in check("delete_collection", {"path": "/a/b", "confirm": True})
    hostile_stays_literal("delete_collection", {"path": HOSTILE, "confirm": True})


def test_version_helpers():
    field = SimpleNamespace(name="name", label="Name", old_value="a", new_value="b", current_value="b", is_revertible=True)
    change = SimpleNamespace(klass_name="Sample", db_id=1, name=["Sample Properties"], fields={"name": field})
    versions = [SimpleNamespace(id=2, time="t", user="u", changes=[change]),
                SimpleNamespace(id=1, time="s", user="u", changes=[])]
    data = ext_history.history(versions, 1)
    assert data["total"] == 2 and len(data["versions"]) == 1
    assert data["versions"][0]["changes"][0]["fields"][0] == {
        "name": "name", "label": "Name", "old_value": "a", "new_value": "b", "current_value": "b", "revertible": True}
    assert ext_history.find_version(versions, 1) is versions[1]
    with pytest.raises(LookupError, match="has: 2, 1"):
        ext_history.find_version(versions, 9)
    kept = [SimpleNamespace(element_type="sample", id=5, name="n", short_label="s")]
    deleted = [SimpleNamespace(element_type="sample", id=5), SimpleNamespace(element_type="sample", id=6)]
    result = ext_history.delete_result(SimpleNamespace(id=3), deleted, kept)
    assert result["deleted"] == [{"type": "sample", "id": 6}] and result["kept"][0]["id"] == 5


def test_find_version_refuses_fields_it_cannot_revert():
    """A revert once echoed every requested field although the ELN reverted only the known ones."""
    ok = SimpleNamespace(name="name", is_revertible=True)
    fixed = SimpleNamespace(name="inchikey", is_revertible=False)
    version = SimpleNamespace(id=3, changes=[SimpleNamespace(fields={"name": ok, "inchikey": fixed})])
    assert ext_history.find_version([version], 3, ["name"]) is version
    with pytest.raises(ValueError, match="cannot revert nmae, inchikey .*Nothing was reverted"):
        ext_history.find_version([version], 3, ["name", "nmae", "inchikey"])
