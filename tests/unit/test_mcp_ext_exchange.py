"""Offline tests of the extended exchange tools (M8.3): import, export, images, files, sharing."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mcp_m3_helpers import HOSTILE, check, hostile_stays_literal, rejects  # noqa: E402

from chemotion_api.collection import ImportResult  # noqa: E402
from chemotion_api.mcp import catalog  # noqa: E402
from chemotion_api.mcp.data import ext_exchange  # noqa: E402
from chemotion_api.mcp.tools import ext_exchange as tools  # noqa: E402


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


def test_tools_are_extended_m83():
    assert {t.name: t.effect for t in tools.TOOLS} == {
        "import_samples": "write", "export_records": "read", "transfer_collection_zip": "write",
        "get_structure_image": "read", "download_file": "read", "share_collection": "destructive"}
    assert all(t.extended and t.work_package == "M8.3" for t in tools.TOOLS)
    catalog.build_registry(tools.TOOLS)


def test_import_samples():
    source = check("import_samples", {"collection_id": 3, "path": "/tmp/a.sdf", "timeout": 60})
    assert "collection.import_samples('/tmp/a.sdf', as_chemicals=False, wait=True, timeout=60)" in source
    assert "wait=False" in check("import_samples", {"collection_id": 3, "path": "a.csv", "wait": False})
    rejects("import_samples", {"collection_id": 3})
    rejects("import_samples", {"path": "a.sdf"})
    rejects("import_samples", {"collection_id": 3, "path": ""})
    hostile_stays_literal("import_samples", {"collection_id": 3, "path": HOSTILE})


def test_export_records():
    args = {"action": "elements", "collection_id": 3, "records": [{"type": "sample", "id": 1}], "path": "o.xlsx"}
    source = check("export_records", args | {"file_format": "sdf", "columns": {"sample": ["name"]}})
    assert "export_elements(target, *records, file_format='sdf', columns={'sample': ['name']})" in source
    assert "free_path('o.xlsx', False)" in source
    smiles = check("export_records", {**args, "action": "reaction_smiles", "notation": "SM.R>>P",
                                      "records": [{"type": "reaction", "id": 2}]})
    assert "export_reaction_smiles(target, *records, notation='SM.R>>P')" in smiles
    rejects("export_records", args | {"overwrite": True})                      # needs confirm
    assert "free_path('o.xlsx', True)" in check("export_records", args | {"overwrite": True, "confirm": True})
    rejects("export_records", args | {"records": [{"type": "research_plan", "id": 1}]})
    rejects("export_records", args | {"notation": "x"})
    rejects("export_records", args | {"file_format": "pdf"})
    hostile_stays_literal("export_records", args | {"path": HOSTILE})


def test_transfer_collection_zip():
    export = check("transfer_collection_zip", {"action": "export", "collection_id": 3, "path": "c.zip"})
    assert "collection.export_zip(target, timeout=900)" in export and "find_own(root, id=3)" in export
    imported = check("transfer_collection_zip", {"action": "import", "path": "c.zip"})
    assert "instance.import_zip('c.zip')" in imported and "export_zip" not in imported
    rejects("transfer_collection_zip", {"action": "export", "path": "c.zip"})
    rejects("transfer_collection_zip", {"action": "import", "path": "c.zip", "collection_id": 3})
    rejects("transfer_collection_zip", {"action": "copy", "path": "c.zip"})


def test_get_structure_image():
    source = check("get_structure_image", {"kind": "reaction_scheme", "id": 2, "products_only": True})
    assert "structure_svg(instance, 'reaction_scheme', 2, products_only=True)" in source
    assert "deliver_svg(svg, None, False)" in source
    assert "deliver_svg(svg, 'o.svg', True)" in check("get_structure_image", {
        "kind": "sample", "id": 2, "path": "o.svg", "overwrite": True, "confirm": True})
    rejects("get_structure_image", {"kind": "sample", "id": 2, "path": "o.svg", "overwrite": True})
    rejects("get_structure_image", {"kind": "molecule", "id": 2})
    rejects("get_structure_image", {"kind": "sample"})


def test_download_file():
    source = check("download_file", {"type": "sample", "id": 2, "attachment_id": 9, "directory": "out"})
    assert "find_file(record, 9, None, None)" in source and "download(attachment, 'out', False)" in source
    both = check("download_file", {"type": "reaction", "id": 2, "attachment_id": 9, "directory": "out",
                                   "analysis_id": 4, "dataset_id": 5})
    assert "find_file(record, 9, 4, 5)" in both
    rejects("download_file", {"type": "sample", "id": 2, "attachment_id": 9, "directory": "out", "analysis_id": 4})
    rejects("download_file", {"type": "generic", "id": 2, "attachment_id": 9, "directory": "out"})
    rejects("download_file", {"type": "sample", "id": 2, "attachment_id": 9})
    rejects("download_file", {"type": "sample", "id": 2, "attachment_id": 9, "directory": "o", "overwrite": True})
    hostile_stays_literal("download_file", {"type": "sample", "id": 2, "attachment_id": 9, "directory": HOSTILE})


def test_share_collection_list_and_share():
    listing = check("share_collection", {"action": "list", "collection_id": 3})
    assert listing.splitlines()[0].endswith("share_collection (read)") and "get_shares()" in listing
    args = {"action": "share", "collection_id": 3, "targets": [{"person": "Ada Lovelace"}, {"group_id": 2}],
            "permission": "EditElements", "detail_level": 4}
    source = check("share_collection", args)
    assert source.splitlines()[0].endswith("share_collection (write)")
    assert "resolve_targets(instance, [{'person': 'Ada Lovelace'}, {'group_id': 2}])" in source
    assert "collection.share(ext_exchange.permission('EditElements'), *users, detail_level=4, " \
           "apply_to_subcollections=False)" in source
    for drop in ("targets", "permission", "detail_level"):
        rejects("share_collection", {k: v for k, v in args.items() if k != drop})
    rejects("share_collection", args | {"permission": "Admin"})
    rejects("share_collection", args | {"detail_level": 11})
    rejects("share_collection", args | {"targets": [{"person": "a", "group_id": 1}]})
    hostile_stays_literal("share_collection", args | {"targets": [{"person": HOSTILE}]})


def test_share_collection_update():
    source = check("share_collection", {"action": "update", "collection_id": 3, "share_id": 8, "detail_level": 2})
    assert "collection.update_share(8, permission_level=None, detail_level=2" in source
    assert "ext_exchange.permission('ManageShares')" in check(
        "share_collection", {"action": "update", "collection_id": 3, "share_id": 8, "permission": "ManageShares"})
    rejects("share_collection", {"action": "update", "collection_id": 3, "share_id": 8})
    rejects("share_collection", {"action": "update", "collection_id": 3, "detail_level": 2})


def test_share_collection_destructive_actions_need_confirm():
    unshare = {"action": "unshare", "collection_id": 3, "targets": [{"person": "Ada Lovelace"}]}
    rejects("share_collection", unshare)
    rejects("share_collection", unshare | {"confirm": False})
    source = check("share_collection", unshare | {"confirm": True})
    assert source.splitlines()[0].endswith("share_collection (destructive)")
    assert source.splitlines()[1].startswith("# Effect: revokes the shares of collection 3")
    assert "collection.unshare(*users)" in source
    everyone = check("share_collection", {"action": "unshare", "collection_id": 3, "all": True, "confirm": True})
    assert "collection.unshare(all=True)" in everyone and "everyone" in everyone
    rejects("share_collection", {"action": "unshare", "collection_id": 3, "confirm": True})            # nobody named
    rejects("share_collection", unshare | {"all": True, "confirm": True})
    rejects("share_collection", {"action": "take_ownership", "collection_id": 3})
    owned = check("share_collection", {"action": "take_ownership", "collection_id": 3, "confirm": True})
    assert "# Effect: makes you the owner of collection 3" in owned and "collection.take_ownership()" in owned


def test_helpers(tmp_path):
    path = tmp_path / "a.txt"
    assert ext_exchange.free_path(str(path)) == str(path)
    path.write_text("x")
    with pytest.raises(FileExistsError):
        ext_exchange.free_path(str(path))
    assert ext_exchange.free_path(str(path), True) == str(path)
    with pytest.raises(NotADirectoryError):
        ext_exchange.free_path(str(tmp_path / "no" / "a.txt"))
    assert ext_exchange.written(str(path)) == {"path": str(path), "bytes": 1}
    assert ext_exchange.written(None) == {"path": None, "bytes": 0}
    assert ext_exchange.deliver_svg("<svg/>") == {"svg": "<svg/>"}
    assert ext_exchange.deliver_svg("<svg/>", str(tmp_path / "b.svg"))["bytes"] == 6
    assert ext_exchange.import_result(ImportResult("success", "ok"))["ok"] is True
    assert ext_exchange.import_result(None)["level"] is None
    assert ext_exchange.permission("PassOwnership").value == 5


def test_download_checks_the_name_save_file_writes(tmp_path):
    """The overwrite check once looked at ' data.csv' while save_file wrote (and overwrote) 'data.csv'."""
    (tmp_path / "data.csv").write_text("keep")

    class Stored(dict):
        def save_file(self, directory):
            raise AssertionError("the existing file was overwritten")
    with pytest.raises(FileExistsError):
        ext_exchange.download(Stored(id=1, filename=" data.csv"), str(tmp_path))
    assert (tmp_path / "data.csv").read_text() == "keep"
