"""Offline tests of the research plan tools (M3.3) and the body additions of ResearchPlan (G10)."""
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mcp_m3_helpers import HOSTILE, check, hostile_stays_literal, rejects  # noqa: E402
from test_sample_properties import SEGMENTS, SESSION, _sample  # noqa: E402

from chemotion_api.elements.research_plan import ResearchPlan  # noqa: E402
from chemotion_api.mcp import catalog  # noqa: E402
from chemotion_api.mcp.data import research_plans as data  # noqa: E402


def _plan(body=None):
    return ResearchPlan(SEGMENTS, SESSION, json_data={'id': 5, 'type': 'research_plan', 'name': 'rp',
                                                        'short_label': 'API-RP1', 'body': body or []})


def _plain_text(text):
    return {'id': 'x1', 'type': 'richtext', 'value': {'ops': [{'insert': text}]}}


def test_registered():
    reg = catalog.registry()
    assert [reg[n].effect for n in ("get_research_plan", "create_research_plan", "edit_research_plan_body",
                                    "list_table_layouts")] == ["read", "write", "write", "read"]


def test_renders():
    assert "get_research_plan(3)" in check("get_research_plan", {"id": 3})
    assert "research_plan_table_schemas()" in check("list_table_layouts", {})
    src = check("create_research_plan", {"collection_id": 2, "name": "P", "body": [
        {"type": "richtext", "text": "hi"}, {"type": "table", "columns": ["a"], "rows": [[1]]},
        {"type": "sample", "sample_id": 4}]})
    assert src.count("research_plans.add_entry") == 3 and src.rstrip().endswith("research_plans.written(plan)")
    for step in ({"op": "add_entry", "entry": {"type": "reaction", "reaction_id": 1}, "at_idx": 0},
                 {"op": "set_text", "index": 0, "text": "x"}, {"op": "remove", "index": 1},
                 {"op": "move", "from_index": 0, "to_index": 2},
                 {"op": "table_add_columns", "index": 0, "labels": ["A"]},
                 {"op": "table_remove_column", "index": 0, "column": "a"},
                 {"op": "table_add_row", "index": 0, "values": [1, "x", None]},
                 {"op": "table_set_entry", "index": 0, "row": 0, "column": "a", "value": 2.5},
                 {"op": "table_remove_row", "index": 0, "row": 0}):
        check("edit_research_plan_body", {"id": 1, "step": step})


@pytest.mark.parametrize("name, args", [
    ("get_research_plan", {}), ("list_table_layouts", {"x": 1}),
    ("create_research_plan", {"collection_id": 1}),
    ("create_research_plan", {"collection_id": 1, "name": ""}),
    ("create_research_plan", {"collection_id": 1, "name": "n", "body": [{"type": "video"}]}),
    ("create_research_plan", {"collection_id": 1, "name": "n", "body": [{"type": "image"}]}),
    ("edit_research_plan_body", {"id": 1}),
    ("edit_research_plan_body", {"id": 1, "step": {"op": "explode", "index": 0}}),
    ("edit_research_plan_body", {"id": 1, "step": {"op": "remove", "index": -1}}),
    ("edit_research_plan_body", {"id": 1, "step": {"op": "remove", "index": 0, "x": 1}}),
    ("edit_research_plan_body", {"id": 1, "step": {"op": "move", "from_index": 0}}),
])
def test_rejects(name, args):
    rejects(name, args)


def test_hostile_strings():
    hostile_stays_literal("create_research_plan", {"collection_id": 1, "name": HOSTILE})
    hostile_stays_literal("create_research_plan", {"collection_id": 1, "name": "n",
                                                    "body": [{"type": "richtext", "text": HOSTILE}]})
    hostile_stays_literal("edit_research_plan_body", {"id": 1, "step": {"op": "set_text", "index": 0, "text": HOSTILE}})
    hostile_stays_literal("edit_research_plan_body", {"id": 1, "step": {
        "op": "table_set_entry", "index": 0, "row": 0, "column": HOSTILE, "value": "v"}})


