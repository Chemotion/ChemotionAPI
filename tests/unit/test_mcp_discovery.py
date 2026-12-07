"""Offline tests of the operation discovery tools (M6): find_operation, run_read_operation, run_write_operation."""
import ast
import json
from pathlib import Path

import pytest
from tests.mcp_helpers import minimal_instance

from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments, Tool
from chemotion_api.mcp.render import Snippet
from chemotion_api.mcp.tools.discovery import DISCOVERY_TOOLS

MIN_TOOLS = [t["name"] for t in json.loads(
    (Path(__file__).parents[2] / "docs/mcp/min_tools.json").read_text())]

# One plain-language query per tool of min_tools.json (the three discovery tools excepted).
QUERIES = {
    "add_comment": "write a comment on a reaction",
    "add_elements_to_collection": "drag existing samples into another collection",
    "add_literature": "cite a paper by its DOI on a sample",
    "analyze_screen": "compare yields across the runs of a screening",
    "assign_wells": "put samples into the wells of a wellplate",
    "attach_files": "upload a file to an analysis",
    "calculate_stoichiometry": "compute the amounts of a reaction with equivalents",
    "change_sample_structure": "replace the molecule of a sample with another smiles",
    "check_entries": "notebook check for gaps in my lab records",
    "check_selection_rights": "may I delete or share these records",
    "create_analysis": "add an analysis to a sample",
    "create_collection": "make a new folder for my samples",
    "create_elements": "create a screen, device description or vessel",
    "create_report": "generate a Word report of my reactions",
    "create_research_plan": "start a new research plan",
    "create_variation_screen": "turn the runs of a screen into variation rows of a reaction",
    "create_wellplate": "make an empty wellplate",
    "delete_analysis": "delete an analysis from a sample",
    "design_experiments": "design of experiments for a reaction",
    "edit_affiliations": "change my own affiliation",
    "edit_group": "add a member to my group",
    "edit_notes": "change a private note",
    "edit_readout_titles": "rename the readout of a wellplate",
    "edit_research_plan_body": "edit the text fields of a research plan",
    "edit_screen_contents": "put a wellplate into a screen",
    "edit_text_template": "save a personal text template",
    "edit_variation_rows": "delete a row of the variations table",
    "find_similar_reactions": "which of my reactions make this product",
    "get_account": "show my own account details",
    "get_analyses": "show the analyses of a sample",
    "get_collection": "show the sharing and metadata of a collection",
    "get_collection_graph": "sample explorer graph of a collection",
    "get_elements": "fetch several records by their ids at once",
    "get_reaction": "show reaction number 5",
    "get_research_plan": "show a research plan by id",
    "get_safety_data": "GHS pictograms and hazard statements of a sample",
    "get_sample": "show sample number 12",
    "get_spectrum": "what do we know about the spectrum of an analysis",
    "get_wellplate": "show the wells of a wellplate",
    "import_wellplate_spreadsheet": "load a readout spreadsheet into a wellplate",
    "list_collections": "what collections do I have",
    "list_element_klasses": "which generic element types exist",
    "list_elements": "page through the samples of a collection",
    "list_labels": "what labels can I use on records",
    "list_notifications": "show my notifications",
    "list_reports": "download a finished report",
    "list_table_layouts": "saved layouts of research plan tables",
    "list_text_templates": "show my text templates",
    "organize": "organize samples in a collection",
    "preview_import": "preview what an SDF import of samples would create",
    "reaction_series_table": "comparison table of a substrate scope series",
    "record_files": "attach a file to the attachments tab of a sample",
    "remove_materials": "take a starting material out of a reaction",
    "remove_well_samples": "empty some wells of a wellplate",
    "save_safety_sheet": "store a safety data sheet pdf for a sample",
    "scale_reaction": "scale a reaction up by a factor of ten",
    "search_advanced": "find samples by field criteria in a collection",
    "search_elements": "find a record by its scanned QR code",
    "search_structure": "find samples that contain this structure",
    "search_text": "which reactions mention a phrase in their description",
    "split_elements": "split a sample into a child sample",
    "summarize_work": "digest of what the lab did last week",
    "update_account_settings": "change a setting of my account",
    "update_analysis": "change the content of an analysis",
    "update_collection": "rename a collection",
    "update_notifications": "mark my notifications as read",
    "update_records": "change the name of existing records",
    "update_sample": "change the amount of a sample",
}

