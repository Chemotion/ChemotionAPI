"""Offline tests of chemotion_api.mcp.catalog: registry rules, validation, rendering."""
import copy
import subprocess
import sys

import pytest

from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments, Tool, UnknownTool
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.reactions import TOOLS as REACTION_TOOLS


def _render(args):
    return Snippet("probe", "read").assign("result", f"instance.get_reaction({lit(args['id'])})")


def make_tool(**kw):
    fields = dict(
        name="probe", description="d",
        input_schema={"type": "object", "properties": {"id": {"type": "integer", "minimum": 1, "description": "x"}},
                      "required": ["id"], "additionalProperties": False},
        effect="read", work_package="M0", calls=("Instance.get_reaction",), render=_render)
    fields.update(kw)
    return Tool(**fields)


def test_registry_discovers_get_reaction():
    reg = catalog.registry()
    assert "get_reaction" in reg
    assert reg["get_reaction"].work_package == "M3.2"
    assert "Instance.get_reaction" in reg["get_reaction"].calls


def test_registry_rejects_duplicate_names():
    with pytest.raises(ValueError, match="duplicate"):
        catalog.build_registry([make_tool(), make_tool()])


def test_registry_rejects_open_schema():
    schema = copy.deepcopy(make_tool().input_schema)
    del schema["additionalProperties"]
    with pytest.raises(ValueError, match="additionalProperties"):
        catalog.build_registry([make_tool(input_schema=schema)])
    schema["additionalProperties"] = True
    with pytest.raises(ValueError, match="additionalProperties"):
        catalog.build_registry([make_tool(input_schema=schema)])


def test_registry_rejects_property_without_description():
    schema = copy.deepcopy(make_tool().input_schema)
    del schema["properties"]["id"]["description"]
    with pytest.raises(ValueError, match="description"):
        catalog.build_registry([make_tool(input_schema=schema)])


def _destructive_schema(confirm):
    props = {"id": {"type": "integer", "minimum": 1, "description": "x"}}
    required = ["id"]
    if confirm is not None:
        props["confirm"] = confirm
        required.append("confirm")
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def test_destructive_requires_confirm_const_true():
    ok = {"const": True, "description": "must be true"}
    catalog.build_registry([make_tool(effect="destructive", input_schema=_destructive_schema(ok))])
    for bad in (None, {"type": "boolean", "description": "x"}, {"const": False, "description": "x"}):
        with pytest.raises(ValueError, match="confirm"):
            catalog.build_registry([make_tool(effect="destructive", input_schema=_destructive_schema(bad))])
    # confirm present but not required
    schema = _destructive_schema(ok)
    schema["required"] = ["id"]
    with pytest.raises(ValueError, match="confirm"):
        catalog.build_registry([make_tool(effect="destructive", input_schema=schema)])


def _mixed_schema(then_required):
    return {
        "type": "object",
        "properties": {
            "action": {"enum": ["add", "delete"], "description": "x"},
            "confirm": {"const": True, "description": "must be true for delete"},
        },
        "required": ["action"],
        "additionalProperties": False,
        "allOf": [{"if": {"properties": {"action": {"const": "delete"}}},
                   "then": {"required": then_required}}],
    }


def test_destructive_confirm_may_be_required_per_action():
    tool = make_tool(name="mixed", effect="destructive", input_schema=_mixed_schema(["confirm"]),
                     render=lambda a: Snippet("mixed", "destructive", "x").assign("result", "None"))
    catalog.validate(tool, {"action": "add"})
    catalog.validate(tool, {"action": "delete", "confirm": True})
    with pytest.raises(catalog.InvalidArguments, match="confirm"):
        catalog.validate(tool, {"action": "delete"})
    catalog.build_registry([tool])
    with pytest.raises(ValueError, match="confirm"):
        catalog.build_registry([make_tool(name="mixed", effect="destructive", input_schema=_mixed_schema([]))])


@pytest.mark.parametrize("kw", [{"effect": "delete"}, {"calls": ("get_reaction",)},
                                {"name": "bad name"}, {"description": " "}])
def test_registry_rejects_malformed_tools(kw):
    with pytest.raises(ValueError):
        catalog.build_registry([make_tool(**kw)])


def test_call_renders_get_reaction():
    assert catalog.call("get_reaction", {"id": 42}).split("\n")[2:] == [
        "reaction = instance.get_reaction(42)", "result = reactions.reaction_data(reaction)", ""]


