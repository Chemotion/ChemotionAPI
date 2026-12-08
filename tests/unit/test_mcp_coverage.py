"""M7: the tool listing equals the minimum list, every tool has a live test, every snippet fits the client."""
import ast
import builtins
import importlib
import inspect
import json
import pkgutil
import re
from functools import cache
from pathlib import Path
from typing import Any

import pytest
from tests.mcp_helpers import minimal_instance

import chemotion_api
from chemotion_api import Instance
from chemotion_api.mcp import catalog

ROOT = Path(__file__).resolve().parents[2]
MIN_TOOLS = [t["name"] for t in json.loads((ROOT / "docs/mcp/min_tools.json").read_text())]

# Minimum tools without a live test in tests/test_mcp_*_live.py, and why. Every tool has one today;
# a tool whose live test may skip on the test stack (get_collection_graph: the sample explorer is
# off there; add_literature with a DOI: needs the internet) still counts as covered.
# Tools whose live test cannot pass on the test stack (it skips there): tool -> reason.
LIVE_EXCEPTIONS: dict[str, str] = {
    "get_collection_graph": "the test ELN has the sample explorer switched off; its live test skips",
}


@cache
def _live_text() -> str:
    return "\n".join(p.read_text() for p in sorted((ROOT / "tests").glob("test_mcp_*_live.py")))


EXTENDED_TOOLS = json.loads((ROOT / "docs/mcp/extended_tools.json").read_text())


def test_extended_tools_equal_the_extended_list():
    """docs/mcp/extended_tools.json names exactly the extended tools, with their effect class and package."""
    extended = {t.name: t for t in catalog.registry().values() if t.extended}
    assert sorted(e["name"] for e in EXTENDED_TOOLS) == sorted(extended)
    for entry in EXTENDED_TOOLS:
        tool = extended[entry["name"]]
        assert (entry["effect"], entry["work_package"]) == (tool.effect, tool.work_package)
        assert tool.work_package in ("M8.1", "M8.2", "M8.3")
    assert not set(extended) & set(MIN_TOOLS)


def test_listing_equals_minimum_list():
    assert len(MIN_TOOLS) == len(set(MIN_TOOLS)) == 71
    catalog.set_extended(False)
    assert set(catalog.active()) == set(MIN_TOOLS)
    assert not any(t.extended for t in catalog.active().values())


@pytest.mark.parametrize("name", MIN_TOOLS)
def test_min_tool_has_live_test_or_exception(name):
    referenced = re.search(rf"""['"]{name}['"]""", _live_text()) is not None
    if name in LIVE_EXCEPTIONS:
        assert LIVE_EXCEPTIONS[name].strip()
    else:
        assert referenced, f"no tests/test_mcp_*_live.py mentions {name!r}"


def test_exceptions_are_minimum_tools():
    assert set(LIVE_EXCEPTIONS) <= set(MIN_TOOLS)


# --- calls resolve to real objects -------------------------------------------------------------


@cache
def _classes() -> dict[str, list[type]]:
    found: dict[str, list[type]] = {}
    names = ["chemotion_api"] + [i.name for i in pkgutil.walk_packages(chemotion_api.__path__, "chemotion_api.")
                                 if not i.name.startswith("chemotion_api.mcp") and not i.name.endswith("__main__")]
    for name in names:
        module = importlib.import_module(name)
        for attr, obj in vars(module).items():
            if inspect.isclass(obj) and obj.__module__ == module.__name__:
                found.setdefault(attr, []).append(obj)
    return found


def _is_callable_or_property(owner: Any, attr: str) -> bool:
    raw = inspect.getattr_static(owner, attr)
    return isinstance(raw, property) or callable(getattr(owner, attr, raw)) or callable(raw)


def _resolve(entry: str) -> bool:
    head, attr = entry.split(".")
    classes = _classes().get(head)
    if classes:
        return any(hasattr(c, attr) and _is_callable_or_property(c, attr) for c in classes)
    for package in ("chemotion_api.mcp.data", "chemotion_api"):  # `imports.preview_sample_file` is a client module
        try:
            module = importlib.import_module(f"{package}.{head}")
        except ModuleNotFoundError as e:
            if e.name != f"{package}.{head}":
                raise  # the module exists but one of its imports is missing: report that, not a bad entry
            continue
        if callable(getattr(module, attr, None)):
            return True
    return False


ALL_CALLS = sorted({(t.name, c) for t in catalog.registry().values() for c in t.calls})


@pytest.mark.parametrize("tool, entry", ALL_CALLS)
def test_call_entry_resolves(tool, entry):
    assert _resolve(entry), f"{tool}: {entry} is not a class method of chemotion_api or a data function"


# --- the rendered snippets ---------------------------------------------------------------------


RUNNER_SAMPLE = {"run_read_operation": "get_reaction", "run_write_operation": "add_comment"}


def _snippet(name: str) -> str:
    tool = catalog.registry()[name]
    if tool.delegates:  # a runner returns the delegated tool's source: one read and one write tool stand in
        target = RUNNER_SAMPLE[name]
        return catalog.call(name, {"operation": target,
                                   "arguments": minimal_instance(catalog.registry()[target].input_schema)})
    catalog.set_extended(tool.extended)  # an extended tool is callable only on the --extended server
    try:
        return catalog.call(name, minimal_instance(tool.input_schema))
    finally:
        catalog.set_extended(False)


def _bound_names(tree: ast.AST) -> set[str]:
    """Names a snippet binds itself: assignments, imports, defs, loop and comprehension targets, parameters."""
    bound: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bound.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            bound.update((a.asname or a.name).split(".")[0] for a in node.names)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
    return bound


@pytest.mark.parametrize("name", sorted(catalog.registry()))
def test_snippet_shape(name):
    source = _snippet(name)
    tree = ast.parse(source)
    free = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    free -= _bound_names(tree) | set(dir(builtins))
    assert free <= {"instance"}, f"{name} reads unbound names {free - {'instance'}}"
    assigned = {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    assert "result" in assigned, f"{name} does not assign result"
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()


def _placeholder_bind(call: ast.Call, signature: inspect.Signature) -> None:
    args: list[Any] = [None for a in call.args if not isinstance(a, ast.Starred)]
    kwargs = {k.arg: None for k in call.keywords if k.arg}
    if any(isinstance(a, ast.Starred) for a in call.args) or any(k.arg is None for k in call.keywords):
        return  # unpacked arguments cannot be counted statically
    signature.bind(None, *args, **kwargs)  # None stands for self


@pytest.mark.parametrize("name", sorted(catalog.registry()))
def test_instance_calls_bind_to_signatures(name):
    for node in ast.walk(ast.parse(_snippet(name))):
        func = node.func if isinstance(node, ast.Call) else None
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "instance":
            member = inspect.getattr_static(Instance, func.attr, None)
            assert member is not None, f"{name}: Instance has no {func.attr}"
            if isinstance(member, property):
                continue  # a property's value is called, whose signature is not known here
            try:
                signature = inspect.signature(getattr(Instance, func.attr))
            except (TypeError, ValueError):
                continue
            try:
                _placeholder_bind(node, signature)
            except TypeError as e:
                pytest.fail(f"{name}: instance.{func.attr}(...) does not fit {signature}: {e}")