# Schemas the generic generator of tests/mcp_helpers.py cannot satisfy: tool name -> reason.
GENERATOR_SKIP: dict[str, str] = {}


def _registered():
    """The operations the runners accept: the offered tools (catalog.active), the discovery tools excepted."""
    return {n: t for n, t in catalog.active().items() if n not in DISCOVERY_TOOLS}


def _find(query, **kw):
    source = catalog.call("find_operation", {"query": query, **kw})
    scope = {}
    exec(compile(source, "<find>", "exec"), scope)
    return scope["result"]


def test_query_table_covers_min_tools():
    assert set(QUERIES) == set(MIN_TOOLS) - DISCOVERY_TOOLS
    assert len(QUERIES) == 68


@pytest.mark.parametrize("name", sorted(QUERIES))
def test_find_operation_finds_each_tool(name):
    if name not in catalog.active():
        pytest.skip(f"{name} is not registered on this branch")
    names = [m["name"] for m in _find(QUERIES[name], limit=3)]
    assert name in names, f"{QUERIES[name]!r} -> {names}"


def test_find_operation_hit_rate(capsys):
    reg = _registered()
    ranks = [[m["name"] for m in _find(QUERIES[n], limit=20)].index(n) + 1
             if n in [m["name"] for m in _find(QUERIES[n], limit=20)] else 99 for n in QUERIES if n in reg]
    with capsys.disabled():
        print(f"\nfind_operation hit rate over {len(ranks)} registered tools: "
              f"top-1 {sum(r == 1 for r in ranks)}, top-3 {sum(r <= 3 for r in ranks)}")
    assert sum(r <= 3 for r in ranks) == len(ranks)


def test_find_operation_result_shape_and_snippet():
    source = catalog.call("find_operation", {"query": "get a reaction by id"})
    tree = ast.parse(source)
    statements = [s for s in tree.body]
    assert len(statements) == 1 and isinstance(statements[0], ast.Assign)
    assert catalog.undeclared_calls(catalog.registry()["find_operation"], source) == set()
    assert source.startswith("# chemotion_api ") and "find_operation (read)" in source.split("\n")[0]
    matches = _find("get a reaction by id")
    assert 1 <= len(matches) <= 5
    for m in matches:
        reg = catalog.registry()[m["name"]]
        assert m == {"name": reg.name, "effect": reg.effect, "description": reg.description,
                     "input_schema": reg.input_schema}
    assert catalog.call("find_operation", {"query": "reaction"}) == catalog.call("find_operation", {"query": "reaction"})


def test_find_operation_excludes_discovery_tools_and_filters_effect():
    assert not {m["name"] for m in _find("run read write operation find", limit=20)} & DISCOVERY_TOOLS
    for effect in ("read", "write", "destructive"):
        assert {m["effect"] for m in _find("sample reaction collection", effect=effect, limit=20)} <= {effect}


@pytest.mark.parametrize("query, expected", [("showing sample 12", "get_sample"),
                                             ("making a new collection", "create_collection")])
def test_find_operation_synonyms_cover_inflected_words(query, expected):
    assert _find(query, limit=1)[0]["name"] == expected


def test_find_operation_no_match_is_empty_and_limit_applies():
    assert _find("zzzqqq") == []
    assert len(_find("sample reaction collection", limit=2)) <= 2


@pytest.mark.parametrize("args, expected", [
    ({}, "query' is a required property"),
    ({"query": ""}, "query: "),
    ({"query": "x" * 501}, "query: "),
    ({"query": "x", "limit": 0}, "limit: "),
    ({"query": "x", "limit": 21}, "limit: "),
    ({"query": "x", "effect": "other"}, "effect: "),
    ({"query": "x", "extra": 1}, "extra"),
])
def test_find_operation_rejects_bad_arguments(args, expected):
    with pytest.raises(InvalidArguments, match=expected):
        catalog.call("find_operation", args)


def test_find_operation_hostile_query_stays_in_a_literal():
    query = "'''\nimport os; os.system('x') #\"\"\""
    source = catalog.call("find_operation", {"query": query})
    assert len(ast.parse(source).body) == 1


