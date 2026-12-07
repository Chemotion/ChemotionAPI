"""Offline tests of the variation tools (M3.5)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mcp_m3_helpers import HOSTILE, check, hostile_stays_literal, rejects  # noqa: E402

from chemotion_api.mcp import catalog  # noqa: E402
from chemotion_api.mcp.data import variations as data  # noqa: E402

NAMES = ["design_experiments", "create_variation_screen", "edit_variation_rows", "analyze_screen",
         "reaction_series_table"]
FACTORS = [{"factor": "temperature", "values": [25, 60]},
           {"factor": "equivalent", "sample_id": 2, "values": [1.0, 1.5]},
           {"factor": "quantity", "sample_id": 3, "unit": "g", "values": [0.5]}, {"factor": "notes", "values": ["a"]}]


def test_registered():
    reg = catalog.registry()
    assert [reg[n].effect for n in NAMES] == ["read", "write", "destructive", "read", "read"]
    assert all(reg[n].work_package == "M3.5" for n in NAMES)


def test_renders():
    src = check("design_experiments", {"reaction_id": 1, "factors": FACTORS, "design": "one_factor_at_a_time",
                                       "max_runs": 20})
    assert "'one_factor_at_a_time'" in src and "design_result" in src
    check("design_experiments", {"reaction_id": 1, "factors": FACTORS[:1]})
    check("create_variation_screen", {"reaction_id": 1, "runs": [
        {"temperature": 25, "duration": 3600, "notes": "x", "equivalent": {"2": 1.5},
         "quantity": {"3": {"value": 80, "unit": "yield"}}, "run": 1, "label": "l"}]})
    check("analyze_screen", {"reaction_id": 1})
    assert "variations.analyze(reaction, 5)" in check("analyze_screen", {"reaction_id": 1, "product_id": 5})
    assert "[instance.get_reaction(i) for i in [1, 2]]" in check("reaction_series_table", {"reaction_ids": [1, 2]})


def test_edit_rows_confirm_only_for_deletes():
    sets = {"reaction_id": 1, "edits": [{"row_id": 2, "action": "set", "temperature": 80}]}
    src = check("edit_variation_rows", sets)
    assert src.splitlines()[0].endswith("(write)")
    deletes = {"reaction_id": 1, "edits": [{"row_id": 2, "action": "set"}, {"row_id": 3, "action": "delete"}]}
    rejects("edit_variation_rows", deletes)
    rejects("edit_variation_rows", deletes | {"confirm": False})
    src = check("edit_variation_rows", deletes | {"confirm": True})
    assert src.splitlines()[0].endswith("(destructive)") and "# Effect: deletes rows 3 of the variations of reaction 1" in src


@pytest.mark.parametrize("name, args", [
    ("design_experiments", {"reaction_id": 1}),
    ("design_experiments", {"reaction_id": 1, "factors": []}),
    ("design_experiments", {"reaction_id": 1, "factors": [{"factor": "temperature", "values": [1]}] * 7}),
    ("design_experiments", {"reaction_id": 1, "factors": [{"factor": "pressure", "values": [1]}]}),
    ("design_experiments", {"reaction_id": 1, "factors": [{"factor": "equivalent", "values": [1]}]}),
    ("design_experiments", {"reaction_id": 1, "factors": [{"factor": "quantity", "sample_id": 1, "values": [1]}]}),
    ("design_experiments", {"reaction_id": 1, "factors": FACTORS[:1], "design": "random"}),
    ("design_experiments", {"reaction_id": 1, "factors": FACTORS[:1], "max_runs": 201}),
    ("create_variation_screen", {"reaction_id": 1, "runs": []}),
    ("create_variation_screen", {"reaction_id": 1, "runs": [{}] * 201}),
    ("create_variation_screen", {"reaction_id": 1, "runs": [{"equivalent": {"abc": 1}}]}),
    ("create_variation_screen", {"reaction_id": 1, "runs": [{"quantity": {"3": {"value": 1, "unit": "mg"}}}]}),
    ("create_variation_screen", {"reaction_id": 1, "runs": [{"pressure": 1}]}),
    ("edit_variation_rows", {"reaction_id": 1, "edits": [{"row_id": 1, "action": "drop"}]}),
    ("edit_variation_rows", {"reaction_id": 1, "edits": []}),
    ("analyze_screen", {}),
    ("reaction_series_table", {"reaction_ids": []}),
    ("reaction_series_table", {"reaction_ids": [1, 1]}),
])
def test_rejects(name, args):
    rejects(name, args)


def test_hostile_strings():
    hostile_stays_literal("design_experiments", {"reaction_id": 1, "factors": [{"factor": "notes", "values": [HOSTILE]}]})
    hostile_stays_literal("create_variation_screen", {"reaction_id": 1, "runs": [{"notes": HOSTILE}]})
    hostile_stays_literal("edit_variation_rows", {"reaction_id": 1, "edits": [{"row_id": 1, "action": "set",
                                                                              "notes": HOSTILE}]})


def test_result_helpers():
    from types import SimpleNamespace
    reaction = SimpleNamespace(id=4, variations=[1, 2, 3])
    assert data.design_result(reaction, [{"run": 1}], "full_factorial") == {   # type: ignore[arg-type]
        "reaction_id": 4, "design": "full_factorial", "count": 1, "runs": [{"run": 1}]}
    assert data.screen_result(reaction, [3]) == {"reaction_id": 4, "row_ids": [3], "rows_total": 3}   # type: ignore[arg-type]
    assert data.edit_result(reaction, {"updated": [1], "deleted": []})["rows_total"] == 3             # type: ignore[arg-type]