# --- G10: ResearchPlan and Table body methods ------------------------------------------------

def test_move_remove_and_set_text():
    plan = _plan([_plain_text('a'), _plain_text('b'), _plain_text('c')])
    plan.move_entry(0, 2)
    assert [data._text(e) for e in plan.body] == ['b', 'c', 'a']
    plan.set_richtext(1, 'C!')
    assert data._text(plan.body[1]) == 'C!'
    assert plan.remove_entry(0)['id'] == 'x1'
    assert len(plan.body) == 2
    with pytest.raises(IndexError):
        plan.move_entry(0, 5)
    with pytest.raises(IndexError):
        plan.remove_entry(9)


def test_set_richtext_refuses_a_table():
    plan = _plan()
    plan.add_table()
    with pytest.raises(ValueError, match='not richtext'):
        plan.set_richtext(0, 'x')


def test_add_sample_and_reaction_link_saved_records():
    plan = _plan([_plain_text('a')])
    sample = _sample(7)
    entry = plan.add_sample(sample, 0)
    assert plan.body[0] is entry and entry['type'] == 'sample' and entry['value'] is sample
    assert plan._reparse_body_element(entry)['value'] == {'sample_id': 7}
    with pytest.raises(ValueError, match='Save the sample'):
        plan.add_sample(_sample(None))
    reaction = SimpleNamespace(is_new=False, id=9)
    assert plan._reparse_body_element(plan.add_reaction(reaction))['value'] == {'reaction_id': 9}   # type: ignore[arg-type]
    with pytest.raises(ValueError, match='Save the reaction'):
        plan.add_reaction(SimpleNamespace(is_new=True, id=None))     # type: ignore[arg-type]


def test_table_remove_row_and_column():
    plan = _plan()
    table = plan.add_table()
    a, b = table.add_columns('A', 'B')
    table.add_row(1, 2).add_row(3, 4)
    table.remove_row(0)
    assert table.get_column(a) == [3]
    table.remove_column(a)
    assert [c['field'] for c in table['value']['columns']] == [b]
    assert table['value']['rows'] == [{b: 4}]
    with pytest.raises(KeyError):
        table.remove_column('zz')
    with pytest.raises(IndexError):
        table.remove_row(5)


# --- data helpers ---------------------------------------------------------------------------

def test_plan_data_and_steps():
    plan = _plan([_plain_text('hello')])
    plan.metadata = lambda: None                                     # type: ignore[method-assign]
    instance = SimpleNamespace()
    data.apply_step(instance, plan, {'op': 'add_entry', 'entry': {'type': 'table', 'columns': ['Name', 'Age'],
                                                                   'rows': [['X', 3]]}})
    data.apply_step(instance, plan, {'op': 'table_set_entry', 'index': 1, 'row': 0, 'column': 'Age', 'value': 4})
    data.apply_step(instance, plan, {'op': 'table_add_row', 'index': 1, 'values': ['Y', 5]})
    result = data.plan_data(plan)
    assert result['body'][0] == {'index': 0, 'id': 'x1', 'type': 'richtext', 'text': 'hello'}
    table = result['body'][1]
    assert table['columns'] == [{'id': 'a', 'label': 'Name'}, {'id': 'b', 'label': 'Age'}]
    assert table['rows'] == [{'a': 'X', 'b': 4}, {'a': 'Y', 'b': 5}]
    with pytest.raises(ValueError, match='not a table'):
        data.apply_step(instance, plan, {'op': 'table_add_row', 'index': 0, 'values': []})
    with pytest.raises(KeyError):
        data.apply_step(instance, plan, {'op': 'table_set_entry', 'index': 1, 'row': 0, 'column': 'Nope', 'value': 1})
    assert data.written(plan, step='x') == {'id': 5, 'short_label': 'API-RP1', 'name': 'rp', 'entries': 2, 'step': 'x'}