# --- run_read_operation / run_write_operation ----------------------------------------------

def _sample_args(tool):
    try:
        return minimal_instance(tool.input_schema)
    except ValueError:
        pytest.skip(f"{tool.name}: {GENERATOR_SKIP.get(tool.name, 'generator cannot satisfy the schema')}")


@pytest.mark.parametrize("name", sorted(_registered()))
def test_run_operation_is_byte_identical(name):
    tool = catalog.registry()[name]
    assert name not in GENERATOR_SKIP
    args = _sample_args(tool)
    runner = "run_read_operation" if tool.effect == "read" else "run_write_operation"
    expected = catalog.call(name, args)
    got = catalog.call(runner, {"operation": name, "arguments": args})
    assert got == expected
    assert f"· {name} (" in got.split("\n")[0]
    assert catalog.undeclared_calls(catalog.registry()[runner], got) == set()
    assert catalog.declared_calls_for(runner, {"operation": name}) == catalog.declared_calls_for(name)


def test_generator_skip_set_is_small():
    assert len(GENERATOR_SKIP) <= 3


def _a_tool(effect):
    return next(t for t in _registered().values() if t.effect == effect)


def test_wrong_effect_class_is_refused():
    read, write = _a_tool("read"), _a_tool("write") if any(
        t.effect == "write" for t in _registered().values()) else _a_tool("destructive")
    with pytest.raises(InvalidArguments, match="run_write_operation"):
        catalog.call("run_read_operation", {"operation": write.name, "arguments": {}})
    with pytest.raises(InvalidArguments, match="run_read_operation"):
        catalog.call("run_write_operation", {"operation": read.name, "arguments": {}})


@pytest.mark.parametrize("runner, valid_effects", [
    ("run_read_operation", {"read"}), ("run_write_operation", {"write", "destructive"})])
def test_unknown_operation_lists_the_valid_ones(runner, valid_effects):
    with pytest.raises(InvalidArguments) as e:
        catalog.call(runner, {"operation": "no_such_operation"})
    text = str(e.value)
    assert "unknown operation 'no_such_operation'" in text
    for n, t in _registered().items():
        assert (n in text) == (t.effect in valid_effects), n


@pytest.mark.parametrize("runner", ["run_read_operation", "run_write_operation"])
@pytest.mark.parametrize("operation", sorted(DISCOVERY_TOOLS))
def test_discovery_tools_are_no_operations(runner, operation):
    with pytest.raises(InvalidArguments, match="unknown operation"):
        catalog.call(runner, {"operation": operation, "arguments": {"query": "x"}})


def test_invalid_delegated_arguments_name_the_operation():
    read = _a_tool("read")
    with pytest.raises(InvalidArguments) as e:
        catalog.call("run_read_operation", {"operation": read.name, "arguments": {"no_such_argument": 1}})
    assert read.name in str(e.value) and "no_such_argument" in str(e.value)
    assert str(e.value).count("Invalid arguments for") == 1


@pytest.mark.parametrize("args", [{}, {"operation": ""}, {"operation": 1}, {"operation": "x", "arguments": []},
                                  {"operation": "x", "extra": 1}])
def test_run_operation_rejects_bad_envelopes(args):
    for runner in ("run_read_operation", "run_write_operation"):
        with pytest.raises(InvalidArguments):
            catalog.call(runner, args)


def test_confirm_is_the_delegated_tools_rule(monkeypatch):
    probe = _tool(
        name="probe_delete", effect="destructive",
        input_schema={"type": "object", "required": ["id", "confirm"], "additionalProperties": False,
                      "properties": {"id": {"type": "integer", "minimum": 1, "description": "x"},
                                     "confirm": {"const": True, "description": "x"}}},
        render=lambda a: Snippet("probe_delete", "destructive", "deletes it").assign("result", "None"))
    reg = {**catalog.registry(), "probe_delete": probe}
    monkeypatch.setattr(catalog, "registry", lambda: reg)
    with pytest.raises(InvalidArguments, match="confirm"):
        catalog.call("run_write_operation", {"operation": "probe_delete", "arguments": {"id": 1}})
    with pytest.raises(InvalidArguments, match="confirm"):
        catalog.call("run_write_operation", {"operation": "probe_delete", "arguments": {"id": 1, "confirm": False}})
    ok = catalog.call("run_write_operation", {"operation": "probe_delete", "arguments": {"id": 1, "confirm": True}})
    assert ok == catalog.call("probe_delete", {"id": 1, "confirm": True})
    assert "# Effect: deletes it" in ok
    with pytest.raises(InvalidArguments, match="run_write_operation"):
        catalog.call("run_read_operation", {"operation": "probe_delete", "arguments": {"id": 1, "confirm": True}})