def test_call_is_deterministic():
    assert catalog.call("get_reaction", {"id": 7}) == catalog.call("get_reaction", {"id": 7})


@pytest.mark.parametrize("args, expected", [
    ({}, "id' is a required property (rule: required)"),
    ({"id": 0}, "id: 0 is less than the minimum of 1 (rule: minimum)"),
    ({"id": "1"}, "id: '1' is not of type 'integer' (rule: type)"),
    ({"id": 1.5}, "(rule: type)"),
    ({"id": True}, "(rule: type)"),
    ({"id": 1, "extra": 1}, "('extra' was unexpected) (rule: additionalProperties)"),
    ({"id": None}, "(rule: type)"),
    ([], "(rule: type)"),
])
def test_invalid_arguments_name_the_rule(args, expected):
    with pytest.raises(InvalidArguments) as e:
        catalog.call("get_reaction", args)
    assert expected in str(e.value)
    assert "get_reaction" in str(e.value)


def test_unknown_tool():
    with pytest.raises(UnknownTool):
        catalog.call("no_such_tool", {})


def test_call_targets_and_undeclared():
    src = catalog.call("get_reaction", {"id": 1})
    assert catalog.call_targets(src) == {"get_reaction", "reaction_data"}
    tool = catalog.registry()["get_reaction"]
    assert catalog.undeclared_calls(tool, src) == set()
    assert catalog.undeclared_calls(tool, "x = instance.get_reaction(1)\nx.save()\nos.system('a')") == {"save", "system"}


def test_every_registered_tool_declares_its_calls():
    # Valid sample arguments for the slice's tool; each tools module tests its own tools
    # (tests/unit/test_mcp_<area>.py), so tools without an entry here are skipped.
    samples = {"get_reaction": {"id": 1}}
    for name, tool in catalog.registry().items():
        if name not in samples:
            continue
        src = catalog.call(name, samples[name])
        assert catalog.undeclared_calls(tool, src) == set(), name


def test_reaction_module_exports_tools():
    assert "get_reaction" in [t.name for t in REACTION_TOOLS]


def test_import_without_the_sdk():
    code = (
        "import sys; sys.modules['mcp'] = None\n"
        "import chemotion_api, chemotion_api.mcp.catalog as c\n"
        "assert 'get_reaction' in c.registry()\n"
        "try:\n    import chemotion_api.mcp.server\nexcept ImportError:\n    print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"


def test_cli_without_the_sdk_says_how_to_install():
    code = (
        # Without the extra, the SDK's dependency anyio is missing as well.
        "import sys; sys.modules['mcp'] = None; sys.modules['anyio'] = None\n"
        "from click.testing import CliRunner\n"
        "from chemotion_api.__main__ import cli\n"
        "r = CliRunner().invoke(cli, ['mcp'])\n"
        "print(r.exit_code, r.output)\n"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.startswith("1 ") and "chemotion-api[mcp]" in out.stdout


def test_oversized_int_is_an_invalid_argument():
    with pytest.raises(InvalidArguments, match="get_reaction"):
        catalog.call("get_reaction", {"id": 10 ** 5000})


def test_template_bug_is_not_reported_as_invalid_arguments():
    def bad(args):
        return Snippet("probe", "read").add_import("requests")
    with pytest.raises(ValueError, match="import not allowed") as info:
        catalog.build_registry([make_tool(render=bad)])["probe"].render({"id": 1})
    assert not isinstance(info.value, InvalidArguments)


def test_deeply_nested_value_is_unrenderable():
    from chemotion_api.mcp.render import UnrenderableValue
    deep: list = []
    node = deep
    for _ in range(5000):
        node.append([])
        node = node[0]
    try:
        lit(deep)
    except UnrenderableValue:
        pass
    else:
        raise AssertionError("expected UnrenderableValue")


def test_extended_tools_are_offered_only_when_switched_on(monkeypatch):
    extra = make_tool(name="probe_extended", extended=True)
    monkeypatch.setattr(catalog, "registry", lambda: {"get_reaction": catalog.build_registry(REACTION_TOOLS)["get_reaction"],
                                                      "probe_extended": extra})
    try:
        catalog.set_extended(False)
        assert "probe_extended" not in catalog.active()
        with pytest.raises(UnknownTool):
            catalog.call("probe_extended", {"id": 1})
        catalog.set_extended(True)
        assert "probe_extended" in catalog.active()
        assert "get_reaction(1)" in catalog.call("probe_extended", {"id": 1})
    finally:
        catalog.set_extended(False)