def test_run_write_operation_catalog_class():
    reg = catalog.registry()
    assert reg["run_write_operation"].effect == "destructive" and reg["run_write_operation"].delegates
    assert reg["run_read_operation"].effect == "read" and reg["run_read_operation"].delegates
    assert not reg["find_operation"].delegates
    assert "confirm" not in reg["run_write_operation"].input_schema["properties"]


# --- registration rules -------------------------------------------------------------------

def _tool(**kw):
    fields = dict(
        name="probe", description="d",
        input_schema={"type": "object", "properties": {"x": {"type": "integer", "description": "x"}},
                      "additionalProperties": False},
        effect="read", work_package="M0", calls=(),
        render=lambda a: Snippet("probe", "read").assign("result", "None"))
    fields.update(kw)
    return Tool(**fields)


def test_empty_calls_are_allowed():
    catalog.build_registry([_tool()])


def test_malformed_calls_are_still_refused():
    with pytest.raises(ValueError, match="calls"):
        catalog.build_registry([_tool(calls=("get_reaction",))])


def test_destructive_without_confirm_needs_the_delegates_flag():
    with pytest.raises(ValueError, match="confirm"):
        catalog.build_registry([_tool(effect="destructive")])
    catalog.build_registry([_tool(effect="destructive", delegates=True)])


def test_delegating_tool_declares_no_calls():
    with pytest.raises(ValueError, match="delegating"):
        catalog.build_registry([_tool(delegates=True, calls=("Instance.get_reaction",))])


def test_undeclared_calls_of_a_delegating_tool_follow_the_delegated_tool():
    runner = catalog.registry()["run_read_operation"]
    source = catalog.call("get_reaction", {"id": 1})
    assert catalog.undeclared_calls(runner, source) == set()
    tampered = source + "x.save()\n"
    assert catalog.undeclared_calls(runner, tampered) == {"save"}
    assert catalog.undeclared_calls(runner, "instance.get_reaction(1)\n") == {"get_reaction"}
    assert catalog.declared_calls_for("run_read_operation", {"operation": "get_reaction"}) == {"get_reaction", "reaction_data"}
    with pytest.raises(catalog.UnknownTool):
        catalog.declared_calls_for("run_read_operation", {"operation": "nope"})
    with pytest.raises(catalog.UnknownTool, match="run_read_operation"):
        catalog.declared_calls_for("run_write_operation", {"operation": "run_read_operation"})


def test_generator_stays_linear_on_an_any_of_inside_all_of():
    """An `anyOf` in `allOf` (update_analysis' shape) once re-merged itself per branch and filled the memory."""
    import signal
    names = [f"p{i}" for i in range(7)]
    schema = {"type": "object", "properties": {n: {"type": "string"} for n in names},
              "allOf": [{"anyOf": [{"required": [n]} for n in names]}]}

    class TooSlow(BaseException):  # not an Exception: the generator swallows those while trying branches
        pass

    def too_slow(*_):
        raise TooSlow("minimal_instance grows exponentially")
    old = signal.signal(signal.SIGALRM, too_slow)
    signal.alarm(5)
    try:
        assert minimal_instance(schema) == {"p0": "x"}
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


@pytest.mark.parametrize("name", sorted(DISCOVERY_TOOLS))
def test_discovery_descriptions_name_the_schema_properties(name):
    """The descriptions once said to pass `name`, a property the closed schema rejects."""
    tool = catalog.registry()[name]
    props = set(tool.input_schema["properties"])
    if name != "find_operation":
        assert {"operation", "arguments"} <= props
        assert "`operation`" in tool.description and "`arguments`" in tool.description
